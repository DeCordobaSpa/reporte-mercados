const CACHE = "mercados-v2";
const BASE = ["./", "index.html", "styles.css", "app.js", "manifest.webmanifest", "icons/icon-192.png", "icons/icon-512.png"];
self.addEventListener("install", e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(BASE))); self.skipWaiting(); });
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))));
  self.clients.claim();
});
// Red primero (datos frescos); si no hay conexión, la última copia guardada.
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  const clave = new Request(e.request.url.split("?")[0]);
  e.respondWith(fetch(e.request).then(r => {
    const copia = r.clone(); caches.open(CACHE).then(c => c.put(clave, copia)); return r;
  }).catch(() => caches.match(clave)));
});
