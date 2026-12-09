/* Acompaña · service worker for the local kiosk shell.
   The assistant itself always runs on the local server; this only keeps the
   interface available if the browser is opened before the server finishes
   booting. API and WebSocket traffic is never cached. */
const CACHE = "acompania-shell-v4";
const SHELL = [
  "/",
  "/static/styles.css?v=20261209-24",
  "/static/app.js?v=20261209-24",
  "/static/audio-worklet.js",
  "/static/favicon.svg",
  "/manifest.webmanifest",
  "/static/fonts/plex-sans-400.woff2",
  "/static/fonts/plex-sans-500.woff2",
  "/static/fonts/plex-sans-600.woff2",
  "/static/fonts/plex-mono-400.woff2",
  "/static/fonts/plex-mono-600.woff2"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then(async (cache) => {
      await Promise.all(
        SHELL.map((url) =>
          cache.add(url).catch(() => {
            /* a missing optional asset must not block the install */
          })
        )
      );
      await self.skipWaiting();
    })
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key)))
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/ws/")) return;
  if (url.pathname === "/service-worker.js") return;

  const networkFirst =
    url.pathname === "/" ||
    url.pathname.endsWith(".html") ||
    url.pathname.endsWith(".js") ||
    url.pathname.endsWith(".css");

  if (networkFirst) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response && response.ok && response.type === "basic") {
            const copy = response.clone();
            caches.open(CACHE).then((cache) => cache.put(request, copy));
          }
          return response;
        })
        .catch(() => caches.match(request))
    );
    return;
  }

  event.respondWith(
    caches.match(request).then((cached) => {
      const network = fetch(request)
        .then((response) => {
          if (response && response.ok && response.type === "basic") {
            const copy = response.clone();
            caches.open(CACHE).then((cache) => cache.put(request, copy));
          }
          return response;
        })
        .catch(() => cached);
      return cached || network;
    })
  );
});
