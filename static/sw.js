const CACHE_NAME = "bahrain-deals-v1";
const SHELL_ASSETS = ["/", "/static/css/app.css", "/static/js/i18n.js", "/static/js/api.js", "/static/js/components.js", "/static/js/app.js", "/static/favicon.svg"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE_NAME).then((c) => c.addAll(SHELL_ASSETS)));
});

self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET" || e.request.url.includes("/api/")) return;
  e.respondWith(
    fetch(e.request).catch(() => caches.match(e.request))
  );
});
