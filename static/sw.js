const CACHE_NAME = "gcc-find-goods-v2";
const SHELL_ASSETS = ["/", "/static/css/app.css", "/static/js/i18n.js", "/static/js/api.js", "/static/js/components.js", "/static/js/app.js", "/static/logo.png", "/static/favicon/favicon-32x32.png", "/static/favicon/favicon-16x16.png", "/static/favicon/favicon.ico", "/static/favicon/apple-touch-icon.png", "/static/favicon/android-chrome-192x192.png", "/static/favicon/android-chrome-512x512.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE_NAME).then((c) => c.addAll(SHELL_ASSETS)));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(Promise.all(["bahrain-deals-v1", "gcc-find-goods-v1"].map((name) => caches.delete(name))));
});

self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET" || e.request.url.includes("/api/")) return;
  e.respondWith(
    fetch(e.request).catch(() => caches.match(e.request))
  );
});
