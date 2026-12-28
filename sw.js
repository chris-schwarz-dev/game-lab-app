// Everything is cached on the first visit; afterwards the app works without a network. A new build
// has a new VERSION: it is fetched in the background and used from the next start on.
const VERSION = '05c375daecfe';
const FILES = ["./", "app.zip", "gamelab-1.0-cp313-cp313-pyemscripten_2025_0_wasm32.whl", "icon-192.png", "icon-512.png", "index.html", "manifest.webmanifest", "mobile.css", "mobile.js", "pyodide/numpy-2.2.5-cp313-cp313-pyemscripten_2025_0_wasm32.whl", "pyodide/pyodide-lock.json", "pyodide/pyodide.asm.js", "pyodide/pyodide.asm.wasm", "pyodide/pyodide.js", "pyodide/python_stdlib.zip", "version.json", "worker.js"];

self.addEventListener('install', e => e.waitUntil(
  caches.open(VERSION).then(c => c.addAll(FILES.map(f => new Request(f, {cache: 'reload'}))))));
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(keys => Promise.all(keys.filter(k => k !== VERSION).map(k => caches.delete(k))))));
self.addEventListener('fetch', e => e.respondWith(
  caches.match(e.request, {ignoreSearch: true}).then(hit => hit || fetch(e.request))));
