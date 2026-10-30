"use strict";
// JARVIS — app novo (docs/Novo-App-Jarvis.md). Uma tela só: o ícone vivo, a saudação falada e a conversa ao vivo já ligada.
// Reaproveita o que já funciona no app atual: auth.js (aparelho pareado), passkey.js (digital), live.js (voz) e o mesmo protocolo do /ws.
// Gestos: 1 toque interrompe · 2 toques alternam voz/texto (teclado próprio, novo-kbd.js) · 3 toques abrem o terminal do Claude Code (novo-term.js, o Visão).
const $ = (id) => document.getElementById(id);
const Q = new URLSearchParams(location.search), DEMO = Q.has("demo");
// O ícone é o orbe holográfico (orb.js, o mesmo do app antigo); quando o Claude trabalha, entra em cena a rede 3D com o mascote (blob.js).
const orb = JarvisSphere.mount($("orb")), mascote = JarvisBlob.mount($("blob")); mascote.stop();
const blob = {
  claude: false,
  setState(s) { orb.setState(s); if (this.claude) mascote.setState(s); },
  setMode(m) { this.claude = m === "claude"; $("figure").classList.toggle("claude", this.claude); if (this.claude) { mascote.setMode("claude"); mascote.setState(document.body.dataset.state || "idle"); } else { mascote.setMode("core"); setTimeout(() => !this.claude && mascote.stop(), 800); } },
  setLevel(v) { orb.setLevel(v); if (this.claude) mascote.setLevel(v); },
  token() { orb.token(); if (this.claude) mascote.token(); },
  burst() { orb.burst(8); if (this.claude) mascote.burst(); },
  greet() { orb.burst(10); if (this.claude) mascote.greet(); },
  stop() { orb.stop(); mascote.stop(); },
  snap() { mascote.snap(); },
};
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

// mesma sessão do app atual (a memória da conversa continua de um para o outro)
const sid = () => { try { return localStorage.getItem("jarvis.sid") || newSid(); } catch { return "web-temp"; } };
const newSid = () => { const id = "web-" + Math.random().toString(36).slice(2, 10); try { localStorage.setItem("jarvis.sid", id); } catch {} return id; };
const session = sid();
const tokenStore = { get() { try { return localStorage.getItem("jarvis-token") || ""; } catch (e) { return ""; } } };

let ws = null, ready = false, busy = false, retry = 0, reconnectTimer = 0, answer = "", pendingWav = null;
let live = null, liveOn = false, needTap = false, mode = "voice", manualClaude = false, claudeBusy = false, speakingNow = false;

// ---------------------------------------------------------------- estado e legenda
const HINTS = { offline: "conectando…", error: "algo deu errado" };
function setState(s) {
  document.body.dataset.state = s; blob.setState(s);
  if (!needTap) $("hint").textContent = HINTS[s] || "";
}
const lockMsg = (t) => { $("lockMsg").textContent = t; };
function hint(t) { $("hint").textContent = t; }
let fadeTimer = 0;
function caption(said, reply) {
  const c = $("caption"); c.classList.remove("fade"); clearTimeout(fadeTimer);
  if (said !== undefined) $("said").textContent = said;
  if (reply !== undefined) $("reply").textContent = reply;   // textContent: nunca interpreta HTML vindo do modelo
  fadeTimer = setTimeout(() => { if (!busy) c.classList.add("fade"); }, 16000);
}
function setMode(m) {
  mode = m; document.body.dataset.mode = m;
  $("textbar").hidden = m !== "text"; if (m === "text") kb.show(); else kb.hide();   // antes o atributo hidden nunca saía e o campo de texto não aparecia
}
const kb = JarvisKbd.mount({ root: $("kb"), field: $("textField"), onEnter: (t) => { kb.clear(); sendText(t); }, onClose: () => toggleMode() });
const cterm = JarvisTerm.mount({ session, demo: DEMO, onClose: () => { if (mode === "voice" && !locked) wake(); } });
function paintClaude() { blob.setMode(manualClaude || claudeBusy ? "claude" : "core"); }

// ---------------------------------------------------------------- saudação
function greetingText(d = new Date()) {
  const h = d.getHours();
  const [oi, periodo] = h >= 5 && h < 12 ? ["Bom dia", "manhã"] : h >= 12 && h < 18 ? ["Boa tarde", "tarde"] : ["Boa noite", "noite"];
  const dia = new Intl.DateTimeFormat("pt-BR", { weekday: "long" }).format(d);
  return `${oi}, senhor. O que deseja fazer nesta linda ${periodo} de ${dia}?`;
}

// ---------------------------------------------------------------- conexão (mesmo protocolo do app atual)
const pendingStore = {
  get() { try { const p = JSON.parse(localStorage.getItem("jarvis.pending") || "null"); return p && p.sid === session && Date.now() - p.t < 20 * 60 * 1000 ? p : null; } catch (e) { return null; } },
  set(q) { try { localStorage.setItem("jarvis.pending", JSON.stringify({ sid: session, q: q.slice(0, 200), t: Date.now() })); } catch (e) {} },
  clear() { try { localStorage.removeItem("jarvis.pending"); } catch (e) {} },
};
if (pendingStore.get()) busy = true;

async function connect() {
  if (DEMO) return;
  clearTimeout(reconnectTimer); setState("offline");
  try { await jarvisAuth.ensure(); } catch (e) {}
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const protocols = tokenStore.get() ? ["jarvis", "tk." + tokenStore.get()] : [];
  const resume = pendingStore.get() ? "&resume=1" : "";
  ws = new WebSocket(`${proto}://${location.host}/ws?session_id=${encodeURIComponent(session)}${resume}`, protocols);
  ws.binaryType = "arraybuffer";
  ws.onmessage = (ev) => { if (typeof ev.data === "string") handle(JSON.parse(ev.data)); else if (live) live.enqueue(ev.data); };   // binário = uma frase falada
  ws.onclose = (ev) => {
    if (ev.code === 4401 && !ready) { if (jarvisAuth.paired()) jarvisAuth.refresh(); else hint("Aparelho não pareado. Abra o link de pareamento gerado no PC."); }
    ready = false; ws = null; setState("offline");
    reconnectTimer = setTimeout(connect, Math.min(500 * 2 ** retry++, 8000));
  };
  ws.onerror = () => ws && ws.close();
}
function handle(m) {
  switch (m.type) {
    case "ready": ready = true; retry = 0; revalidateLock(); setState(busy ? "thinking" : "idle"); if (liveOn) ws.send("\x01live:on"); pollJobs(); break;
    case "resume":
      if (!m.found) { finishTurn("idle"); caption("", "Perdi a resposta desse pedido. Pode repetir, senhor?"); break; }
      answer = ""; busy = true; setState("thinking"); caption(m.question || "", ""); break;
    case "transcript": caption(m.message, ""); setState("thinking"); if (/\bol[aá]\b.*\bj[aá]rvis\b/i.test(m.message)) blob.greet(); break;
    case "token": answer += m.message; caption(undefined, answer); setState("speaking"); blob.token(); break;
    case "done": caption(undefined, m.message); finishTurn("idle"); blob.burst(); break;
    case "stopped": finishTurn("idle"); break;
    case "error":
      finishTurn(m.code === "no_speech" ? "idle" : "error");
      if (m.code !== "no_speech") caption(undefined, m.message || "Erro do servidor."); break;
  }
}
function finishTurn(state) {
  pendingStore.clear(); busy = false; answer = "";
  setState(liveOn && live && live.playing && state === "idle" ? "speaking" : state);
  if (pendingWav) { const w = pendingWav; pendingWav = null; setTimeout(() => sendUtterance(w), 0); }
}
function beginTurn(said) { pendingStore.set(said); busy = true; answer = ""; setState("thinking"); caption(said, ""); blob.burst(); }
function sendText(v) {
  v = v.trim();
  if (!v || !ready || busy) return;
  beginTurn(v); ws.send(v);
}
function sendUtterance(wav) {
  if (!ready || !ws) return;
  if (busy) { pendingWav = wav; return; }
  beginTurn("…"); ws.send(wav);
}
function stopAll() { fetch("/stop", { method: "POST" }).catch(() => {}); if (live) live.stopPlayback(); }

// ---------------------------------------------------------------- conversa ao vivo (já vem ligada)
async function startLive() {
  if (liveOn) return true;
  if (mode !== "voice" || cterm.isOpen) return false;
  if (!JarvisLive.supported()) { hint("microfone indisponível aqui: abra por endereço seguro (https)"); return false; }
  const l = new JarvisLive.Live({
    onSpeechStart: () => { if (busy && ws && ws.readyState === 1) ws.send("\x01barge"); if (!busy || !l.playing) setState("listening"); },
    onUtterance: (wav) => sendUtterance(wav),
    onDiscard: () => { if (!busy) setState("idle"); },
    onBarge: () => { if (ws && ws.readyState === 1) ws.send("\x01barge"); },
    onLevel: (v) => blob.setLevel(v),
    onPlayState: (p) => { speakingNow = p; if (p) setState("speaking"); else if (!busy) setState("idle"); },
  });
  try {
    // sem um toque prévio o navegador pode deixar o áudio suspenso: não espera para sempre, pede um toque
    await Promise.race([l.start(), wait(2500).then(() => { throw new Error("suspenso"); })]);
    if (l.ctx.state !== "running") throw new Error("suspenso");
  } catch (e) {
    l.stop();
    needTap = true; hint(e.name === "NotAllowedError" ? "microfone negado nas permissões do navegador" : "toque na tela para acordar o Jarvis");
    return false;
  }
  live = l; liveOn = true; needTap = false; hint("");
  if (ws && ws.readyState === 1) ws.send("\x01live:on");
  setState(busy ? "thinking" : "idle");
  return true;
}
function stopLive() {
  if (!liveOn) return;
  liveOn = false; if (live) live.stop(); live = null; pendingWav = null;
  if (ws && ws.readyState === 1) ws.send("\x01live:off");
  if (!busy) setState(ready ? "idle" : "offline");
}
async function wake() {
  const ok = await startLive();
  return ok;
}

// ---------------------------------------------------------------- gestos
let taps = 0, tapTimer = 0;
document.addEventListener("pointerup", (e) => {
  if (e.target.closest("#tools,#jobs,#jobsPop,#toolsPop,#textbar,#cterm,#lock")) return;
  closePops();
  if (needTap) { wake(); return; }   // o primeiro toque só acorda (libera o áudio do navegador)
  taps++; clearTimeout(tapTimer);
  tapTimer = setTimeout(() => { const n = taps; taps = 0; onTaps(n); }, 360);
});
function onTaps(n) {
  if (n >= 3) visao();
  else if (n === 2) toggleMode();
  else if (busy || speakingNow) stopAll();
}
async function toggleMode() {
  if (mode === "voice") { stopLive(); setMode("text"); hint(""); }
  else { setMode("voice"); await wake(); }
}
function visao() {   // 3 toques: terminal do Claude Code (o microfone fica quieto enquanto ele está aberto)
  if (cterm.isOpen) return;
  stopLive(); closePops(); cterm.open();
}
$("figure").addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggleMode(); } });

// ---------------------------------------------------------------- cantos: ferramentas e delegações
function closePops() { $("jobsPop").hidden = true; $("toolsPop").hidden = true; }
$("tools").addEventListener("click", () => { const o = $("toolsPop").hidden; closePops(); $("toolsPop").hidden = !o; });
$("jobs").addEventListener("click", () => { const o = $("jobsPop").hidden; closePops(); $("jobsPop").hidden = !o; });
async function pollJobs() {
  if (DEMO || document.hidden || !ready) return;
  try {
    const r = await fetch("/delegations?limit=1"); if (!r.ok) return;
    const act = (await r.json()).active || [], pop = $("jobsPop");
    $("jobs").dataset.n = String(act.length); $("jobsN").textContent = String(act.length);
    pop.replaceChildren(...(act.length ? act : [{ tarefa: "Nada em andamento." }]).map((a) => {
      const d = document.createElement("div"); d.textContent = a.tarefa || a.task || "tarefa";
      if (a.executor) { const s = document.createElement("small"); s.textContent = a.executor; d.append(s); }
      return d;
    }));
    claudeBusy = act.some((a) => /claude/i.test(a.executor || "")); paintClaude();
  } catch (e) {}
}
setInterval(pollJobs, 6000);

// ---------------------------------------------------------------- trava pela digital/senha do próprio aparelho (WebAuthn; 1ª vez cadastra sozinho)
const lockEl = $("lock");
let locked = false, authBusy = false, hasPasskey = false, unlockWaiters = [];
try { hasPasskey = localStorage.getItem("jarvis.haspk") === "1"; } catch (e) {}
// Computador: a senha do Linux no lugar da digital (o servidor avisa em /passkey/status). `pwNow` guarda o que foi digitado até o desbloqueio pedir.
let pwWait = null, pwNow = null;
const pwMode = () => !$("lockPw").hidden;
jarvisPasskey.setAskPassword(() => new Promise((resolve) => {
  lockMsg("Digite a senha do Linux."); $("lockPw").hidden = false; $("lockBtn").hidden = true;
  if (pwNow !== null) { const p = pwNow; pwNow = null; resolve(p); return; }
  pwWait = resolve; setTimeout(() => $("lockPass").focus(), 50);
}));
$("lockPw").addEventListener("submit", (e) => {
  e.preventDefault(); const p = $("lockPass").value; $("lockPass").value = ""; if (!p) return;
  if (pwWait) { const r = pwWait; pwWait = null; r(p); } else { pwNow = p; tryUnlock(); }
});
function released() { locked = false; lockMsg(""); lockEl.hidden = true; $("lockPw").hidden = true; $("lockBtn").hidden = false; unlockWaiters.splice(0).forEach((f) => f()); }
function showLock() { locked = true; lockEl.hidden = false; if (liveOn) stopLive(); }
function lockError(e) {
  if (pwMode()) return (e && e.message) || "Senha incorreta.";
  const n = (e && e.name) || "";
  if (n === "NotAllowedError" || n === "AbortError") return "Toque no ícone e confirme com a digital ou a senha do celular.";
  if (n === "NotSupportedError" || n === "SecurityError") return "Este navegador não liberou a digital aqui (precisa ser o endereço HTTPS do Jarvis).";
  return (e && e.message) || "Não consegui destravar. Toque para tentar de novo.";
}
async function tryUnlock() {   // o sistema do celular pede a digital (ou o padrão/PIN); na 1ª vez cadastra o aparelho no mesmo gesto
  if (authBusy) return;
  authBusy = true; $("lockBtn").disabled = true;
  try {
    await jarvisPasskey.unlock(session);
    hasPasskey = true; try { localStorage.setItem("jarvis.haspk", "1"); } catch (e) {}
    released();
  } catch (e) { lockMsg(lockError(e)); }
  finally { authBusy = false; $("lockBtn").disabled = false; }
}
$("lockBtn").addEventListener("click", tryUnlock);
const whenUnlocked = () => (locked ? new Promise((r) => unlockWaiters.push(r)) : Promise.resolve());
function lockNow() {
  if (authBusy || DEMO) return;
  showLock(); fetch("/passkey/lock-device", { method: "POST", keepalive: true }).catch(() => {});
}
document.addEventListener("visibilitychange", async () => {
  if (document.hidden) { stopLive(); lockNow(); return; }
  if (locked && !authBusy) tryUnlock();
  await whenUnlocked(); if (mode === "voice") wake(); pollJobs();
});
addEventListener("pagehide", lockNow);
async function revalidateLock() {   // o servidor reiniciou ou o desbloqueio venceu: pede de novo
  if (DEMO || locked || authBusy) return;
  try {
    const st = await jarvisPasskey.status(session);
    if (st.unlocked) return;
    const a = await jarvisPasskey.attach(session);
    if (!a.unlocked) { showLock(); tryUnlock(); }
  } catch (e) {}
}
async function bootLock() {
  if (DEMO) return;
  showLock();   // nunca mostra o app aberto antes da digital/senha
  try { await fetch("/passkey/lock-device", { method: "POST" }); } catch (e) {}   // abrir o app SEMPRE pede de novo, mesmo que o servidor ainda ache o aparelho liberado
  await tryUnlock();
}

// ---------------------------------------------------------------- partida
const SPLASH_MS = matchMedia("(prefers-reduced-motion: reduce)").matches ? 1200 : 3200;
async function boot() {
  const splash = wait(SPLASH_MS);
  const paired = await jarvisAuth.pairFromHash();
  if (paired === false) hint("Código de pareamento inválido ou vencido. Gere outro no PC.");
  connect();
  await Promise.all([splash, bootLock()]);
  await whenUnlocked();
  $("splash").remove();
  await wake();   // liga o microfone (a saudação só vem quando o usuário diz "Olá Jarvis"; quem responde é o servidor)
}
function demo() {
  const s = Q.get("state") || "idle";
  if (Q.has("nosplash")) $("splash").remove();
  else setTimeout(() => $("splash").remove(), SPLASH_MS);
  setState(s); if (Q.get("mode") === "claude") { manualClaude = true; paintClaude(); }
  if (Q.get("view") === "text") setMode("text");
  if (Q.get("view") === "term") cterm.demo();
  if (Q.has("lock")) showLock();   // só para conferir o visual da trava
  caption("Como está minha agenda para a semana?", greetingText());
  if (Q.has("still")) { blob.stop(); blob.snap(1.3, Q.has("glitch")); }
  addEventListener("keydown", (e) => { const k = { 1: "idle", 2: "listening", 3: "thinking", 4: "speaking", 5: "error", 6: "offline" }[e.key]; if (k) setState(k); if (e.key === "c") visao(); });
}
if (DEMO) demo(); else boot();
// Service worker: sem ele o Chrome do Android não oferece "Instalar app" (o manifesto sozinho não basta).
if ("serviceWorker" in navigator && window.isSecureContext && !DEMO) navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
