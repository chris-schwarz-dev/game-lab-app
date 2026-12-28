// Python (Pyodide) with the engines and the game server, off the page's thread.
importScripts('pyodide/pyodide.js');

let bridge, py;
const sync = populate => new Promise((ok, fail) => py.FS.syncfs(populate, e => e ? fail(e) : ok()));
const note = text => postMessage({loading: text});

const ready = (async () => {
  note('Loading Python…');
  py = await loadPyodide({indexURL: 'pyodide/'});
  note('Loading the games…');
  const {wheel} = await (await fetch('version.json')).json();
  await py.loadPackage(['numpy', new URL(wheel, location.href).href]);
  const zip = await (await fetch('app.zip')).arrayBuffer();
  py.unpackArchive(zip, 'zip', {extractDir: '/app'});
  py.FS.mkdirTree('/data');
  py.FS.mount(py.FS.filesystems.IDBFS, {}, '/data');
  await sync(true);
  py.runPython("import sys; sys.path.insert(0, '/app')");
  bridge = py.pyimport('bridge');
})();

let chain = ready;
onmessage = ({data}) => {
  chain = chain.then(async () => {
    try {
      if (data.export) return postMessage({id: data.id, text: bridge.export()});
      const reply = bridge.handle(JSON.stringify(data.request));
      await sync(false);
      postMessage({id: data.id, reply});
    } catch (e) {
      postMessage({id: data.id, error: String(e)});
    }
  });
};
ready.then(() => postMessage({ready: true}), e => postMessage({failed: String(e)}));
