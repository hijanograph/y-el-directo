const CACHE = "bus-v2";
const ARCHIVOS = ["./", "estilos.css", "horarios.json", "icon.svg", "icon-192.png", "manifest.webmanifest"];
const ESPERA_RED = 4000; // ms antes de servir la copia guardada si la red va lenta

/* Sin query string: cada enlace compartido (?fecha=…&sentido=…) no crea una entrada nueva */
const clave = req => { const u = new URL(req.url); return u.origin + u.pathname; };

self.addEventListener("install", e => {
  e.waitUntil(
    caches.open(CACHE)
      .then(c => Promise.allSettled(ARCHIVOS.map(a => c.add(a)))) // un archivo ausente no aborta la instalación
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", e => {
  e.waitUntil(
    caches.keys()
      .then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin) return;
  e.respondWith((async () => {
    const cache = await caches.open(CACHE), key = clave(req);
    const red = fetch(req, {cache: "no-cache"}).then(r => {
      if (r.ok) e.waitUntil(cache.put(key, r.clone()));
      return r;
    });
    red.catch(() => {}); // evita "unhandled rejection" si pierde la carrera
    try {
      // Red primero (datos frescos), pero sin esperar eternamente con mala cobertura
      return await Promise.race([red, new Promise((_, no) => setTimeout(no, ESPERA_RED))]);
    } catch {
      return (await cache.match(key)) || red.catch(() => Response.error());
    }
  })());
});
