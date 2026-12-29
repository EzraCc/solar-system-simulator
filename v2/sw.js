// v2 service worker (P2.5): offline revisits and fewer downloads.
//
// Strategy per request (same-origin GETs only; everything else passes through):
//   - Content-hashed data files (v2/data/**/<name>.<10 hex>.json): cache-first.
//     A hash names exactly one content, so a cached copy is never stale.
//   - Everything else of ours (HTML, JS, CSS, manifest.json, engine/, the v1
//     texture manifest and maps): network-first, falling back to the cache when
//     offline. The browser's own cache is made to check with the server
//     (no-cache): without that a page could get old copies of some files
//     beside new ones. The published code and styles carry ?v=<hash>; only
//     the last version of each is kept, and it still works offline.
// The SW is registered from /v2/, but a controlled page's requests for
// /engine/ and /data/ go through it too (scope limits which pages are
// controlled, not which URLs are fetched).
const CACHE = 'v2-cache-2';             // bump to drop every old entry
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
    const res = await fetch(req, { cache: 'no-cache' });
    if (res.ok) keep(cache, req, res.clone()).catch(() => {});
    return res;
  } catch (err) {
    const hit = await cache.match(req, { ignoreSearch: req.mode === 'navigate' });
    if (hit) return hit;
    throw err;
  }
}

// Stores a copy, and drops earlier versions (?v=) of the same file.
async function keep(cache, req, res) {
  await cache.put(req, res);
  const url = new URL(req.url);
  if (!url.searchParams.has('v')) return;
  for (const k of await cache.keys(req, { ignoreSearch: true })) if (k.url !== req.url) await cache.delete(k);
}
