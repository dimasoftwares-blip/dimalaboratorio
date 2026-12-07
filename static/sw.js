/* Service Worker - DimaLaboratorio PWA
   Estrategia: solo cachea assets estáticos; las páginas siempre van a red
   para no mostrar datos de pacientes desactualizados. */
const CACHE_NAME = 'dimalaboratorio-v1';
const STATIC_PREFIX = '/static/';

self.addEventListener('install', (event) => {
    self.skipWaiting();
});

self.addEventListener('activate', (event) => {
    event.waitUntil(
        caches.keys()
            .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
            .then(() => self.clients.claim())
    );
});

self.addEventListener('fetch', (event) => {
    const url = new URL(event.request.url);

    // Solo interceptar GET de archivos estáticos; el resto va directo a red
    if (event.request.method !== 'GET' || !url.pathname.startsWith(STATIC_PREFIX)) {
        return;
    }

    event.respondWith(
        caches.match(event.request).then((cached) => {
            const fetched = fetch(event.request).then((response) => {
                if (response && response.ok && url.origin === location.origin) {
                    const clone = response.clone();
                    caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
                }
                return response;
            }).catch(() => cached);
            return cached || fetched;
        })
    );
});
