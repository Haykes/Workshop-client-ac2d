// Les sessions et les bulletins restent hors du cache du service worker.
const cacheName = 'ac2d-assets-v2';
const assets = ['/favicon.ico'];
self.addEventListener('activate', event => {
    event.waitUntil(caches.delete('ac2d-cache-v1'));
});

self.addEventListener('fetch', event => {
    const req = event.request;
    const url = new URL(req.url);
    if (req.method !== 'GET' || url.origin !== self.location.origin ||
        url.search || !assets.includes(url.pathname)) return;
    event.respondWith((async () => {
        const cache = await caches.open(cacheName);
        const cached = await cache.match(req);
        if (cached) return cached;
        const response = await fetch(req);
        if (response.ok && response.type === 'basic') await cache.put(req, response.clone());
        return response;
    })());
});
