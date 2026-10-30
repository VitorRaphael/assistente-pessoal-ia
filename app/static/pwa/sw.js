// Service worker mínimo: deixa o app instalável e abre a casca do painel mesmo sem rede.
// Só a página inicial, o tablet, os ícones e os dois JS compartilhados são guardados; API, voz e WebSocket nunca passam pelo cache.
const CACHE = "jarvis-shell-v38";
const SHELL = ["/", "/tablet", "/pwa/icon-192.png", "/pwa/auth.js?v=1", "/pwa/passkey.js?v=5", "/pwa/orb.js?v=6", "/pwa/live.js?v=3", "/pwa/live-worklet.js?v=1", "/pwa/app.js?v=16", "/pwa/app.css?v=8"];
const SCRIPTS = new Set(["/pwa/auth.js", "/pwa/passkey.js", "/pwa/orb.js", "/pwa/live.js", "/pwa/live-worklet.js", "/pwa/app.js", "/pwa/app.css"]);
const NET_WAIT = 2500;   // rede ruim (relay do Tailscale): depois disto abre a casca guardada

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin) return;
  if (SCRIPTS.has(url.pathname)) {   // JS compartilhado: rápido do cache e atualizado em segundo plano (sem ele o app offline quebrava)
    e.respondWith(caches.match(req, { ignoreSearch: true }).then((hit) => {
      const net = fetch(req).then((r) => { if (r.ok) caches.open(CACHE).then((c) => c.put(req, r.clone())); return r; });
      return hit || net;
    }));
    return;
  }
  if (req.mode !== "navigate") return;
  const key = url.pathname === "/tablet" ? "/tablet" : url.pathname === "/" || url.pathname === "/ui" ? "/" : null;
  if (!key) return;   // /painel e demais: rede normal (antes, qualquer página era guardada como se fosse o app)
  e.respondWith((async () => {
    try {
      const r = await Promise.race([fetch(req), new Promise((_, no) => setTimeout(no, NET_WAIT))]);
      if (r.ok) caches.open(CACHE).then((c) => c.put(key, r.clone()));   // erro 500 / portal cativo nunca vira a casca
      return r;
    } catch (err) {
      return (await caches.match(key)) || fetch(req);
    }
  })());
});

// Avisos (Web Push): o texto é sempre genérico (o servidor nunca manda o conteúdo da resposta).
self.addEventListener("push", (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (err) {}
  e.waitUntil(self.registration.showNotification(d.title || "Jarvis", {
    body: d.body || "Há novidade no Jarvis.", icon: "/pwa/icon-192.png", badge: "/pwa/icon-192.png", tag: d.kind || "jarvis", renotify: true }));
});
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((list) => {
    const open = list.find((c) => new URL(c.url).origin === location.origin);
    return open ? open.focus() : self.clients.openWindow("/");
  }));
});
