// Trava por senha (ou PIN) — substitui a digital WebAuthn (pedido do usuário, 2026-10-29). O nome `jarvisPasskey` fica para o resto do app.
// - A senha é definida NO PC (`scripts/parear.sh --senha`). No celular, o campo aceita o preenchimento automático (Samsung Pass / Google),
//   que usa a digital do próprio aparelho; no desktop, o gerenciador de senhas do navegador.
// - jarvisPasskey.unlock(idDaConversa): se a conversa não está destravada, pede a senha (janela própria, ou o campo da página via setAsker).
// - jarvisPasskey.sign(options): senha para aprovar UMA ação de risco (o servidor liga a aprovação ao texto exato).
"use strict";
const jarvisPasskey = (() => {
  const post = async (url, body) => {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || ("erro " + r.status));
    return j;
  };
  const status = async (session) => (await fetch("/passkey/status?session=" + encodeURIComponent(session))).json();

  // ---- pedir a senha: janela simples, criada na hora (estilo por propriedades: vale com a CSP do app) ----
  let asker = null;
  const setAsker = (fn) => { asker = fn; };
  function ask(message) {
    if (asker) return asker(message);
    return new Promise((resolve) => {
      const el = (tag, css, props) => { const e = document.createElement(tag); Object.assign(e.style, css || {}); Object.assign(e, props || {}); return e; };
      const wrap = el("div", { position: "fixed", inset: "0", zIndex: "9999", display: "grid", placeItems: "center", background: "rgba(10,20,40,.45)", backdropFilter: "blur(8px)" });
      const form = el("form", { display: "grid", gap: "10px", width: "min(88vw,340px)", padding: "18px", borderRadius: "18px", background: "#fff", color: "#14233a", font: "16px system-ui,sans-serif", boxShadow: "0 12px 40px rgba(0,0,0,.35)" });
      const title = el("div", { fontWeight: "600" }, { textContent: "Senha do Jarvis" });
      const user = el("input", { position: "absolute", opacity: "0", pointerEvents: "none", height: "0", width: "0" }, { type: "text", name: "username", value: "jarvis", autocomplete: "username", tabIndex: -1 });
      const pw = el("input", { padding: "12px", border: "1px solid #c5d0e0", borderRadius: "10px", font: "inherit" }, { type: "password", name: "password", autocomplete: "current-password", placeholder: "Senha ou PIN" });
      const msg = el("div", { color: "#b3262f", fontSize: "13px", minHeight: "1em" }, { textContent: message || "" });
      const row = el("div", { display: "flex", gap: "8px", justifyContent: "flex-end" });
      const cancel = el("button", { padding: "10px 14px", border: "0", borderRadius: "10px", background: "#eef2f8", font: "inherit" }, { type: "button", textContent: "Cancelar" });
      const ok = el("button", { padding: "10px 16px", border: "0", borderRadius: "10px", background: "#1470ff", color: "#fff", font: "inherit" }, { type: "submit", textContent: "Entrar" });
      row.append(cancel, ok); form.append(title, user, pw, msg, row); wrap.append(form); document.body.append(wrap);
      const done = (v) => { wrap.remove(); resolve(v); };
      form.addEventListener("submit", (e) => { e.preventDefault(); if (pw.value) done(pw.value); });
      cancel.addEventListener("click", () => done(null));
      setTimeout(() => pw.focus(), 50);
    });
  }

  // Destrava a conversa com a senha já digitada (o campo da trava do app novo usa isto). Lança Error com o motivo.
  async function unlockWith(session, password) {   // sempre confere a senha, mesmo que o servidor ache a conversa já destravada
    const a = await post("/passkey/unlock/begin", { session });
    await post("/passkey/unlock/finish", { session, ticket: a.ticket, credential: { password } });
    return true;
  }

  // Pede a senha (repete enquanto estiver errada; Cancelar desiste) e destrava. true ou erro com o motivo.
  async function unlock(session) {
    const st = await status(session);
    if (!st.registered) throw new Error("Ainda não há senha. No PC: scripts/parear.sh --senha");
    if (st.unlocked) return true;
    let note = "";
    for (;;) {
      const pw = await ask(note);
      if (pw == null) throw new Error("cancelado");
      try { return await unlockWith(session, pw); }
      catch (e) { if (!/incorreta|esper/i.test(e.message)) throw e; note = e.message; }
    }
  }

  // Aprovação de uma ação de risco: devolve a "credencial" (a senha) para enviar junto do ticket que o servidor deu.
  async function sign() {
    const pw = await ask("");
    if (pw == null) throw new Error("cancelado");
    return { password: pw };
  }

  const never = async () => null;   // cadastro de digital não existe mais: as chamadas antigas viram "não era um link de cadastro"
  const attach = (session) => post("/passkey/attach", { session });   // conversa nova num aparelho já destravado: sem nova senha

  return { supported: () => true, attach, sign, unlock, unlockWith, setAsker, status, registerFromHash: never, registerFromText: never, lock: (session) => post("/passkey/lock", { session }) };
})();
