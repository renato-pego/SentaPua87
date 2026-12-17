const CACHE_NAME = "bq87-pwa-v4";
const SHELL_ASSETS = [
  "/",
  "/styles.css?v=4",
  "/app.js?v=4",
  "/manifest.json",
  "/assets/icons/bolacha.jpg",
  "/assets/icons/icon-192.png",
  "/assets/icons/icon-512.png",
  "/assets/icons/favicon.png",
  "/assets/media/bolacha_pegasus_90.png",
  "/assets/media/frame_20m57s.jpg",
  "/assets/media/frame_06m19s.jpg",
  "/assets/media/frame_26m36s.jpg",
  "/assets/media/20171118_121306.jpg"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") {
    return;
  }

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) {
    return;
  }

  // Rotas de API nunca vão para cache HTTP do SW (a camada offline usa localStorage)
  if (url.pathname.startsWith("/api/")) {
    event.respondWith(fetch(req));
    return;
  }

  // Retratos autenticados (Atuais e 1989): rede primeiro, guarda no cache somente se 200 OK
  if (
    url.pathname.startsWith("/assets/portraits/") ||
    url.pathname.startsWith("/assets/portraits_1989/")
  ) {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok && res.status === 200) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
          }
          return res;
        })
        .catch(() => caches.match(req))
    );
    return;
  }

  // Shell da aplicação: sempre network-first com fallback offline no cache
  if (
    url.pathname === "/" ||
    url.pathname === "/index.html" ||
    url.pathname === "/styles.css" ||
    url.pathname === "/app.js" ||
    url.pathname === "/manifest.json"
  ) {
    event.respondWith(
      fetch(url.href, { cache: "no-cache", credentials: "same-origin" })
        .then((res) => {
          if (res.ok && res.status === 200) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
          }
          return res;
        })
        .catch(() => caches.match(req))
    );
    return;
  }

  // Demais assets públicos (imagens/ícones): cache-first com atualização em segundo plano
  event.respondWith(
    caches.match(req).then((cached) => {
      const networkFetch = fetch(req)
        .then((res) => {
          if (res.ok && res.status === 200) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
          }
          return res;
        })
        .catch(() => cached);
      return cached || networkFetch;
    })
  );
});
