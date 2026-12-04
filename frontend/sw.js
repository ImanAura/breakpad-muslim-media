// Breakpad service worker: app shell cache, network-first API with offline fallback. No push notifications.
const VERSION = "bp-v11";
const SHELL = ["/", "/styles.css", "/app.js", "/manifest.webmanifest", "/icons/icon-192.png?v=2", "/icons/icon-512.png?v=2"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== VERSION && k !== "bp-api" && k !== "bp-pages").map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

const CACHEABLE_API = /^\/api\/(feed|catchup|trends|spiritual|story\/\d+|config|markets|cards)/;

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (url.pathname.startsWith("/api/")) {
    if (!CACHEABLE_API.test(url.pathname)) return;
    // Network first: always fresh when online; last good copy when offline.
    e.respondWith(fetch(e.request).then((res) => {
      if (res.ok) { const copy = res.clone(); caches.open("bp-api").then((c) => c.put(e.request, copy)); }
      return res;
    }).catch(() => caches.match(e.request).then((r) => r || new Response(JSON.stringify({ detail: "offline" }), { status: 503, headers: { "Content-Type": "application/json" } }))));
    return;
  }
  if (e.request.mode === "navigate") {
    // Pages: network first; when offline, the last copy of this page, else the home page.
    e.respondWith(fetch(e.request).then((res) => {
      if (res.ok) { const copy = res.clone(); caches.open("bp-pages").then((c) => c.put(e.request, copy)); }
      return res;
    }).catch(() => caches.match(e.request).then((r) => r || caches.match("/"))));
    return;
  }
  // App files: network first so updates show at once; the cached copy is the offline fallback.
  if (SHELL.includes(url.pathname)) {
    e.respondWith(fetch(e.request).then((res) => {
      if (res.ok) { const copy = res.clone(); caches.open(VERSION).then((c) => c.put(e.request, copy)); }
      return res;
    }).catch(() => caches.match(e.request)));
  }
});

