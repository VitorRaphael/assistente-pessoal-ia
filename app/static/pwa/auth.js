// Acesso por aparelho (docs/Seguranca-Acesso.md). Carregado antes do script de cada página.
// - Pareamento: abrir o link do PC (#pair=CÓDIGO) uma vez; o código sai da barra de endereços e vira credencial deste aparelho.
// - Renovação: o token vence todo dia às 04:00; a página renova sozinha (com o segredo do aparelho) antes de vencer ou ao receber 401.
// - Todas as chamadas à API do próprio servidor passam por aqui (fetch embrulhado); o WebSocket usa jarvisAuth.ensure() antes de abrir.
"use strict";
const jarvisAuth = (() => {
  const DEV = "jarvis-device", TOK = "jarvis-token", EXP = "jarvis-token-exp";
  const get = (k) => { try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } };
  const put = (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} };
  const device = () => { try { return JSON.parse(get(DEV) || "null"); } catch (e) { return null; } };
  const store = (d) => { put(DEV, JSON.stringify({ id: d.device_id, secret: d.secret })); put(TOK, d.token); put(EXP, String(d.expires_at)); };
  const expiring = () => !!device() && (Number(get(EXP)) * 1000 - Date.now() < 60000);   // sem validade guardada = renovar
  let inflight = null;

  // `rejected` = token que o servidor acabou de recusar (401): renova mesmo "dentro da validade", salvo se outra aba já trocou
  async function doRefresh(rejected) {
    const dev = device();
    if (!dev) return false;
    const call = async () => {
      // outra aba/janela pode ter renovado enquanto esperávamos a vez: não gaste o segredo duas vezes
      if (!expiring() && (!rejected || get(TOK) !== rejected)) return true;
      const cur = device();
      const r = await fetch("/auth/token", { method: "POST", headers: { "Content-Type": "application/json" },
                                             body: JSON.stringify({ device_id: cur.id, secret: cur.secret }) });
      if (!r.ok) return false;
      store(await r.json());
      return true;
    };
    try { return navigator.locks ? await navigator.locks.request("jarvis-refresh", call) : await call(); } catch (e) { return false; }
  }
  const refresh = (rejected) => (inflight ||= doRefresh(rejected).finally(() => { inflight = null; }));
  const ensure = async () => { if (expiring()) await refresh(); };

  // Pareamento por link: https://…/#pair=CÓDIGO  -> true (ok) | false (código ruim) | null (não era um link de pareamento)
  async function pairFromHash() {
    const m = /(?:^|[#&])pair=([^&]+)/.exec(location.hash || "");
    if (!m) return null;
    const code = decodeURIComponent(m[1]);
    try { history.replaceState(null, "", location.pathname + location.search); } catch (e) {}   // o código não fica na barra
    try {
      const r = await fetch("/auth/pair", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code }) });
      if (!r.ok) return false;
      store(await r.json());
      return true;
    } catch (e) { return false; }
  }

  // Pareamento por texto colado (app instalado, que não recebe o #pair= do link): aceita o link inteiro ou só o código.
  // true (ok) | false (código ruim) | null (o texto não parece um código de pareamento: trate como token fixo)
  async function pairFromText(text) {
    const t = String(text || "").trim();
    const m = /pair=([A-Za-z0-9_-]{8,80})/.exec(t) || /^([A-Za-z0-9_-]{16,80})$/.exec(t);
    if (!m) return null;
    try {
      const r = await fetch("/auth/pair", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code: m[1] }) });
      if (!r.ok) return false;
      store(await r.json());
      return true;
    } catch (e) { return false; }
  }

  // fetch embrulhado: só para o próprio servidor, fora de /auth/. Põe o token vigente e, se vier 401, renova e repete uma vez.
  const rawFetch = window.fetch.bind(window);
  const withToken = (init) => {
    const h = new Headers((init && init.headers) || {});
    if (get(TOK)) h.set("X-Jarvis-Token", get(TOK));
    return { ...(init || {}), headers: h };
  };
  window.fetch = async (input, init) => {
    const url = typeof input === "string" ? input : (input && input.url) || "";
    let ours = false;
    try { ours = new URL(url, location.href).origin === location.origin; } catch (e) {}   // "//outro.host/..." começa com "/" mas NÃO é o nosso servidor: o token não sai daqui
    if (!ours || url.includes("/auth/") || !device()) return rawFetch(input, init);
    await ensure();
    const sent = get(TOK);
    const r = await rawFetch(input, withToken(init));
    if (r.status !== 401 || !(await refresh(sent))) return r;
    return rawFetch(input, withToken(init));
  };
  setInterval(() => { if (device() && !document.hidden) ensure(); }, 30000);   // página aberta de madrugada: renova perto das 04:00
  document.addEventListener("visibilitychange", () => { if (!document.hidden) ensure(); });

  return { device, refresh, ensure, pairFromHash, pairFromText, paired: () => !!device() };
})();
