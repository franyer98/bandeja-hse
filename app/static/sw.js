// Service worker mínimo: permite instalar la PWA y avisa si no hay señal. No guarda datos de documentos.
self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET' || e.request.mode !== 'navigate') return;
  e.respondWith(fetch(e.request).catch(() => new Response(
    '<meta charset="utf-8"><meta name="viewport" content="width=device-width"><body style="font-family:sans-serif;padding:24px">' +
    '<h2>Sin señal</h2><p>No hay conexión. Vuelve a abrir esta página cuando tengas señal para subir el documento.</p>',
    {headers: {'Content-Type': 'text/html; charset=utf-8'}})));
});
