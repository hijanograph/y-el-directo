const CACHE = "bus-v1";
const ARCHIVOS = ["./", "estilos.css", "horarios.json"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(ARCHIVOS)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  e.respondWith(
    fetch(e.request, {cache: "no-cache"})
      .then(r => {
        if (r.ok) {
          const copia = r.clone();
          e.waitUntil(caches.open(CACHE).then(c => c.put(e.request, copia)));
        }
        return r;
      })
      .catch(async () => (await caches.match(e.request, {ignoreSearch: true})) || Response.error())
  );
});
