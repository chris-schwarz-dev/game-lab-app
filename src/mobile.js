// Replaces the page's HTTP calls with messages to the worker, and adds what a phone needs.
(() => {
  const worker = new Worker('worker.js');
  const waiting = new Map();
  let next = 0, shown = Date.now();
  const banner = document.createElement('div');
  banner.id = 'loading';
  banner.textContent = 'Starting…';
  document.body.append(banner);
  worker.onmessage = ({data}) => {
    if (data.loading) banner.textContent = data.loading;
    else if (data.ready) banner.remove();
    else if (data.failed) banner.textContent = 'Could not start: ' + data.failed;
    else { waiting.get(data.id)(data); waiting.delete(data.id); }
  };
  const ask = message => new Promise(done => { waiting.set(++next, done); worker.postMessage({...message, id: next}); });

  window.appRequest = async (path, body) => {
    const hints = document.getElementById('advice').checked;
    const out = await ask({request: {path, body: body || null, hints, think_ms: Date.now() - shown}});
    shown = Date.now();
    if (out.error) return {status: 500, data: {error: out.error}};
    return JSON.parse(out.reply);
  };

  const button = document.createElement('button');
  button.textContent = 'Export data';
  button.onclick = async () => {
    const {text} = await ask({export: true});
    if (!text) return alert('Nothing recorded yet.');
    const name = `gamelab-${new Date().toISOString().slice(0, 10)}.jsonl.txt`;
    const file = new File([text], name, {type: 'text/plain'});
    if (navigator.canShare && navigator.canShare({files: [file]})) {
      try { await navigator.share({files: [file]}); } catch (e) { /* cancelled */ }
    } else {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(file);
      a.download = name;
      a.click();
    }
  };
  document.getElementById('top').append(button);

  if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js');
  if (navigator.storage && navigator.storage.persist) navigator.storage.persist();  // keep the records
})();
