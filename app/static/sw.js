/* Service worker mínimo (Fase 4).
   NO guarda datos en caché: toda pantalla operativa pide siempre datos frescos.
   Solo existe para que el navegador permita instalar la web como app. */
self.addEventListener('install', (event) => {
    self.skipWaiting();
});

self.addEventListener('activate', (event) => {
    event.waitUntil(self.clients.claim());
});

self.addEventListener('fetch', (event) => {
    // Sin caché: se deja pasar la petición tal cual al servidor.
});
