// The page's side of the search pack (DESIGN §7): what is available and saved, and a worker (pack-worker.js) that
// downloads, checks and runs the models. pack.json (written by pages/build.py from pages/search_pack.json) lists
// every file with its size and SHA-256, and where the files are downloaded from.
const CACHE_NAME = 'ariadne-search-pack'; // as in pack-worker.js
const KEY_BASE = new URL('./', location.href).href; // the page's folder; sent to the worker for the same keys
const cacheKey = (f) => new URL(`ariadne-pack/${f.sha256}/${f.path}`, KEY_BASE).href;

export function createPack(manifestUrl = 'pack.json') {
  let manifest;
  let worker = null;
  let ready = null; // Promise while loading or loaded
  let nextId = 0;
  const pending = new Map();

  async function getManifest() {
    if (manifest === undefined) {
      try {
        const r = await fetch(manifestUrl, { cache: 'no-cache' });
        manifest = r.ok ? await r.json() : null;
      } catch { manifest = null; }
    }
    return manifest;
  }

  // Whether every file of this pack version is in Cache Storage. Never creates the cache.
  async function saved() {
    const m = await getManifest();
    if (!m || typeof caches === 'undefined') return false;
    try {
      if (!(await caches.has(CACHE_NAME))) return false;
      const cache = await caches.open(CACHE_NAME);
      for (const f of m.files) if (!(await cache.match(cacheKey(f)))) return false;
      return true;
    } catch { return false; }
  }

  function call(type, payload) {
    return ready.then(() => new Promise((resolve, reject) => {
      const id = ++nextId;
      pending.set(id, { resolve, reject });
      worker.postMessage({ type, id, ...payload });
    }));
  }

  function stop() {
    worker?.terminate();
    worker = null;
    ready = null;
    for (const p of pending.values()) p.reject(new Error('search pack unloaded'));
    pending.clear();
  }

  return {
    manifest: getManifest,
    saved,
    get loaded() { return ready !== null; },

    // mode: 'session' (memory only), 'save' (download into Cache Storage), 'saved' (read from Cache Storage).
    // Resolves when both models are ready; rejects with an Error whose `code` says why (see pack-worker.js).
    load(mode, onProgress = () => {}) {
      if (ready) return ready;
      ready = (async () => {
        const m = await getManifest();
        if (!m) throw Object.assign(new Error('no search pack on this site'), { code: 'missing' });
        if (mode === 'save') await navigator.storage?.persist?.().catch(() => false); // ask the browser to keep it
        worker = new Worker(new URL('./pack-worker.js', import.meta.url), { type: 'module' });
        await new Promise((resolve, reject) => {
          worker.onmessage = ({ data }) => {
            if (data.type === 'progress') onProgress(data);
            else if (data.type === 'ready') resolve();
            else if (data.type === 'error') reject(Object.assign(new Error(data.detail), { code: data.code }));
            else if (data.type === 'result' || data.type === 'failed') {
              const p = pending.get(data.id);
              pending.delete(data.id);
              if (data.type === 'result') p?.resolve(data.value); else p?.reject(new Error(data.detail));
            }
          };
          worker.onerror = (e) => reject(Object.assign(new Error(e.message || 'worker failed'), { code: 'load' }));
          worker.postMessage({ type: 'load', manifest: m, base: new URL(m.base_url, location.href).href, keys: KEY_BASE, mode });
        });
      })();
      ready.catch(() => stop());
      return ready;
    },

    cancel() { worker?.postMessage({ type: 'cancel' }); },
    unload: stop,

    // Removes the saved files (and unloads the models).
    async remove() {
      stop();
      if (typeof caches !== 'undefined') await caches.delete(CACHE_NAME);
    },

    translate: (sentences) => call('translate', { sentences }),
    encode: (queries) => call('encode', { queries }),
    tokenize: (sentences) => call('tokenize', { sentences }), // for tests
  };
}
