// Everything is cached on the first visit; afterwards the app works without a network. A new build
// has a new VERSION: it is fetched in the background and used from the next start on.
const VERSION = '__VERSION__';
const FILES = __FILES__;

self.addEventListener('install', e => e.waitUntil(
  caches.open(VERSION).then(c => c.addAll(FILES.map(f => new Request(f, {cache: 'reload'}))))));
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(keys => Promise.all(keys.filter(k => k !== VERSION).map(k => caches.delete(k))))));
self.addEventListener('fetch', e => e.respondWith(
  caches.match(e.request, {ignoreSearch: true}).then(hit => hit || fetch(e.request))));
