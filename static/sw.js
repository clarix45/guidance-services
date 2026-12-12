/* Guidance shell service worker.
 *
 * Only public pages and static assets are cached. The signed-in console,
 * guardian portal, and quick-reference page are network-only, so a shared
 * device never serves a previous user's cached HTML after sign-out. API and
 * auth responses are never cached either.
 */
const CACHE_NAME = 'guidance-shell-v2';
const PUBLIC_NAV = [
  '/login', '/signup', '/forgot', '/reset', '/verify-email',
  '/monitor', '/verify', '/kiosk', '/privacy', '/status'
];
const SHELL = [
  '/login',
  '/static/style.css',
  '/static/boot.js',
  '/static/app.js',
  '/static/pwa.js',
  '/static/logo.svg',
  '/static/manifest.webmanifest'
];

function offlinePage() {
  return new Response(
    '<!doctype html><meta charset="utf-8"><title>Offline</title>' +
    '<body style="font-family:system-ui;padding:2rem"><h1>You are offline</h1>' +
    '<p>This page is not available offline. Reconnect and reload.</p></body>',
    { headers: { 'Content-Type': 'text/html; charset=utf-8' } }
  );
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) =>
      Promise.all(SHELL.map((url) => cache.add(url).catch(() => null)))
    ).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET') return;
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/auth/')) return;

  if (event.request.mode === 'navigate') {
    const cacheable = PUBLIC_NAV.includes(url.pathname);
    event.respondWith(
      fetch(event.request).then((response) => {
        if (cacheable) {
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy)).catch(() => {});
        }
        return response;
      }).catch(() =>
        (cacheable ? caches.match(event.request) : Promise.resolve(null)).then((hit) => hit || offlinePage())
      )
    );
    return;
  }

  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      caches.match(event.request).then((hit) => {
        if (hit) return hit;
        return fetch(event.request).then((response) => {
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy)).catch(() => {});
          return response;
        });
      })
    );
  }
});
