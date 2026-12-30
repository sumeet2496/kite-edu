// Offline shell for the Kite PWA. API calls always go to the network.
const CACHE = "kite-v107";
const SHELL = ["/", "/quiz", "/paths", "/stories", "/plan", "/coming-soon",
  "/explore.html", "/quiz.html", "/paths.html", "/stories.html", "/plan.html", "/coming-soon.html",
  "/explore.css?v=kite-v88", "/scoring.js?v=kite-v88", "/explore.js?v=kite-v88",
  "/data/careers.json", "/data/stories.json",
  "/index.html", "/styles.css?v=kite-v66", "/app.js?v=kite-v67", "/manifest.json", "/icon.svg",
  "/phase1", "/phase1/tokens.css", "/phase1/components.css", "/phase1/icons.js",
  "/phase1/data-extra.js", "/phase1/quiz-engine.js", "/phase1/cloud.js",
  "/phase1/public.js", "/phase1/app.js"];
self.addEventListener("install", (e) => e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener("activate", (e) => e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.pathname.startsWith("/api/") || url.pathname.startsWith("/consent/")) return;
  e.respondWith(fetch(e.request).then((r) => { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); return r; }).catch(() => caches.match(e.request)));
});
