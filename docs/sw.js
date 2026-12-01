const CACHE = 'briefing-v1';
const SHELL = ['./', 'index.html', 'manifest.webmanifest', 'icon-180.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys =>
    Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))));
  self.clients.claim();
});

// Erst Netz, bei fehlender Verbindung der zuletzt gespeicherte Stand
self.addEventListener('fetch', e => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== location.origin) return;
  const key = url.pathname.endsWith('news.json') ? new Request(url.origin + url.pathname) : req;
  e.respondWith(
    fetch(req).then(res => {
      const copy = res.clone();
      caches.open(CACHE).then(c => c.put(key, copy));
      return res;
    }).catch(() => caches.match(key))
  );
});
