"use strict";
// JARVIS — app principal. A rede neural (orb.js) reage a tudo o que acontece aqui: estado, tokens, aprovações, erros.
const $ = (id) => document.getElementById(id);
const log = $("log"), text = $("text"), mic = $("mic"), send = $("send"), notice = $("micNotice");
const LABELS = { idle: "em espera", listening: "ouvindo", thinking: "pensando", speaking: "falando", error: "erro", offline: "offline" };
const DEMO = new URLSearchParams(location.search).has("demo");   // ?demo: sem rede, para ver a interface (teclas 1-6 trocam o estado)
// Tocar na esfera liga/desliga a conversa ao vivo (sem AudioWorklet cai no gravador antigo, que fica no botão do microfone)
const orb = JarvisOrb.mount($("orb"), { onTap: () => (JarvisLive.supported() ? toggleLive() : (micSupported && mic.click())) });
const DBG = new URLSearchParams(location.search).has("debug");   // ?debug: registra no console os tempos da conversa ao vivo (teste automatizado)
const dbg = (...a) => { if (DBG) console.log("[live]", Math.round(performance.now()), ...a); };

// Sessão por dispositivo (memória separada do resto da casa); "Nova conversa" gera outra.
const sid = () => { try { return localStorage.getItem("jarvis.sid") || newSid(); } catch { return "web-temp"; } };
const newSid = () => {
  const id = "web-" + Math.random().toString(36).slice(2, 10);
  try { localStorage.setItem("jarvis.sid", id); } catch {}
  return id;
};
let session = sid();

// Por qual rota o app foi aberto (a página usa sempre o endereço pelo qual foi carregada).
(function showRoute() {
  const h = location.hostname, n = h.split(".").map(Number);
  const tailnetIp = n.length === 4 && n[0] === 100 && n[1] >= 64 && n[1] <= 127;
  const lanIp = n.length === 4 && (n[0] === 10 || (n[0] === 192 && n[1] === 168) || (n[0] === 172 && n[1] >= 16 && n[1] <= 31));
  $("route").textContent = h === "localhost" || h === "127.0.0.1" ? "LOCAL" : tailnetIp || h.endsWith(".ts.net") ? "TAILSCALE" : lanIp || h.endsWith(".local") ? "LAN" : "";
})();

let ws = null, ready = false, busy = false, bot = null, retry = 0, reconnectTimer = null, recorder = null, hiddenAt = 0;
// Pedido em andamento: guardado para sobreviver a sair do app (o navegador suspende a página e a conexão cai; o servidor
// continua a resposta em segundo plano e o app a recebe de volta ao reconectar com ?resume=1).
const pendingStore = {
  get() { try { const p = JSON.parse(localStorage.getItem("jarvis.pending") || "null"); return p && p.sid === session && Date.now() - p.t < 20 * 60 * 1000 ? p : null; } catch (e) { return null; } },
  set(q) { try { localStorage.setItem("jarvis.pending", JSON.stringify({ sid: session, q: q.slice(0, 200), t: Date.now() })); } catch (e) {} },
  clear() { try { localStorage.removeItem("jarvis.pending"); } catch (e) {} },
};
if (pendingStore.get()) busy = true;

let live = null, liveOn = false, pendingWav = null;   // conversa ao vivo (live.js)
function setState(s) {
  document.body.dataset.state = s;
  $("stateLabel").textContent = liveOn && s === "idle" ? "ao vivo · fale quando quiser" : !liveOn && s === "idle" && ready ? "toque na esfera para falar" : LABELS[s] || s;
  $("log").setAttribute("aria-busy", String(s === "thinking" || s === "speaking"));
  orb.setState(s);
}
function setConn(on, label) { $("conn").dataset.on = String(on); $("connText").textContent = label; }
const micSupported = !!(window.isSecureContext && navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder);
function refreshControls() {
  send.hidden = busy; $("stop").hidden = !busy;
  send.disabled = !ready || busy;
  mic.disabled = !micSupported || !ready || (busy && !recorder && !liveOn);
}

// ---------------------------------------------------------------- conversa
const LOG_MAX = 400;   // mensagens no DOM: acima disso as mais antigas saem da tela (continuam no histórico do servidor)
const nearBottom = () => log.scrollHeight - log.scrollTop - log.clientHeight < 120;
function mkMsg(cls, content) {
  const el = document.createElement("div");
  el.className = "msg " + cls;
  el.textContent = content;               // textContent: nunca interpreta HTML vindo do modelo
  return el;
}
function add(cls, content) {
  const stick = nearBottom() || cls === "user";   // quem rolou para cima para ler não é puxado de volta ao fim
  const el = mkMsg(cls, content);
  log.appendChild(el);
  while (log.childElementCount > LOG_MAX) log.firstElementChild.remove();
  if (stick) log.scrollTop = log.scrollHeight;
  return el;
}
// Tokens chegam em rajadas: um único repaint por quadro (antes: reescrever o texto inteiro + forçar layout a CADA token).
let paintId = 0;
function paintAnswer() {
  paintId = 0;
  if (!bot) return;
  const stick = nearBottom();
  bot.textContent = answer;
  if (stick) log.scrollTop = log.scrollHeight;
}
function cancelPaint() { if (paintId) { cancelAnimationFrame(paintId); paintId = 0; } }

// Token da API (só se o servidor exigir): guardado neste navegador; pedido uma vez quando o servidor recusa com 4401.
const tokenStore = { get() { try { return localStorage.getItem("jarvis-token") || ""; } catch (e) { return ""; } },
                     set(v) { try { localStorage.setItem("jarvis-token", v); } catch (e) {} } };
const authHeaders = () => (tokenStore.get() ? { "X-Jarvis-Token": tokenStore.get() } : {});

let connecting = false;
async function connect() {
  if (connecting || DEMO) return;
  connecting = true;
  clearTimeout(reconnectTimer);
  setConn(false, retry ? `reconectando (${retry})` : "conectando");
  setState("offline");
  try { await jarvisAuth.ensure(); } catch (e) {}   // token vencido (04:00)? renova antes de abrir
  connecting = false;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  // o token vai no subprotocolo (fora da URL, que aparece nos logs); o servidor responde "jarvis"
  const protocols = tokenStore.get() ? ["jarvis", "tk." + tokenStore.get()] : [];
  const resume = pendingStore.get() ? "&resume=1" : "";
  ws = new WebSocket(`${proto}://${location.host}/ws?session_id=${encodeURIComponent(session)}${resume}`, protocols);
  ws.binaryType = "arraybuffer";
  ws.onmessage = (ev) => { if (typeof ev.data === "string") handle(JSON.parse(ev.data)); else if (live) live.enqueue(ev.data); };   // binário = uma frase falada
  ws.onclose = (ev) => {
    if (ev.code === 4401 && !ready) {
      // aparelho pareado: renova sozinho e o recuo abaixo reconecta; sem pareamento, só o token fixo antigo pode ser digitado
      if (jarvisAuth.paired()) jarvisAuth.refresh();
      else if (!window.__askedToken) { window.__askedToken = true; const t = window.prompt("Este JARVIS exige acesso. COLE aqui o link de pareamento gerado no PC (scripts/parear.sh celular) ou o token fixo:"); if (t) jarvisAuth.pairFromText(t).then((ok) => { if (ok === null) tokenStore.set(t.trim()); location.reload(); }); }
    }
    // Caiu no meio de um pedido: NÃO é erro. A resposta continua no servidor; ao reconectar ela volta inteira ("resume").
    ready = false; ws = null;
    setConn(false, busy ? "reconectando, a resposta continua" : "offline"); setState("offline"); refreshControls();
    retry++;
    reconnectTimer = setTimeout(connect, Math.min(500 * 2 ** (retry - 1), 8000));   // recuo exponencial até 8 s
  };
  ws.onerror = () => ws && ws.close();
}

let userBubble = null, answer = "";
function handle(m) {
  switch (m.type) {
    case "ready": ready = true; retry = 0; revalidateLock(); setConn(true, "online"); setState(busy ? "thinking" : "idle"); refreshControls(); if (liveOn) ws.send("\x01live:on"); break;
    case "speech_end": break;
    case "resume":
      if (!m.found) { add("note", "Perdi a resposta desse pedido (o JARVIS pode ter reiniciado). Pode repetir?"); finishTurn("idle"); break; }
      if (!userBubble) userBubble = add("user", m.question || "");
      if (bot) { bot.remove(); bot = null; }   // a resposta é reenviada desde o começo
      answer = ""; busy = true; setState("thinking"); refreshControls(); break;
    case "transcript": dbg("transcrição:", m.message); if (userBubble) userBubble.textContent = m.message; setState("thinking"); break;
    case "token":
      if (!bot) { bot = add("bot live", ""); }
      answer += m.message; if (!paintId) paintId = requestAnimationFrame(paintAnswer); setState("speaking"); orb.token(); break;
    case "done":
      dbg("texto pronto:", m.message.slice(0, 80));
      cancelPaint();
      if (!bot) bot = add("bot", "");
      bot.textContent = m.message; bot.classList.remove("live");
      if (speakOn && !liveOn && m.message) speak(m.message);   // ao vivo, a voz já vem do servidor frase por frase
      finishTurn("idle"); orb.burst(6); break;
    case "stopped":
      cancelPaint();
      if (bot) { bot.classList.remove("live"); bot.textContent += "  [interrompido]"; }
      else add("note", "Interrompido.");
      finishTurn("idle"); break;
    case "error":
      if (bot) { bot.classList.remove("live"); bot = null; }
      add("err", m.code === "no_speech" ? "Não ouvi nenhuma fala." : (m.message || "Erro do servidor."));
      finishTurn(m.code === "no_speech" ? "idle" : "error"); if (m.code !== "no_speech") orb.flash("error"); break;
  }
}
function finishTurn(state) {
  cancelPaint(); pendingStore.clear(); if (!$("curTitle").textContent) setTimeout(refreshTitle, 300); busy = false; bot = null; userBubble = null; answer = "";
  setState(liveOn && live && live.playing && state === "idle" ? "speaking" : state); refreshControls();   // ao vivo, o texto termina antes da voz
  if (pendingWav) { const w = pendingWav; pendingWav = null; setTimeout(() => sendUtterance(w), 0); }   // você falou enquanto ele ainda respondia
}
function beginTurn(userText) {
  pendingStore.set(userText);
  busy = true; answer = ""; bot = null;
  userBubble = add("user", userText);
  setState("thinking"); refreshControls(); orb.burst(12);
}

function sendText(value) {
  const v = value.trim();
  if (!v || !ready || busy) return;
  beginTurn(v);
  ws.send(v);
}
$("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const v = text.value;
  text.value = ""; autosize();
  if (/passkey=/.test(v)) {   // link de cadastro da digital colado aqui (app instalado): nunca vai ao chat nem ao LLM
    const ok = await jarvisPasskey.registerFromText(v, (m) => add("err", m));
    if (ok === true) add("note", "Digital cadastrada neste aparelho. Ela será pedida uma vez por conversa para liberar comandos nos terminais.");
    return;
  }
  sendText(v);
});
text.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("form").requestSubmit(); } });
const autosize = () => { text.style.height = "auto"; text.style.height = Math.min(text.scrollHeight, 120) + "px"; };
text.addEventListener("input", autosize);

// ---- Microfone: MediaRecorder envia o áudio como está (webm/ogg/mp4); o servidor decodifica com o PyAV. ----
// getUserMedia só existe em contexto seguro (HTTPS ou localhost).
mic.hidden = JarvisLive.supported() || !micSupported;   // o botão do microfone só aparece se o navegador não tem AudioWorklet (gravador antigo)
if (!micSupported) {
  notice.hidden = false;
  notice.textContent = window.isSecureContext
    ? "Este navegador não suporta gravação de áudio. O chat por texto funciona normalmente."
    : "Microfone indisponível: o navegador só libera o microfone em HTTPS ou localhost. O chat por texto funciona normalmente.";
}
async function toggleMic() {
  if (recorder) { recorder.stop(); return; }
  if (!ready || busy) return;
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } }); }
  catch (e) { add("err", e.name === "NotAllowedError" ? "Permissão do microfone negada." : `Não foi possível abrir o microfone (${e.name}).`); return; }
  const chunks = [];
  const rec = new MediaRecorder(stream);
  recorder = rec;
  rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
  rec.onstop = async () => {
    stream.getTracks().forEach((t) => t.stop());
    recorder = null; mic.classList.remove("rec");
    const blob = new Blob(chunks, { type: rec.mimeType });
    if (!ready || blob.size < 1000) { setState(ready ? "idle" : "offline"); add("note", "Nada gravado."); refreshControls(); return; }
    beginTurn("🎤 …");
    ws.send(await blob.arrayBuffer());
  };
  rec.start();
  mic.classList.add("rec"); setState("listening"); refreshControls();
}
function sendUtterance(wav) {
  if (!ready || !ws) return;
  if (busy) { pendingWav = wav; return; }   // a resposta anterior ainda está sendo interrompida: envia assim que terminar
  beginTurn("🎤 …");
  ws.send(wav);
}
async function startLive() {
  if (liveOn || !ready) return;
  const l = new JarvisLive.Live({
    onSpeechStart: () => { dbg("fala começou"); if (busy && ws && ws.readyState === 1) ws.send("\x01barge"); if (!busy || !l.playing) setState("listening"); },
    onUtterance: (wav) => { dbg("frase enviada", wav.byteLength, "bytes"); sendUtterance(wav); },
    onDiscard: () => { if (!busy) setState("idle"); },
    onBarge: () => { if (ws && ws.readyState === 1) ws.send("\x01barge"); },
    onLevel: (v) => orb.setLevel(v),
    onPlayState: (p) => { dbg(p ? "voz começou" : "voz terminou"); if (p) setState("speaking"); else if (!busy) setState("idle"); },
  });
  try { await l.start(); }
  catch (e) { add("err", e.name === "NotAllowedError" ? "Permissão do microfone negada." : `Não foi possível abrir o microfone (${e.name || e}).`); return; }
  live = l; liveOn = true; paintLive();
  if (ws && ws.readyState === 1) ws.send("\x01live:on");
  setState("idle"); add("note", "Conversa ao vivo ligada. Fale quando quiser; se falar por cima, eu paro. Toque na esfera de novo para encerrar.");
}
function stopLive() {
  if (!liveOn) return;
  liveOn = false; if (live) live.stop(); live = null; pendingWav = null; paintLive();
  if (ws && ws.readyState === 1) ws.send("\x01live:off");
  if (!busy) setState(ready ? "idle" : "offline");
}
function paintLive() {
  orb.setLive(liveOn); document.body.classList.toggle("live", liveOn);
  mic.classList.toggle("rec", liveOn); mic.setAttribute("aria-pressed", String(liveOn));
  $("liveBtn").setAttribute("aria-pressed", String(liveOn)); $("liveText").textContent = liveOn ? "LIGADA" : "DESLIGADA";
}
function toggleLive() { if (liveOn) stopLive(); else startLive(); }
mic.addEventListener("click", () => (JarvisLive.supported() ? toggleLive() : toggleMic()));   // sem AudioWorklet cai no gravador antigo (apertar e falar)
$("liveBtn").addEventListener("click", () => { closeDeck(); toggleLive(); });

// ---- Voz opcional: pede o WAV a /voice/speak (Piper no servidor) ----
let speakOn = false;
try { speakOn = localStorage.getItem("jarvis.speak") === "1"; } catch {}
function paintSpeak() { $("speakBtn").setAttribute("aria-pressed", String(speakOn)); $("speakText").textContent = speakOn ? "LIGADA" : "DESLIGADA"; }
paintSpeak();
$("speakBtn").addEventListener("click", () => { speakOn = !speakOn; try { localStorage.setItem("jarvis.speak", speakOn ? "1" : "0"); } catch {} paintSpeak(); });
let player = null;
async function speak(msg) {
  try {
    const r = await fetch("/voice/speak", { method: "POST", headers: { "Content-Type": "application/json", ...authHeaders() }, body: JSON.stringify({ text: msg }) });
    if (!r.ok) throw new Error(r.status);
    if (player) { player.pause(); URL.revokeObjectURL(player.src); }   // sem isto cada fala deixava um WAV inteiro na memória
    const u = URL.createObjectURL(await r.blob());
    player = new Audio(u);
    player.onended = () => URL.revokeObjectURL(u);
    await player.play();
  } catch (e) { add("note", "Não consegui tocar a voz (o navegador pode exigir um toque antes)."); }
}

// ---------------------------------------------------------------- navegação: hub + módulos (o botão Voltar do Android também funciona)
const MODS = { term: $("term"), watch: $("watch"), dlg: $("dlg"), perm: $("perm"), visao: $("visao") };
const ON_OPEN = {}, ON_CLOSE = {};
let openMod = null, deckOpen = false;
const deck = $("deck");
function openDeck() {
  if (deckOpen) return;
  deckOpen = true; deck.classList.add("open"); $("hub").setAttribute("aria-expanded", "true");
  history.pushState({ deck: true }, ""); renderConvs();
}
function closeDeck(fromPop) {
  if (!deckOpen) return;
  deckOpen = false; deck.classList.remove("open"); $("hub").setAttribute("aria-expanded", "false");
  if (!fromPop && history.state && history.state.deck) history.back();
}
function openModule(name) {
  if (openMod) closeModule(true);
  if (deckOpen) { deckOpen = false; deck.classList.remove("open"); $("hub").setAttribute("aria-expanded", "false"); history.replaceState({ mod: name }, ""); }
  else history.pushState({ mod: name }, "");
  openMod = name; MODS[name].hidden = false; (ON_OPEN[name] || (() => {}))();
}
function closeModule(fromPop) {
  if (!openMod) return;
  const name = openMod; openMod = null; MODS[name].hidden = true; (ON_CLOSE[name] || (() => {}))();
  if (!fromPop && history.state && history.state.mod) history.back();
}
addEventListener("popstate", () => { if (openMod) closeModule(true); else if (deckOpen) closeDeck(true); });
document.querySelectorAll("[data-back]").forEach((b) => b.addEventListener("click", () => closeModule()));
$("hub").addEventListener("click", () => (deckOpen ? closeDeck() : openDeck()));
$("deckClose").addEventListener("click", () => closeDeck());
$("shade").addEventListener("click", () => closeDeck());
addEventListener("keydown", (e) => {
  if (e.key === "Escape") { if (openMod) closeModule(); else if (deckOpen) closeDeck(); }
  if (DEMO && /^[1-6]$/.test(e.key) && document.activeElement !== text) setState(["offline", "idle", "listening", "thinking", "speaking", "error"][+e.key - 1]);
});
$("termLink").addEventListener("click", () => openModule("term"));
$("watchLink").addEventListener("click", () => openModule("watch"));
$("dlgLink").addEventListener("click", () => openModule("dlg"));
$("permLink").addEventListener("click", () => openModule("perm"));
$("visaoLink").addEventListener("click", () => openModule("visao"));

// ---------------------------------------------------------------- autorizações do portal (teclado virtual e captura de tela)
const PERM_NAMES = { keys: "Teclado virtual", screen: "Captura de tela" }, PERM_DEV = { pc: "PC", notebook: "Notebook" };
function permRender(b) {
  const rows = $("permRows"); rows.textContent = "";
  for (const dev of ["pc", "notebook"]) {
    const d = b[dev] || {};
    for (const k of ["keys", "screen"]) {
      const row = document.createElement("div"); row.className = "row";
      const ok = d.perms ? d.perms[k] : null;
      row.textContent = PERM_DEV[dev] + " · " + PERM_NAMES[k] + ": " + (ok === true ? "guardada ✓" : ok === false ? "FALTA (clique na tela do " + PERM_DEV[dev] + ")" : d.reachable ? "não dá para verificar (atualize o script do notebook)" : "máquina fora do ar");
      rows.appendChild(row);
    }
  }
  $("permMsg").textContent = b.message || "";
  $("permPill").textContent = (b.missing || []).length ? "FALTA" : "";
}
async function permLoad(refresh) {
  try {
    const r = await apiJson("/permissions" + (refresh ? "?refresh=true" : ""));
    if (r.ok) permRender(r.body); else $("permRows").textContent = "Não consegui consultar (" + r.status + ").";
  } catch { $("permRows").textContent = "Sem conexão com o JARVIS."; }
}
ON_OPEN.perm = () => permLoad(true);
$("permCheck").addEventListener("click", () => permLoad(true));

// ---------------------------------------------------------------- conversas (lista no hub)
const when = (iso) => { const d = new Date(iso); return isNaN(d) ? "" : d.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }); };
async function apiJson(path, method = "GET", body) {
  const r = await fetch(path, { method, headers: { ...authHeaders(), ...(body ? { "Content-Type": "application/json" } : {}) }, body: body ? JSON.stringify(body) : undefined });
  return { ok: r.ok, status: r.status, body: await r.json().catch(() => ({})) };
}
function showHistory(messages) {
  log.textContent = "";
  if (!messages.length) { add("note", "Pronto quando você estiver. Escreva, ou toque na esfera para falar ao vivo."); return; }
  const frag = document.createDocumentFragment();
  for (const m of messages.slice(-LOG_MAX)) frag.appendChild(mkMsg(m.role === "user" ? "user" : "bot", m.content));
  log.appendChild(frag);
  log.scrollTop = log.scrollHeight;
}
async function loadHistory() {
  if (DEMO) return;
  try {
    const r = await apiJson(`/chat/${encodeURIComponent(session)}/history`);
    if (r.ok) showHistory(r.body.messages || []);
  } catch (e) {}
  refreshTitle();
}
async function refreshTitle() {
  if (DEMO) return;
  try {
    const r = await apiJson("/conversations");
    const cur = (r.body.conversations || []).find((c) => c.id === session);
    $("curTitle").textContent = cur ? cur.title : "";
  } catch (e) {}
}
function switchTo(id) {
  if (busy) { add("note", "Aguarde a resposta terminar ou toque em parar antes de trocar de conversa."); return; }
  session = id; try { localStorage.setItem("jarvis.sid", id); } catch (e) {}
  if (!DEMO && hasPasskey && !locked) jarvisPasskey.attach(id).catch(() => {});   // a conversa herda o desbloqueio do aparelho: sem nova digital
  closeDeck(); log.textContent = "";
  loadHistory();
  if (ws) ws.close(); else connect();   // reconecta já com a sessão escolhida
}
async function renderConvs() {
  const box = $("convs"); box.textContent = "";
  if (DEMO) return;
  const r = await apiJson("/conversations");
  const list = r.body.conversations || [];
  if (!list.length) { const e = document.createElement("div"); e.className = "empty"; e.textContent = "Nenhuma conversa ainda."; box.appendChild(e); }
  for (const c of list) {
    const row = document.createElement("div"); row.className = "conv" + (c.id === session ? " cur" : "");
    const t = document.createElement("div"); t.className = "t"; t.textContent = c.title; row.appendChild(t);
    if (c.preview) { const p = document.createElement("div"); p.className = "p"; p.textContent = c.preview; row.appendChild(p); }
    const m = document.createElement("div"); m.className = "m";
    const mode = document.createElement("span"); mode.className = "mode"; mode.textContent = c.mode; m.appendChild(mode);
    const when_ = document.createElement("span"); when_.textContent = `${when(c.updated_at)} · ${c.messages} msg`; m.appendChild(when_);
    const ren = document.createElement("button"); ren.textContent = "renomear";
    const del = document.createElement("button"); del.textContent = "apagar";
    ren.addEventListener("click", async (e) => {
      e.stopPropagation();
      const name = window.prompt("Novo nome da conversa:", c.title);
      if (name && name.trim()) { await apiJson(`/conversations/${encodeURIComponent(c.id)}/rename`, "POST", { title: name.trim() }); renderConvs(); refreshTitle(); }
    });
    del.addEventListener("click", async (e) => {
      e.stopPropagation();
      if (!window.confirm(`Apagar a conversa "${c.title}" e todas as mensagens dela?`)) return;
      await apiJson(`/conversations/${encodeURIComponent(c.id)}`, "DELETE");
      if (c.id === session) { await newConversation(); closeDeck(); } else renderConvs();
    });
    m.append(ren, del); row.appendChild(m);
    row.addEventListener("click", () => switchTo(c.id));
    box.appendChild(row);
  }
}
async function newConversation(mode) {
  if (busy) { add("note", "Aguarde a resposta terminar ou toque em parar antes de abrir outra conversa."); return; }
  let id;
  try { const r = await apiJson("/conversations", "POST", mode === "estudo" ? { mode, title: "Estudo" } : {}); id = r.ok && r.body.id; } catch (e) {}
  switchTo(id || newSid());
}
$("newConv").addEventListener("click", () => newConversation());
$("newStudy").addEventListener("click", () => newConversation("estudo"));

// ---------------------------------------------------------------- Supervisão: imagem da tela do PC/notebook (só enquanto o modo estiver ligado; desliga sozinho)
const watch = { dev: (() => { try { return localStorage.getItem("jarvis-watch-dev") === "notebook" ? "notebook" : "pc"; } catch (e) { return "pc"; } })(), seq: null, endsAt: 0, el: $("watch"), img: $("wImg"), msg: $("wMsg"), info: $("wInfo"), timer: null, clock: null, url: null, bgUrl: null, bgAt: 0, ctl: null, on: false };
function showLeft() {
  if (!watch.on) return;
  const left = Math.max(0, Math.round((watch.endsAt - Date.now()) / 1000));
  watch.info.textContent = `Desliga sozinho em ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
}
const WATCH_BG_EVERY = 3000; // o fundo desfocado (só na tela cheia) é caro no celular: atualiza no máximo a cada 3 s
function watchMinGap() { const c = navigator.connection; return c && (c.saveData || /(^|-)2g|3g/.test(c.effectiveType || "")) ? 1000 : 0; } // economia de dados: ~1 q/s
function watchStop() { clearTimeout(watch.timer); if (watch.ctl) { watch.ctl.abort(); watch.ctl = null; } }
function watchMsg(t) { watch.msg.textContent = t; watch.msg.hidden = !t; }
async function watchTick() {
  watchStop();
  if (watch.el.hidden || document.hidden) return; // app em 2º plano: não pede quadro (o PC para de capturar)
  let delay = 5000;
  const ctl = watch.ctl = new AbortController();
  try {
    const r = await fetch("/screens/" + watch.dev + ".jpg" + (watch.seq != null ? "?after=" + watch.seq : ""), { headers: authHeaders(), signal: ctl.signal });
    if (r.status === 409) {
      watch.on = false; $("wOn").hidden = false; $("wOff").hidden = true;
      watch.img.hidden = true; $("wBg").hidden = true; watch.seq = null; watchMsg("Supervisão desligada.\nToque em “Ligar” para ver a tela do " + (watch.dev === "pc" ? "PC" : "notebook") + ".");
      watch.info.textContent = "";
    } else {
      watch.on = true; $("wOn").hidden = true; $("wOff").hidden = false;
      watch.endsAt = Date.now() + parseInt(r.headers.get("X-Expira-Em") || "0", 10) * 1000; showLeft();
      if (r.status === 204) {
        delay = 0; // tela parada: o servidor já esperou; mantém a imagem e pergunta de novo
      } else if (r.status === 200) {
        const u = URL.createObjectURL(await r.blob());
        watch.img.src = u;
        try { await watch.img.decode(); } catch (e) {} // só pede o próximo depois de decodificado (celular lento = menos q/s, sem fila)
        watch.img.hidden = false; watchMsg("");
        const old = watch.url; watch.url = u;
        if (watch.el.classList.contains("full") && Date.now() - watch.bgAt > WATCH_BG_EVERY) {
          const oldBg = watch.bgUrl; watch.bgUrl = u; watch.bgAt = Date.now(); $("wBg").src = u; $("wBg").hidden = false;
          if (oldBg && oldBg !== old) URL.revokeObjectURL(oldBg);
        }
        if (old && old !== watch.bgUrl) URL.revokeObjectURL(old);
        delay = watchMinGap(); watch.seq = parseInt(r.headers.get("X-Frame-Seq") || "0", 10);
        await new Promise((res) => requestAnimationFrame(res)); // espera a pintura; não dispara com a aba oculta
      } else {
        const st = (await (await fetch("/screens", { headers: authHeaders() })).json())[watch.dev];
        const nome = watch.dev === "pc" ? "PC" : "NOTEBOOK";
        watchMsg(st.estado === "erro" ? "Não consegui capturar o " + nome.toLowerCase() + ": " + st.erro
          : st.estado === "autorizando" ? `Aguardando autorização na TELA DO ${nome}.\nClique em “Compartilhar” no aviso do GNOME (só na primeira vez).`
          : "Capturando…");
        delay = 1500;
      }
    }
  } catch (e) { if (e.name === "AbortError") return; watchMsg("Sem conexão com o JARVIS."); }
  if (ctl !== watch.ctl) return; // outro tick já assumiu (troca de aparelho, fechar, 2º plano)
  watch.ctl = null;
  watch.timer = setTimeout(watchTick, delay);
}
function watchDropUrls() {
  for (const k of ["url", "bgUrl"]) if (watch[k]) { URL.revokeObjectURL(watch[k]); watch[k] = null; }
  watch.bgAt = 0;
}
function watchSelect(dev) {
  watch.dev = dev; watch.seq = null;
  try { localStorage.setItem("jarvis-watch-dev", dev); } catch (e) {}
  document.querySelectorAll("#wSeg button").forEach((b) => b.classList.toggle("on", b.dataset.dev === dev));
  watch.img.hidden = true; $("wBg").hidden = true; watchMsg("Capturando…");
  watchStop(); watchDropUrls();
  watchTick();
}
document.querySelectorAll("#wSeg button").forEach((b) => b.addEventListener("click", () => watchSelect(b.dataset.dev)));
ON_OPEN.watch = () => {
  document.querySelectorAll("#wSeg button").forEach((b) => b.classList.toggle("on", b.dataset.dev === watch.dev));
  watch.clock = setInterval(showLeft, 1000);   // o relógio só corre com a Supervisão aberta
  watchTick();
};
ON_CLOSE.watch = () => {
  watchFull(false); watchStop(); clearInterval(watch.clock); watch.clock = null;
  watch.img.hidden = true; $("wBg").hidden = true; watchDropUrls();
};
function watchFull(on) {
  watch.el.classList.toggle("full", on);
  watch.rotManual = false;
  if (on && watch.url) { const oldBg = watch.bgUrl; watch.bgUrl = watch.url; watch.bgAt = Date.now(); $("wBg").src = watch.url; $("wBg").hidden = false; if (oldBg && oldBg !== watch.url) URL.revokeObjectURL(oldBg); }
  if (on) { watchAutoRot(); try { watch.el.requestFullscreen?.({ navigationUI: "hide" })?.catch(() => {}); } catch (e) {} }
  else { $("wStage").classList.remove("rot", "fill"); try { if (document.fullscreenElement) document.exitFullscreen(); } catch (e) {} }
}
$("wFull").addEventListener("click", () => watchFull(true));
$("wExit").addEventListener("click", () => watchFull(false));
// Gira sozinho quando o formato da imagem e o da tela do aparelho não combinam (a menos que você mexa no botão).
function watchAutoRot() {
  if (watch.rotManual || !watch.el.classList.contains("full") || !watch.img.naturalWidth) return;
  $("wStage").classList.toggle("rot", (watch.img.naturalWidth > watch.img.naturalHeight) !== (innerWidth > innerHeight));
}
watch.img.addEventListener("load", watchAutoRot);
addEventListener("resize", watchAutoRot);
$("wFill").addEventListener("click", () => $("wStage").classList.toggle("fill"));
$("wRot").addEventListener("click", () => { watch.rotManual = true; $("wStage").classList.toggle("rot"); });
watch.img.addEventListener("dblclick", () => watchFull(!watch.el.classList.contains("full")));
document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement && watch.el.classList.contains("full")) watchFull(false); });
$("wOn").addEventListener("click", async () => { watch.on = true; await fetch("/screens/on", { method: "POST", headers: { ...authHeaders(), "Content-Type": "application/json" }, body: "{}" }); watchMsg("Capturando…"); watchTick(); });
$("wOff").addEventListener("click", async () => { await fetch("/screens/off", { method: "POST", headers: authHeaders() }); watchTick(); });
document.addEventListener("visibilitychange", () => { if (document.hidden) watchStop(); else watchTick(); });

// ---------------------------------------------------------------- Delegações: quem executou cada tarefa (antes era uma página à parte, sem caminho de volta)
const DLG_NAMES = { "jarvis-roteador": ["Roteador", "nível 1 · código, sem IA"], "jarvis-llm": ["Modelo local", "nível 1 · neste PC"], claude: ["Claude", "nível 2 · nuvem"], gemini: ["Gemini", "nível 3 · nuvem"] };
const dlg = { stats: null, live: [], items: [], filter: "", inflight: false, sig: "", timer: null, tick: 0 };
const el = (tag, cls, txt) => { const e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; };
const fmtMs = (ms) => (ms < 1000 ? ms + " ms" : (ms / 1000).toFixed(1) + " s");
const hhmm = (ts) => new Date(ts * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
function dlgLanes() {
  const box = $("lanes"); box.textContent = "";
  for (const ex of Object.keys(DLG_NAMES)) {
    const lane = el("div", "lane");
    const name = el("div", "name"); name.append(el("b", "", DLG_NAMES[ex][0]), el("span", "lvl", DLG_NAMES[ex][1])); lane.append(name);
    const s = (dlg.stats && dlg.stats.por_executor[ex]) || { tarefas: 0, erros: 0, ms_medio: 0 };
    const st = el("div", "stat");
    for (const [k, v] of [["tarefas", s.tarefas], ["erros", s.erros], ["tempo médio", fmtMs(s.ms_medio)]]) { const b = el("span"); b.append(el("b", "", String(v)), " " + k); st.append(b); }
    lane.append(st);
    if (ex === "gemini" && dlg.stats && dlg.stats.quota) {
      const q = dlg.stats.quota.gemini, pct = Math.min(100, Math.round((100 * q.usado) / q.limite));
      const k = (n) => (n >= 1000 ? Math.round(n / 1000) + " mil" : String(n));
      lane.append(el("div", "stat", `janela de ${q.sessao_horas} h: ${k(q.tokens_sessao)} de ${k(q.orcamento_sessao)} tokens (teto do JARVIS)`));
      const bar = el("div", "quota"); const i = el("i"); i.style.width = Math.min(100, Math.round((100 * q.tokens_sessao) / Math.max(1, q.orcamento_sessao))) + "%"; bar.append(i); lane.append(bar);
      lane.append(el("div", "stat", `semana: ${k(q.tokens_semana)} de ${k(q.orcamento_semana)} tokens · ${q.usado} chamadas em ${q.janela_horas} h`));
      if (q.bloqueado_ate) {
        const hh = new Date(q.bloqueado_ate * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
        lane.append(el("div", "job", `Gemini em pausa até ${hh}${q.bloqueio_nota ? " (" + q.bloqueio_nota + ")" : ""}`));
        const free = el("button", "btn", "Liberar agora"); free.type = "button";
        free.addEventListener("click", async () => { await apiJson("/delegations/gemini/block", "POST", { clear: true }); dlgRefresh(true); });
        lane.append(free);
      }
    }
    for (const j of dlg.live.filter((x) => x.executor === ex)) { const d = el("div", "job", j.tarefa); d.title = j.motivo || ""; lane.append(d); }
    box.append(lane);
  }
}
function dlgTiles() {
  const box = $("tiles"); box.textContent = "";
  if (!dlg.stats) return;
  const by = dlg.stats.por_executor, n = (k) => (by[k] || {}).tarefas || 0;
  for (const [label, v] of [["tarefas", dlg.stats.total], ["sem IA (roteador)", n("jarvis-roteador")], ["no modelo local", n("jarvis-llm")], ["modelo local > 10 s", dlg.stats.lentas_10s], ["na nuvem", n("gemini") + n("claude")]]) {
    const t = el("div", "tile"); t.append(el("b", "", String(v)), el("span", "", label)); box.append(t);
  }
}
function dlgInsights(d) {
  const box = $("insights"); box.textContent = "";
  for (const t of d.por_tipo) box.append(el("div", "why", `${t.tipo}: ${t.n} (${t.ok} ok${t.erros ? ", " + t.erros + " com erro" : ""}) · mediana ${fmtMs(t.p50_ms)} · 90%: ${fmtMs(t.p90_ms)}${t.cota ? " · cota " + t.cota : ""}`));
  for (const s of d.sugestoes) box.append(el("div", "tip", s));
  if (!d.sugestoes.length) box.append(el("div", "why", "Sem sugestões agora."));
}
function dlgHist() {
  const box = $("hist"); box.textContent = "";
  if (!dlg.items.length) { box.append(el("div", "empty", "Nada registrado ainda.")); return; }
  for (const r of dlg.items) {
    const row = el("div", "hrow");
    row.append(el("span", "when", hhmm(r.ts)));
    const task = el("span", "task", r.tarefa); if (r.saiu_do_pc) task.append(" ", el("span", "cloud", "nuvem")); row.append(task);
    row.append(el("span", "st " + r.status, r.status));
    const meta = el("div", "meta");
    meta.append(el("span", "", (DLG_NAMES[r.executor] || [r.executor])[0]), el("span", "", fmtMs(r.ms || 0)));
    if (r.motivo) meta.append(el("span", "", r.motivo));
    if ((r.ferramentas || []).length) meta.append(el("span", "", r.ferramentas.join(", ")));
    if (r.erro) meta.append(el("span", "", r.erro));
    row.append(meta); box.append(row);
  }
}
async function dlgRefresh(full) {
  if (dlg.inflight) return;   // sem empilhar requisições quando o servidor está lento
  dlg.inflight = true;
  try {
    const q = dlg.filter ? "&executor=" + dlg.filter : "";
    const d = await apiJson("/delegations?limit=60" + q);
    if (!d.ok) throw new Error(d.status);
    dlg.live = d.body.active; dlg.items = d.body.items;
    if (full) { dlg.stats = (await apiJson("/delegations/stats?hours=24")).body; dlgInsights((await apiJson("/delegations/insights")).body); }
    const sig = JSON.stringify([dlg.live.map((a) => a.id), dlg.items.map((r) => [r.id, r.status, r.ms]), dlg.stats && dlg.stats.total]);
    if (sig !== dlg.sig || full) { dlg.sig = sig; dlgLanes(); dlgHist(); dlgTiles(); }   // sem mudança, o DOM (e a seleção de texto) fica quieto
    else dlgLanes();   // o tempo das tarefas ativas corre
  } catch (e) {} finally { dlg.inflight = false; }
}
function dlgLoop() {
  clearTimeout(dlg.timer);
  if (openMod !== "dlg") return;
  if (!document.hidden) dlgRefresh(dlg.tick++ % 6 === 0);
  dlg.timer = setTimeout(dlgLoop, 1500);
}
ON_OPEN.dlg = () => { dlg.tick = 0; dlg.sig = ""; if (DEMO) { dlgDemo(); return; } dlgLoop(); };
ON_CLOSE.dlg = () => { clearTimeout(dlg.timer); dlg.timer = null; };
$("flt").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-f]"); if (!b) return;
  dlg.filter = b.dataset.f; [...$("flt").children].forEach((x) => x.classList.toggle("on", x === b)); dlgRefresh(false);
});

// ---------------------------------------------------------------- Avisos (push): liga/desliga neste aparelho; o texto do aviso é genérico (nunca o conteúdo)
const b64buf = (s) => { s = s.replace(/-/g, "+").replace(/_/g, "/"); s += "=".repeat((4 - (s.length % 4)) % 4); return Uint8Array.from(atob(s), (c) => c.charCodeAt(0)); };
async function pushState() {
  let on = false;
  try {
    const reg = await navigator.serviceWorker.getRegistration();
    const sub = reg && (await reg.pushManager.getSubscription());
    on = !!sub && Notification.permission === "granted";
  } catch (e) {}
  $("pushText").textContent = on ? "LIGADO" : "DESLIGADO"; $("pushLink").classList.toggle("on", on);
  return on;
}
$("pushLink").addEventListener("click", async () => {
  if (!("serviceWorker" in navigator) || !("PushManager" in window) || !window.isSecureContext) { add("err", "Este navegador não oferece avisos (precisa do app instalado e de HTTPS)."); return; }
  try {
    const reg = await navigator.serviceWorker.ready;
    const existing = await reg.pushManager.getSubscription();
    if (existing) {   // já ligado: desliga
      await fetch("/push/unsubscribe", { method: "POST" }); await existing.unsubscribe(); await pushState();
      add("note", "Avisos desligados neste aparelho."); return;
    }
    if ((await Notification.requestPermission()) !== "granted") { add("err", "Permissão de notificação negada. Libere nas configurações do app."); return; }
    const k = await (await fetch("/push/key")).json();
    const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64buf(k.key) });
    const r = await fetch("/push/subscribe", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(sub.toJSON()) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || ("erro " + r.status));
    await fetch("/push/test", { method: "POST" });
    await pushState();
    add("note", "Avisos ligados. Mandei um aviso de teste: ele aparece mesmo com o app fechado.");
  } catch (err) { add("err", "Não consegui ligar os avisos: " + (err.message || err)); }
});
if (!DEMO) pushState();


// ---------------------------------------------------------------- Visão: sessão remota do Claude Code (PC ou notebook, várias janelas). O JARVIS só leva as mensagens (texto puro, sem modelo no meio)
const VMAX = 3;
const vs = { cur: null, wins: {}, tok: 0, listTimer: 0, starting: false, max: VMAX };
const vTargetName = (t) => (t === "notebook" ? "notebook" : "pc");
const vCwd = (t) => (t === "notebook" ? "~/Projetos/Projeto Jarvis" : "~/Projeto Jarvis");
function vWin(vid, target) {
  let w = vs.wins[vid];
  if (!w) {
    const el = document.createElement("div"); el.className = "vlog"; el.hidden = true; $("vLogs").appendChild(el);
    w = vs.wins[vid] = { vid, target: target || "pc", after: 0, running: false, busy: false, pending: [], el };
  } else if (target && !w.running) w.target = target;
  return w;
}
function vLine(w, cls, build) {
  const d = document.createElement("div"); d.className = "tl " + cls; build(d); w.el.appendChild(d);
  while (w.el.childNodes.length > 400) w.el.removeChild(w.el.firstChild);
  w.el.scrollTop = w.el.scrollHeight;
}
const vSpan = (cls, t) => { const s = document.createElement("span"); s.className = cls; s.textContent = t; return s; };
function visBubble(w, kind, text) {
  if (kind === "voce") vLine(w, "cmd", (d) => d.append(vSpan("pr", "vitor@" + vTargetName(w.target)), vSpan("pd", ":" + vCwd(w.target) + "$"), document.createTextNode(text)));
  else if (kind === "visao") vLine(w, "say", (d) => d.append(vSpan("ps", "visão›"), document.createTextNode(text)));
  else if (kind === "ferramenta") vLine(w, "tool", (d) => (d.textContent = "⚙ " + text));
  else if (kind === "sistema") vLine(w, "sys", (d) => (d.textContent = "# " + text));
}
const vNote = (w, text) => visBubble(w, "sistema", text);
function visRender(w, snap) {
  for (const e of snap.events) {
    w.after = Math.max(w.after, e.i);
    if (e.k !== "fim") visBubble(w, e.k, e.t);
  }
  w.running = !!snap.running; w.busy = !!snap.busy; w.pending = snap.pending || [];
  if (snap.target) w.target = snap.target;
  w.el.classList.toggle("busy", w.running && w.busy);
  if (w.vid === vs.cur) vPaint();
}
function vPaint() {
  const w = vs.wins[vs.cur]; if (!w) return;
  for (const o of Object.values(vs.wins)) o.el.hidden = o !== w;
  $("vSeg").querySelectorAll("button").forEach((b) => { b.classList.toggle("on", b.dataset.dev === w.target); b.disabled = w.running; });
  $("vWake").hidden = w.running; $("vStop").hidden = !w.running;
  $("vState").textContent = !w.running ? "DORMINDO" : w.busy ? "PENSANDO…" : "PRONTO";
  $("vSend").disabled = !w.running;
  $("vTitle").textContent = "visão@" + vTargetName(w.target) + ": " + vCwd(w.target);
  $("vPrompt").textContent = "$";
  const live = Object.values(vs.wins).filter((o) => o.running).length;
  $("visaoPill").textContent = live ? "ACORDADO" : "";
  $("visaoBadge").hidden = !Object.values(vs.wins).some((o) => o.pending.length);
  // abas
  const tabs = $("vTabs"); tabs.textContent = "";
  for (const o of Object.values(vs.wins)) {
    const t = document.createElement("button"); t.type = "button"; t.setAttribute("role", "tab");
    t.className = "vtab" + (o === w ? " on" : "") + (o.pending.length ? " ask" : o.running ? " live" : "");
    t.append(vSpan("dot", ""), document.createTextNode(`${o.vid} · ${vTargetName(o.target)}`));
    t.addEventListener("click", () => vSelect(o.vid));
    if (!o.running && Object.keys(vs.wins).length > 1) {
      const x = vSpan("x", "×"); x.addEventListener("click", (ev) => { ev.stopPropagation(); vClose(o.vid); }); t.appendChild(x);
    }
    tabs.appendChild(t);
  }
  if (Object.keys(vs.wins).length < vs.max) {
    const add = document.createElement("button"); add.type = "button"; add.className = "vtab add"; add.textContent = "+"; add.setAttribute("aria-label", "Nova janela do Visão"); add.title = "Nova janela (outro Visão, no PC ou no notebook)";
    add.addEventListener("click", vNew); tabs.appendChild(add);
  }
  const box = $("vPerm"); box.textContent = "";
  for (const p of w.pending) {
    const c = document.createElement("div"); c.className = "vcard";
    const t = document.createElement("b"); t.textContent = "O Visão pede permissão";
    const code = document.createElement("code"); code.textContent = p.resumo;
    const row = document.createElement("div"); row.className = "row";
    for (const [label, allow, cls] of [["Permitir", true, "go"], ["Negar", false, "stop"]]) {
      const b = document.createElement("button"); b.type = "button"; b.className = "btn " + cls; b.textContent = label;
      b.addEventListener("click", async () => { row.querySelectorAll("button").forEach((x) => (x.disabled = true)); await visCall("/visao/approve", { vid: w.vid, rid: p.rid, allow }, w); });
      row.appendChild(b);
    }
    c.append(t, code, row); box.appendChild(c);
  }
  if (w.pending.length) box.scrollIntoView({ block: "nearest" });
}
function vSelect(vid) { if (vs.cur === vid) return; vs.cur = vid; vPaint(); visLoop(); }
function vClose(vid) {
  const w = vs.wins[vid]; if (!w || w.running) return;
  w.el.remove(); delete vs.wins[vid];
  if (vs.cur === vid) { vs.cur = Object.keys(vs.wins)[0]; visLoop(); }
  vPaint();
}
function vNew() {
  const free = ["1", "2", "3", "4", "5", "6"].find((i) => !vs.wins[i]); if (!free || Object.keys(vs.wins).length >= vs.max) return;
  const w = vWin(free, "pc"); vNote(w, "Nova janela. Escolha PC ou Notebook e toque em Acordar."); vs.cur = free; vPaint(); visLoop();
}
// POST com a digital pedida uma vez, se a conversa ainda estiver travada
async function visCall(path, body, w, depth = 0) {
  const r = await apiJson(path, "POST", { session: sid(), ...body });
  const win = w || vs.wins[vs.cur];
  if (r.status === 403 && depth < 1 && path !== "/visao/stop") {
    try { await jarvisPasskey.unlock(sid()); } catch (e) { if (win) vNote(win, "Não consegui liberar com a digital."); return r; }
    return visCall(path, body, w, depth + 1);
  }
  if (!r.ok && win && r.body && (r.body.detail || r.body.error)) vNote(win, String(r.body.detail || r.body.error));
  return r;
}
async function visLoop() {
  const my = ++vs.tok;
  while (openMod === "visao" && vs.tok === my && vs.cur) {
    const w = vs.wins[vs.cur]; if (!w) break;
    try {
      const r = await apiJson("/visao/events?session=" + encodeURIComponent(sid()) + "&vid=" + w.vid + "&after=" + w.after + "&wait=" + (w.running ? 20 : 3));
      if (vs.tok !== my) break;
      if (r.ok) visRender(w, r.body);
      await new Promise((ok) => setTimeout(ok, r.ok ? (w.running ? 0 : 2500) : r.status === 403 ? 4000 : 3000));
    } catch (e) { await new Promise((ok) => setTimeout(ok, 3000)); }
  }
}
// estado das outras janelas (aba acesa, pedido de permissão pendente) sem manter uma consulta aberta por janela
async function visList() {
  const r = await apiJson("/visao/list?session=" + encodeURIComponent(sid()));
  if (!r.ok) return null;
  vs.max = r.body.max || VMAX;
  for (const x of r.body.windows) {
    const w = vWin(x.vid, x.target);
    if (w.vid !== vs.cur) { w.running = x.running; w.busy = x.busy; if (!x.pending) w.pending = []; else if (!w.pending.length) w.pending = Array.from({ length: x.pending }, (_, i) => ({ rid: "?" + i, resumo: "(abra esta janela para ver)" })); }
  }
  return r.body.windows;
}
async function visWake() {
  const w = vs.wins[vs.cur]; if (!w || vs.starting || w.running) return;
  vs.starting = true; $("vWake").disabled = true;
  try {
    const r = await visCall("/visao/start", { vid: w.vid, target: w.target }, w);
    if (r.ok && r.body && r.body.ok === false) vNote(w, r.body.error || "Não consegui acordar o Visão.");
    visLoop();
  } finally { vs.starting = false; $("vWake").disabled = false; }
}
function visTheme(on) {
  document.body.classList.toggle("vis", on);
  const m = $("themeColor"); if (m) m.content = on ? "#2a0b3b" : "#02060b";
  document.title = on ? "VISÃO" : "JARVIS";
}
function visDemo() {   // ?demo: duas janelas de exemplo, sem rede (para ver e fotografar o visual)
  const a = vWin("1", "pc"), b = vWin("2", "notebook"); a.running = b.running = true; vs.cur = "1";
  visBubble(a, "sistema", "Visão acordou no PC. Abrindo o Projeto Jarvis…"); visBubble(a, "sistema", "Visão pronta no PC. Pode falar.");
  visBubble(a, "voce", "como está o estado do projeto?"); visBubble(a, "visao", "Tudo em ordem, amigo. 850 testes passando e o Jarvis ativo.");
  visBubble(a, "ferramenta", "Read: docs/contexto.md"); a.pending = [{ rid: "d", resumo: "Rodar no PC: git status" }];
  visBubble(b, "sistema", "Visão pronta no notebook. Pode falar."); vPaint();
}
ON_OPEN.visao = async () => {
  visTheme(true);
  if (DEMO) { visDemo(); return; }
  const list = await visList();
  if (!Object.keys(vs.wins).length) vWin("1", "pc");
  for (const w of Object.values(vs.wins)) { w.after = 0; w.el.textContent = ""; }
  vs.cur = vs.wins[vs.cur] ? vs.cur : Object.keys(vs.wins)[0];
  vPaint(); visLoop();
  clearInterval(vs.listTimer); vs.listTimer = setInterval(async () => { if (await visList()) vPaint(); }, 8000);
  if (list === null || !list.length) visWake();   // nenhuma janela viva (ou conversa ainda travada: visCall pede a digital): abre o Visão no PC, como antes
};
ON_CLOSE.visao = () => { vs.tok++; clearInterval(vs.listTimer); visTheme(false); };   // fechar a tela não encerra a sessão: ela continua (e o aviso push chega se algo pedir permissão)
$("visaoTop").addEventListener("click", () => openModule("visao"));
$("vSeg").querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
  const w = vs.wins[vs.cur]; if (!w || w.running) return; w.target = b.dataset.dev; vPaint();
}));
$("vWake").addEventListener("click", visWake);
$("vStop").addEventListener("click", async () => { const w = vs.wins[vs.cur]; if (w) await visCall("/visao/stop", { vid: w.vid }, w); });
$("vForm").addEventListener("submit", async (e) => {
  e.preventDefault(); const w = vs.wins[vs.cur]; const t = $("vText").value.trim(); if (!t || !w || !w.running) return;
  $("vText").value = ""; await visCall("/visao/send", { vid: w.vid, text: t }, w);
});

// ---------------------------------------------------------------- Terminal: comandos do usuário no PC/notebook; digital uma vez por conversa
const term = { dev: "pc", ctrl: null };
const tOut = $("tOut");
let tBuf = "", tRaf = 0;
function tFlush() {
  tRaf = 0;
  const stick = tOut.scrollHeight - tOut.scrollTop - tOut.clientHeight < 80;
  tOut.appendChild(document.createTextNode(tBuf)); tBuf = "";
  while (tOut.childNodes.length > 600) tOut.removeChild(tOut.firstChild);   // poda por nós: barato (antes: reler/reescrever 200 KB)
  if (stick) tOut.scrollTop = tOut.scrollHeight;
}
const tAdd = (t) => { tBuf += t; if (!tRaf) tRaf = requestAnimationFrame(tFlush); };
async function termRun(cmd, extra = {}, depth = 0) {
  const r = await fetch("/terminal/run", { method: "POST", headers: { "Content-Type": "application/json" }, signal: term.ctrl.signal,
    body: JSON.stringify({ session: sid(), target: term.dev, command: cmd, ...extra }) });
  if (r.status === 403 && depth < 2) {
    const j = await r.json().catch(() => ({}));
    if (j.needs === "unlock") { tAdd("🔒 Libere esta conversa com a digital…\n"); await jarvisPasskey.unlock(sid()); return termRun(cmd, {}, depth + 1); }
    throw new Error(j.detail || "negado");
  }
  if (r.status === 409 && depth < 2) {
    const j = await r.json();
    tAdd("⚠️ Comando de risco (" + j.reason + "). Confirme com a digital…\n");
    const credential = await jarvisPasskey.sign(j.options);
    return termRun(cmd, { ticket: j.ticket, credential }, depth + 1);
  }
  if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.detail || ("erro " + r.status)); }
  const reader = r.body.getReader(), dec = new TextDecoder();
  for (;;) { const { value, done } = await reader.read(); if (done) break; tAdd(dec.decode(value, { stream: true })); }
  tAdd(dec.decode());   // descarrega o último caractere UTF-8 que ficou partido
}
$("tForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const cmd = $("tCmd").value.trim();
  if (!cmd || term.ctrl) return;
  $("tCmd").value = ""; term.ctrl = new AbortController(); $("tRun").disabled = true;
  try { if (term.dev === "gemini") { tAdd("✦ " + cmd + "\n…aguardando o Gemini\n"); await termGemini(cmd); } else await termRun(cmd); } catch (err) { if (err.name !== "AbortError") tAdd("✖ " + (err.message || err) + "\n"); }
  term.ctrl = null; $("tRun").disabled = false; $("tCmd").focus();
});
$("tSeg").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-dev]"); if (!b) return; term.dev = b.dataset.dev;
  [...$("tSeg").children].forEach((x) => x.classList.toggle("on", x === b)); tDest(); tAdd("— destino: " + ({ pc: "PC", notebook: "notebook", gemini: "Gemini" })[term.dev] + " —\n");
});
function tDest() {
  const g = term.dev === "gemini";
  $("tCmd").placeholder = g ? "pergunta ao Gemini (vai à nuvem)…" : "comando no " + (term.dev === "pc" ? "PC" : "NOTEBOOK") + "…";
  $("tRun").textContent = g ? "Enviar ao Gemini" : "Rodar no " + (term.dev === "pc" ? "PC" : "notebook");
  $("tNote").textContent = g ? "Gemini: o texto sai do PC (nuvem), sem dados pessoais nem segredos, em modo plan + sandbox. A resposta só aparece aqui."
                             : "A saída só aparece aqui: não vai ao JARVIS nem à nuvem.";
}
async function termGemini(prompt, depth = 0) {
  const r = await fetch("/terminal/gemini", { method: "POST", headers: { "Content-Type": "application/json" }, signal: term.ctrl.signal,
    body: JSON.stringify({ session: sid(), prompt }) });
  if (r.status === 403 && depth < 2) {
    const j = await r.json().catch(() => ({}));
    if (j.needs === "unlock") { tAdd("🔒 Libere esta conversa com a digital…\n"); await jarvisPasskey.unlock(sid()); return termGemini(prompt, depth + 1); }
    throw new Error(j.detail || "negado");
  }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || ("erro " + r.status));
  tAdd(j.resposta + "\n");
}
tDest();
// Parar só interrompe ESTE comando (o servidor mata o processo quando a conexão cai); não derruba chat, Supervisão nem a digital das conversas.
$("tStop").addEventListener("click", () => { if (term.ctrl) { term.ctrl.abort(); tAdd("\n[parado]\n"); } });
ON_OPEN.term = () => setTimeout(() => $("tCmd").focus(), 60);

// ---------------------------------------------------------------- Parar tudo: o servidor interrompe o LLM e a ferramenta em curso e descarta confirmações pendentes
$("stop").addEventListener("click", async () => {
  $("stop").disabled = true;
  try {
    const r = await fetch("/stop", { method: "POST", headers: authHeaders() });
    if (!r.ok) throw new Error(r.status);
  } catch (e) { add("err", "Não consegui enviar o pedido de parar."); }
  finally { $("stop").disabled = false; }
});

// ---------------------------------------------------------------- Aprovações: ações sensíveis esperando o seu OK, explicadas pelo servidor (nunca pelo modelo)
const apprBox = $("approvals");
let apprSeen = new Set();
async function api(path, method = "GET") {
  const r = await fetch(path, { method, headers: authHeaders() });
  return { ok: r.ok, status: r.status, body: await r.json().catch(() => ({})) };
}
function tag(cls, t) { const s = document.createElement("span"); s.className = "tag " + cls; s.textContent = t; return s; }
let apprSig = "";
function renderApprovals(list) {
  orb.alert(list.length > 0); $("hubBadge").hidden = list.length === 0;
  const sig = JSON.stringify(list.map((a) => [a.session, a.tool, a.arguments]));
  if (sig === apprSig) {   // nada mudou: só atualiza a contagem regressiva (sem recriar botões nem reanunciar o aria-live)
    const lefts = apprBox.querySelectorAll(".left");
    list.forEach((a, i) => { if (lefts[i]) lefts[i].textContent = `expira em ${a.seconds_left}s`; });
    return;
  }
  apprSig = sig;
  apprBox.textContent = "";
  for (const a of list) {
    const i = a.info || {};
    const card = document.createElement("div"); card.className = "appr";
    const h = document.createElement("h2"); h.textContent = "Autorizar: " + (i.titulo || a.tool); card.appendChild(h);
    const p = document.createElement("p"); p.textContent = i.efeito || ""; card.appendChild(p);
    const facts = document.createElement("div"); facts.className = "facts";
    facts.appendChild(tag("", "onde: " + (i.onde || "?")));
    facts.appendChild(tag(i.sai_do_pc ? "risk" : "safe", i.sai_do_pc ? "dados saem do PC" : "nada sai do PC"));
    facts.appendChild(tag(i.reversivel ? "safe" : "risk", i.reversivel ? "dá para desfazer" : "não dá para desfazer"));
    facts.appendChild(tag("", "pedido de: " + (i.origem || a.session)));
    card.appendChild(facts);
    const left = document.createElement("div"); left.className = "left"; left.textContent = `expira em ${a.seconds_left}s`; card.appendChild(left);
    const btns = document.createElement("div"); btns.className = "btns";
    const no = document.createElement("button"); no.className = "no"; no.textContent = "Negar";
    const yes = document.createElement("button"); yes.className = "yes"; yes.textContent = "Aprovar";
    const decide = async (what) => {
      yes.disabled = no.disabled = true;
      let r = await api(`/approvals/${encodeURIComponent(a.session)}/${what}`, "POST");
      if (what === "approve" && r.status === 403 && r.body.needs === "unlock") {   // ação que exige a digital: pede e repete uma vez
        try { await jarvisPasskey.unlock(a.session); r = await api(`/approvals/${encodeURIComponent(a.session)}/${what}`, "POST"); }
        catch (e) { add("err", "Digital não confirmada: " + (e.message || e)); yes.disabled = no.disabled = false; return; }
      }
      const res = r.body.result || {};
      if (what === "approve" && r.ok && res.comando) add(res.ok ? "note" : "err", `No ${res.dispositivo}: ${res.comando.slice(0, 160)}\n→ ${res.ok ? "ok" : "falhou (código " + res.codigo + ")"}\n${(res.saida || "(sem saída)").slice(-1500)}`);
      else if (what === "approve") add("note", r.ok ? (r.body.ok ? `Feito: ${i.titulo || a.tool}.` : `Não consegui: ${(res && res.error) || "erro"}`) : "O pedido já expirou ou foi decidido.");
      else add("note", r.ok ? "Negado. Nada foi feito." : "O pedido já tinha sido decidido.");
      pollApprovals();
    };
    no.addEventListener("click", () => decide("deny")); yes.addEventListener("click", () => decide("approve"));
    btns.append(no, yes); card.appendChild(btns);
    apprBox.appendChild(card);
  }
}
async function pollApprovals() {
  if (document.hidden || DEMO) return;
  try {
    const r = await api("/approvals");
    if (!r.ok) return;
    const list = r.body.approvals || [];
    const keys = new Set(list.map((a) => a.session + a.tool + JSON.stringify(a.arguments)));
    if ([...keys].some((k) => !apprSeen.has(k))) { if (navigator.vibrate) navigator.vibrate([120, 60, 120]); orb.flash("listening", 700); }
    apprSeen = keys;
    renderApprovals(list);
  } catch (e) {}
}
setInterval(pollApprovals, 2000);
document.addEventListener("visibilitychange", pollApprovals);
// Voltou ao app: se estava esperando uma resposta, refaz a conexão agora (uma conexão "aberta" de antes de suspender pode estar morta).
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { hiddenAt = Date.now(); return; }
  const away = hiddenAt ? Date.now() - hiddenAt : 0; hiddenAt = 0;
  if (ws && ws.readyState <= 1) { if (busy && away > 3000) ws.close(); return; }   // aberta: se estava ocupada, reabre com resume
  if (!ws) { retry = 0; connect(); }
});

// ---------------------------------------------------------------- modo demonstração (?demo): conteúdo de exemplo para ver a interface sem rede
function dlgDemo() {
  dlg.stats = { total: 184, lentas_10s: 3, por_executor: { "jarvis-roteador": { tarefas: 127, erros: 0, ms_medio: 9 }, "jarvis-llm": { tarefas: 41, erros: 1, ms_medio: 7400 }, gemini: { tarefas: 14, erros: 0, ms_medio: 6900 }, claude: { tarefas: 2, erros: 0, ms_medio: 12000 } }, quota: { gemini: { usado: 14, limite: 200, janela_horas: 24 } } };
  dlg.live = [{ id: 1, executor: "jarvis-llm", tarefa: "resuma o plano do projeto", motivo: "sem rota direta" }];
  const now = Date.now() / 1000;
  dlg.items = [
    { id: 5, ts: now - 20, executor: "jarvis-roteador", tarefa: "status da sexta feira", status: "ok", ms: 7, motivo: "regra do roteador", ferramentas: ["sexta_feira_status"] },
    { id: 4, ts: now - 130, executor: "gemini", tarefa: "resumir README.md", status: "ok", ms: 6600, saiu_do_pc: true, motivo: "tarefa braçal" },
    { id: 3, ts: now - 400, executor: "jarvis-llm", tarefa: "o que é um processo?", status: "ok", ms: 9100, motivo: "sem rota direta" },
    { id: 2, ts: now - 900, executor: "jarvis-roteador", tarefa: "apaga as luzes", status: "erro", ms: 31, erro: "OpenRGB indisponível" },
  ];
  dlgLanes(); dlgTiles(); dlgHist();
  dlgInsights({ por_tipo: [{ tipo: "regra do roteador (sem IA)", n: 127, ok: 127, erros: 0, p50_ms: 9, p90_ms: 22, cota: 0 }], sugestoes: ["“pede pro gemini resumir o readme.md” foi ao modelo local 3 vezes: candidato a regra do roteador."] });
}
function demoBoot() {
  setConn(true, "demo"); ready = true; refreshControls(); setState("idle");
  add("note", "Pronto quando você estiver. Escreva, ou toque na esfera para falar ao vivo.");
  add("user", "Como está o PC agora?");
  add("bot", "pc: carga 2.4 em 16 núcleos, memória 5963 MB livres de 14335 MB, disco 10% usado, temperatura 64 °C\nJARVIS: serviços e Ollama em ordem.");
  add("user", "Apaga as luzes da RAM");
  add("bot", "Luzes da RAM apagadas.");
  $("curTitle").textContent = "Demonstração";
  const q = new URLSearchParams(location.search);
  if (q.has("live")) { liveOn = true; paintLive(); setState("idle"); }
  if (q.has("lock")) { lockEl.hidden = false; }   // só para ver a tela de bloqueio
  if (q.has("still")) document.body.classList.add("still");   // sem transições: captura de tela determinística
  if (q.get("state")) setState(q.get("state"));
  if (q.has("alert")) orb.alert(true), ($("hubBadge").hidden = false);
  const open = q.get("open");
  if (open === "deck") openDeck();
  else if (open && MODS[open]) openModule(open);
}

// ---------------------------------------------------------------- bloqueio do app pela digital
// A digital é pedida AO ABRIR o app e sempre que ele sai da tela (fechar e reabrir 2 s depois pede de novo). Destravado, as ações
// comuns rodam direto pela voz ou texto, sem cartão nem digital no meio da conversa.
const lockEl = $("lock");
let locked = false, authBusy = false, hasPasskey = false;
// Computador: a senha do Linux (a do login) no lugar da digital. `pwNow` guarda o que foi digitado enquanto o desbloqueio ainda não pediu.
let pwWait = null, pwNow = null;
jarvisPasskey.setAskPassword(() => new Promise((resolve) => {
  $("lockMsg").textContent = "Digite a senha do Linux.";
  $("lockPw").hidden = false; $("lockBtn").hidden = true;
  if (pwNow !== null) { const p = pwNow; pwNow = null; resolve(p); return; }
  pwWait = resolve; setTimeout(() => $("lockPass").focus(), 50);
}));
$("lockPw").addEventListener("submit", (e) => {
  e.preventDefault(); const p = $("lockPass").value; $("lockPass").value = ""; if (!p) return;
  if (pwWait) { const r = pwWait; pwWait = null; r(p); } else { pwNow = p; tryUnlock(); }
});
try { hasPasskey = localStorage.getItem("jarvis.haspk") === "1"; } catch (e) {}
function showLock(msg) {
  locked = true; lockEl.hidden = false; if (liveOn) stopLive();
  $("lockMsg").textContent = msg || "Toque para desbloquear com a sua digital.";
}
async function tryUnlock() {
  if (authBusy) return;
  authBusy = true; $("lockBtn").disabled = true;
  try { await jarvisPasskey.unlock(session); locked = false; lockEl.hidden = true; $("lockPw").hidden = true; $("lockBtn").hidden = false; }
  catch (e) { $("lockMsg").textContent = $("lockPw").hidden ? "Não consegui confirmar a digital. Toque para tentar de novo." : (e.message || "Senha incorreta."); if (!$("lockPw").hidden) $("lockPass").focus(); }
  finally { authBusy = false; $("lockBtn").disabled = false; }
}
$("lockBtn").addEventListener("click", tryUnlock);
function lockNow() {   // o app saiu da tela: trava aqui e no servidor (ao reabrir, a digital é pedida de novo)
  if (!hasPasskey || authBusy || DEMO) return;
  showLock();
  fetch("/passkey/lock-device", { method: "POST", keepalive: true }).catch(() => {});
}
document.addEventListener("visibilitychange", () => { if (document.hidden) lockNow(); else if (locked && !authBusy) tryUnlock(); });
addEventListener("pagehide", lockNow);
async function revalidateLock() {   // o servidor esqueceu o desbloqueio (reinício/ociosidade)? uma digital agora, em vez de um cartão de permissão depois
  if (DEMO || !hasPasskey || locked || authBusy) return;
  try {
    const st = await jarvisPasskey.status(session);
    if (st.unlocked) return;
    const a = await jarvisPasskey.attach(session);
    if (!a.unlocked) { showLock(); tryUnlock(); }
  } catch (e) {}
}
async function bootLock() {
  if (DEMO) return;
  if (hasPasskey) showLock("Verificando…");   // sem esperar a rede: nunca mostra o app aberto antes da digital
  try {
    const st = await jarvisPasskey.status(session);
    hasPasskey = !!st.registered || !!st.password;   // computador: a senha do Linux faz o papel da digital
    try { localStorage.setItem("jarvis.haspk", hasPasskey ? "1" : "0"); } catch (e) {}
    if (hasPasskey && !st.unlocked) { showLock(); tryUnlock(); }
    else { locked = false; lockEl.hidden = true; }
  } catch (e) { if (hasPasskey) showLock("Sem conexão. Toque para tentar de novo."); }
}

// ---------------------------------------------------------------- partida
refreshControls();
bootLock();
if (DEMO) demoBoot();
else (async () => {
  const paired = await jarvisAuth.pairFromHash();   // abriu o link do PC? troca o código pela credencial deste aparelho
  if (paired === true) add("note", "Aparelho pareado com o JARVIS. A partir de agora ele renova o acesso sozinho (todo dia às 04:00).");
  else if (paired === false) add("err", "Código de pareamento inválido ou vencido. Gere outro no PC.");
  const key = await jarvisPasskey.registerFromHash((m) => add("err", m));   // abriu o link de cadastro da digital?
  if (key === true) add("note", "Digital cadastrada neste aparelho. Ela será pedida uma vez por conversa para liberar comandos nos terminais.");
  await loadHistory();   // antes de conectar: o histórico não pode apagar os tokens da resposta retomada
  connect();
})();
if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
