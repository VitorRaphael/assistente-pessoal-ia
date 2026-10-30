// Digital/rosto (WebAuthn) por conversa — docs/Plano-Comandos-pelo-Telefone.md. Carregado depois de auth.js (que embrulha o fetch).
// - Cadastro: abrir o link do PC (#passkey=CÓDIGO) neste aparelho já pareado e usar a digital.
// - Destravar: jarvisPasskey.unlock(idDaConversa) pede a digital e libera os comandos dessa conversa por tempo limitado.
"use strict";
const jarvisPasskey = (() => {
  const b2buf = (s) => { s = s.replace(/-/g, "+").replace(/_/g, "/"); s += "=".repeat((4 - (s.length % 4)) % 4); return Uint8Array.from(atob(s), (c) => c.charCodeAt(0)).buffer; };
  const buf2b = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const post = async (url, body) => {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || ("erro " + r.status));
    return j;
  };
  const supported = () => !!(window.PublicKeyCredential && navigator.credentials && window.isSecureContext);

  // O aparelho tem leitor próprio (digital/rosto/senha do celular, Windows Hello, Touch ID)? Se não (PC Linux), aceita outro dispositivo.
  const hasPlatform = async () => { try { return !!(window.PublicKeyCredential && await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable()); } catch (e) { return false; } };

  // Cadastra a digital/senha DESTE aparelho (o sistema pede a digital ou o padrão/PIN do celular). Sem `code`: 1ª vez, sem passo no PC.
  async function register(code, session) {
    const o = await post("/passkey/register/begin", { code: code || null, platform: await hasPlatform() });
    o.challenge = b2buf(o.challenge);
    o.user.id = b2buf(o.user.id);
    (o.excludeCredentials || []).forEach((c) => { c.id = b2buf(c.id); });
    const c = await navigator.credentials.create({ publicKey: o });
    return post("/passkey/register/finish", { code: code || null, session: session || null, credential: {
      id: c.id, rawId: buf2b(c.rawId), type: c.type, clientExtensionResults: c.getClientExtensionResults(),
      response: { attestationObject: buf2b(c.response.attestationObject), clientDataJSON: buf2b(c.response.clientDataJSON) } } });
  }

  // true = cadastrou | false = falhou (mostra o motivo) | null = não era um link de cadastro
  async function registerFromHash(say) {
    const m = /(?:^|[#&])passkey=([^&]+)/.exec(location.hash || "");
    if (!m) return null;
    const code = decodeURIComponent(m[1]);
    try { history.replaceState(null, "", location.pathname + location.search); } catch (e) {}
    if (!supported()) { say("Este navegador não oferece digital (precisa de HTTPS e Chrome/Samsung Internet atualizado)."); return false; }
    try { await register(code); return true; } catch (e) { say("Cadastro da digital falhou: " + e.message); return false; }
  }

  // App instalado (não recebe o #passkey= do link): o link/código colado no campo de mensagem. null = o texto não era um cadastro.
  async function registerFromText(text, say) {
    const m = /passkey=([A-Za-z0-9_-]{8,80})/.exec(String(text || ""));
    if (!m) return null;
    if (!supported()) { say("Este navegador não oferece digital (precisa de HTTPS e Chrome/Samsung Internet atualizado)."); return false; }
    try { await register(m[1]); return true; } catch (e) { say("Cadastro da digital falhou: " + e.message); return false; }
  }

  const status = async (session) => (await fetch("/passkey/status?session=" + encodeURIComponent(session))).json();

  // Pede a digital do aparelho para as opções (desafio) do servidor e devolve a assinatura pronta para enviar de volta.
  async function sign(options) {
    const o = { ...options, challenge: b2buf(options.challenge) };
    o.allowCredentials = (options.allowCredentials || []).map((c) => ({ ...c, id: b2buf(c.id) }));
    const c = await navigator.credentials.get({ publicKey: o });
    return { id: c.id, rawId: buf2b(c.rawId), type: c.type, clientExtensionResults: c.getClientExtensionResults(),
      response: { authenticatorData: buf2b(c.response.authenticatorData), clientDataJSON: buf2b(c.response.clientDataJSON),
                  signature: buf2b(c.response.signature), userHandle: c.response.userHandle ? buf2b(c.response.userHandle) : null } };
  }

  // Pede a digital/senha do aparelho se a conversa ainda não está destravada. Devolve true (liberada) ou lança erro com o motivo.
  // Computador (sem leitor de digital): o servidor avisa em /passkey/status (`password`) e a senha do Linux, pedida por `askPassword`
  // (a tela de bloqueio do app a define), destrava a conversa. A senha só vai ao servidor, por esta chamada; nada fica guardado aqui.
  let askPassword = null;
  async function unlock(session) {
    const st0 = await status(session);
    if (st0.password && askPassword) {
      if (st0.unlocked) return true;
      const password = await askPassword();
      await post("/passkey/unlock/password", { session, password });
      return true;
    }
    if (!supported()) throw new Error("Este navegador não oferece digital (precisa de HTTPS).");
    const st = await status(session);
    if (!st.registered) { await register(null, session); return true; }   // 1ª vez: o próprio cadastro já destrava
    if (st.unlocked) return true;
    const a = await post("/passkey/unlock/begin", { session });
    const credential = await sign(a.options);
    await post("/passkey/unlock/finish", { session, ticket: a.ticket, credential });
    return true;
  }

  const attach = (session) => post("/passkey/attach", { session });   // conversa nova num aparelho já destravado: sem nova digital

  return { setAskPassword: (fn) => { askPassword = fn; }, supported, attach, sign, registerFromHash, registerFromText, unlock, status, lock: (session) => post("/passkey/lock", { session }) };
})();
