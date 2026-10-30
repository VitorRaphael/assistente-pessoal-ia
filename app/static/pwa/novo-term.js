"use strict";
// Terminal do Claude Code no app novo (3 toques). Fala com o MESMO servidor do Visão (`/visao/*`, docs/Visao.md): o Jarvis só leva o texto ao
// Claude Code que roda no PC/notebook e traz a resposta de volta; cada ação que muda algo vira um cartão Permitir/Negar. Uma janela ("1").
// Uso: const t = JarvisTerm.mount({ session, onClose }); t.open(); t.close(); t.demo()
const JarvisTerm = (() => {
  const $ = (id) => document.getElementById(id);
  const CWD = { pc: "~/Projeto Jarvis", notebook: "~/Projetos/Projeto Jarvis" };

  function mount({ session, onClose, demo = false }) {
    const root = $("cterm"), log = $("ctLog"), perm = $("ctPerm"), state = $("ctState"), seg = $("ctSeg"), title = $("ctTitle");
    const w = { vid: "1", target: "pc", after: 0, running: false, busy: false, pending: [] };
    let tok = 0, isOpen = false, starting = false, listTimer = 0;
    const kbd = JarvisKbd.mount({
      root: $("ctKeys"), field: $("ctField"), placeholder: "fale com o Claude Code", enterIcon: "send",
      onEnter: (t) => { kbd.clear(); send(t); }, onClose: () => close(),
    });

    const call = async (path, body) => {
      const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ session, ...body }) });
      return { ok: r.ok, status: r.status, body: await r.json().catch(() => ({})) };
    };
    const get = async (path) => { const r = await fetch(path); return { ok: r.ok, status: r.status, body: await r.json().catch(() => ({})) }; };

    function line(cls, ...nodes) {
      const d = document.createElement("div"); d.className = "cl " + cls; d.append(...nodes); log.appendChild(d);
      while (log.childNodes.length > 400) log.removeChild(log.firstChild);
      log.scrollTop = log.scrollHeight;
    }
    const span = (cls, t) => { const s = document.createElement("span"); s.className = cls; s.textContent = t; return s; };
    function bubble(kind, text) {   // textContent sempre: nunca interpreta HTML vindo do Claude
      if (kind === "voce") line("me", span("pr", "❯ "), document.createTextNode(text));
      else if (kind === "visao") line("ai", span("bu", "● "), document.createTextNode(text));
      else if (kind === "ferramenta") line("tool", document.createTextNode("⏺ " + text));
      else line("sys", document.createTextNode("# " + text));
    }
    function render(snap) {
      for (const e of snap.events) { w.after = Math.max(w.after, e.i); if (e.k !== "fim") bubble(e.k, e.t); }
      w.running = !!snap.running; w.busy = !!snap.busy; w.pending = snap.pending || []; if (snap.target) w.target = snap.target;
      paint();
    }
    function paint() {
      root.classList.toggle("busy", w.running && w.busy);
      state.textContent = !w.running ? "dormindo" : w.busy ? "pensando…" : "pronto";
      title.textContent = "claude@" + w.target + "  " + CWD[w.target];
      seg.querySelectorAll("button").forEach((b) => { b.classList.toggle("on", b.dataset.dev === w.target); b.disabled = w.running; });
      $("ctWake").hidden = w.running; $("ctStop").hidden = !w.running;
      perm.textContent = "";
      for (const p of w.pending) {
        const c = document.createElement("div"); c.className = "ccard";
        const t = document.createElement("b"); t.textContent = "O Claude pede permissão";
        const code = document.createElement("code"); code.textContent = p.resumo;
        const r = document.createElement("div"); r.className = "crow";
        for (const [label, allow, cls] of [["Permitir", true, "go"], ["Negar", false, "no"]]) {
          const b = document.createElement("button"); b.type = "button"; b.className = cls; b.textContent = label;
          b.addEventListener("click", async () => { r.querySelectorAll("button").forEach((x) => (x.disabled = true)); await call("/visao/approve", { vid: w.vid, rid: p.rid, allow }); });
          r.appendChild(b);
        }
        c.append(t, code, r); perm.appendChild(c);
      }
      if (w.pending.length) perm.scrollIntoView({ block: "nearest" });
    }
    async function guarded(path, body) {   // a trava do app já destravou; se o servidor ainda pedir a digital, o app principal a pede
      const r = await call(path, body);
      if (!r.ok && r.body && (r.body.detail || r.body.error)) bubble("sistema", String(r.body.detail || r.body.error));
      return r;
    }
    async function loop() {
      const my = ++tok;
      while (isOpen && tok === my) {
        try {
          const r = await get("/visao/events?session=" + encodeURIComponent(session) + "&vid=" + w.vid + "&after=" + w.after + "&wait=" + (w.running ? 20 : 3));
          if (tok !== my) break;
          if (r.ok) render(r.body);
          await new Promise((ok) => setTimeout(ok, r.ok ? (w.running ? 0 : 2500) : r.status === 403 ? 4000 : 3000));
        } catch (e) { await new Promise((ok) => setTimeout(ok, 3000)); }
      }
    }
    async function list() {
      const r = await get("/visao/list?session=" + encodeURIComponent(session));
      if (!r.ok) return null;
      const x = (r.body.windows || []).find((o) => o.vid === w.vid);
      if (x && !w.running) { w.running = x.running; w.busy = x.busy; w.target = x.target || w.target; paint(); }
      return r.body.windows || [];
    }
    async function wake() {
      if (starting || w.running) return;
      starting = true; $("ctWake").disabled = true;
      try {
        const r = await guarded("/visao/start", { vid: w.vid, target: w.target });
        if (r.ok && r.body && r.body.ok === false) bubble("sistema", r.body.error || "Não consegui acordar o Claude Code.");
        loop();
      } finally { starting = false; $("ctWake").disabled = false; }
    }
    async function send(text) { if (!w.running) { bubble("sistema", "O Claude Code está dormindo. Toque em acordar."); return; } await guarded("/visao/send", { vid: w.vid, text }); }

    async function open() {
      isOpen = true; root.hidden = false; document.body.classList.add("term-open"); kbd.show();
      if (demo) return;
      w.after = 0; log.textContent = "";
      const ws = await list();
      paint(); loop();
      clearInterval(listTimer); listTimer = setInterval(list, 8000);
      if (ws === null || !ws.some((o) => o.vid === w.vid && o.running)) wake();   // nada vivo: acorda no PC
    }
    function close() {
      isOpen = false; tok++; clearInterval(listTimer); root.hidden = true; document.body.classList.remove("term-open"); kbd.hide();
      if (onClose) onClose();   // fechar não encerra a sessão: o Claude continua e o aviso push chega se algo pedir permissão
    }
    seg.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { if (!w.running) { w.target = b.dataset.dev; paint(); } }));
    $("ctWake").addEventListener("click", wake);
    $("ctStop").addEventListener("click", () => guarded("/visao/stop", { vid: w.vid }));
    $("ctClose").addEventListener("click", close);

    function showDemo() {   // ?demo: texto de exemplo, sem rede (para ver e fotografar o visual)
      w.running = true; w.busy = false; w.pending = [{ rid: "d", resumo: "Rodar no PC: git status" }];
      bubble("sistema", "Claude Code acordou no PC. Abrindo o Projeto Jarvis…"); bubble("sistema", "Pronto no PC.");
      bubble("voce", "como está o estado do projeto?"); bubble("visao", "Tudo em ordem. 857 testes passando e o Jarvis ativo.");
      bubble("ferramenta", "Read: docs/contexto.md"); paint(); open();
    }
    return { open, close, demo: showDemo, get isOpen() { return isOpen; } };
  }
  return { mount };
})();
