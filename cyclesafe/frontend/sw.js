/**
 * Service worker: makes CycleSafe work offline and load instantly.
 *
 * It sits between the page and the network and applies a different caching
 * strategy to each kind of request:
 *
 *   App shell (HTML/CSS/JS/CDN libs) -> stale-while-revalidate: instant from
 *                                       cache, quietly updated in background
 *   Map tiles                        -> cache-first, capped at MAX_TILES
 *   API GET requests                 -> network-first, cached copy if offline
 *   API POST requests / admin        -> never cached (straight to network)
 *
 * Bump VERSION whenever you change the shell files so phones get the update.
 */
const VERSION = 'v1';
const SHELL_CACHE = `cyclesafe-shell-${VERSION}`;
const TILE_CACHE = 'cyclesafe-tiles';
const API_CACHE = 'cyclesafe-api';
const MAX_TILES = 500;

const SHELL_FILES = [
  './',
  'index.html',
  'manifest.webmanifest',
  'css/app.css',
  'icons/icon-192.png',
  'icons/icon-512.png',
  'js/app.js', 'js/api.js', 'js/config.js', 'js/map.js', 'js/theme.js', 'js/ui.js',
  'js/layers/lanes.js', 'js/layers/hazards.js', 'js/layers/amenities.js',
  'js/features/report.js', 'js/features/offline-queue.js', 'js/features/nearby.js',
  'js/features/route.js', 'js/features/ride.js',
];
const CDN_FILES = [
  'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css',
  'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js',
  'https://unpkg.com/leaflet.markercluster@1.5.3/dist/MarkerCluster.css',
  'https://unpkg.com/leaflet.markercluster@1.5.3/dist/MarkerCluster.Default.css',
  'https://unpkg.com/leaflet.markercluster@1.5.3/dist/leaflet.markercluster.js',
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css',
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js',
  'https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css',
];

// ---- Install: pre-cache the app shell -------------------------------------
self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(SHELL_CACHE);
    await cache.addAll(SHELL_FILES);
    // CDN files are cached individually so one slow CDN can't break install.
    await Promise.allSettled(CDN_FILES.map((url) => cache.add(new Request(url, { mode: 'cors' }))));
    await self.skipWaiting();
  })());
});

// ---- Activate: delete caches from old versions ----------------------------
self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keep = [SHELL_CACHE, TILE_CACHE, API_CACHE];
    const names = await caches.keys();
    await Promise.all(names.filter((name) => !keep.includes(name)).map((name) => caches.delete(name)));
    await self.clients.claim();
  })());
});

// ---- Fetch: route each request to a strategy ------------------------------
self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return; // POSTs always go to the network

  const url = new URL(request.url);
  if (url.hostname === 'tile.openstreetmap.org') {
    event.respondWith(cacheFirst(request, TILE_CACHE, MAX_TILES));
  } else if (url.origin === self.location.origin && url.pathname.startsWith('/api/')) {
    event.respondWith(networkFirst(request, API_CACHE));
  } else if (url.origin === self.location.origin && url.pathname.startsWith('/admin')) {
    // Let the admin site behave normally.
  } else {
    event.respondWith(staleWhileRevalidate(request, SHELL_CACHE));
  }
});

async function cacheFirst(request, cacheName, maxEntries) {
  const cache = await caches.open(cacheName);
  const cached = await cache.match(request);
  if (cached) return cached;
  const response = await fetch(request);
  if (response.ok) {
    await cache.put(request, response.clone());
    trimCache(cache, maxEntries);
  }
  return response;
}

async function networkFirst(request, cacheName) {
  const cache = await caches.open(cacheName);
  try {
    const response = await fetch(request);
    if (response.ok) cache.put(request, response.clone());
    return response;
  } catch (err) {
    const cached = await cache.match(request);
    if (cached) return cached;
    throw err;
  }
}

async function staleWhileRevalidate(request, cacheName) {
  const cache = await caches.open(cacheName);
  const cached = await cache.match(request);
  const network = fetch(request)
    .then((response) => {
      if (response.ok) cache.put(request, response.clone());
      return response;
    })
    .catch(() => cached);
  return cached ?? network;
}

/** Delete the oldest entries so the tile cache can't grow forever. */
async function trimCache(cache, maxEntries) {
  const keys = await cache.keys();
  await Promise.all(keys.slice(0, Math.max(0, keys.length - maxEntries)).map((key) => cache.delete(key)));
}
