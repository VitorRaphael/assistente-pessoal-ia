// Service worker mínimo: deixa o app instalável e abre a casca do painel mesmo sem rede.
// Só a página inicial e os ícones são guardados; API, voz e WebSocket nunca passam pelo cache.
const CACHE = "jarvis-shell-v4";
const SHELL = ["/", "/tablet", "/pwa/icon-192.png"];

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
  if (req.mode === "navigate") {  // rede primeiro (painel sempre atual); sem rede, a casca guardada
    e.respondWith(fetch(req).then((r) => { caches.open(CACHE).then((c) => c.put(url.pathname === "/tablet" ? "/tablet" : "/", r.clone())); return r; })
      .catch(() => caches.match(url.pathname === "/tablet" ? "/tablet" : "/")));
  }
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
