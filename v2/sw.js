// v2 service worker (P2.5): offline revisits and fewer downloads.
//
// Strategy per request (same-origin GETs only; everything else passes through):
//   - Content-hashed data files (v2/data/**/<name>.<10 hex>.json): cache-first.
//     A hash names exactly one content, so a cached copy is never stale.
//   - Everything else of ours (HTML, JS, CSS, manifest.json, engine/, the v1
//     texture manifest and maps): network-first, falling back to the cache when
//     offline. Code is always current when online (there's no build step to
//     version it), and the last good copy still works offline.
// The SW is registered from /v2/, but a controlled page's requests for
// /engine/ and /data/ go through it too (scope limits which pages are
// controlled, not which URLs are fetched).
const CACHE = 'v2-cache-1';             // bump to drop every old entry
const HASHED = /\.[0-9a-f]{10}\.json$/;

self.addEventListener('install', () => self.skipWaiting());

self.addEventListener('activate', (e) => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k !== CACHE) await caches.delete(k);
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return;
  e.respondWith(HASHED.test(new URL(req.url).pathname) ? cacheFirst(req) : networkFirst(req));
});

async function cacheFirst(req) {
  const cache = await caches.open(CACHE);
  const hit = await cache.match(req);
  if (hit) return hit;
  const res = await fetch(req);
  if (res.ok) cache.put(req, res.clone());
  return res;
}

async function networkFirst(req) {
  const cache = await caches.open(CACHE);
  try {
    const res = await fetch(req);
    if (res.ok) cache.put(req, res.clone());
    return res;
  } catch (err) {
    const hit = await cache.match(req, { ignoreSearch: req.mode === 'navigate' });
    if (hit) return hit;
    throw err;
  }
}
