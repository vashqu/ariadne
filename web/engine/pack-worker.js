// The optional search pack (DESIGN §7, §10 step 6c), in a worker so the page stays responsive. It downloads the
// files listed in pack.json, checks every file's SHA-256 before use, keeps them in memory (this visit) or in the
// browser's Cache Storage (saved), and runs the two models with Transformers.js on WebAssembly:
//   Opus-MT tc-big-el-en 8-bit  Greek sentences → English (greedy decoding, as measured in evals/run_browser.py)
//   MedCPT query encoder 8-bit  search queries → vectors (CLS of the last hidden state, as core/embed.py)
// Nothing typed is sent anywhere: the only requests are for the files in pack.json.
//
// Memory (iOS reloads a tab that uses too much, measured in tests/test_pack_e2e.py): the models' weights are in
// separate files (<model>.onnx_data), which onnxruntime copies once into WebAssembly memory instead of three times
// (that memory never shrinks); the translator is created before MedCPT is downloaded; each model file is let go
// as soon as Transformers.js has read it; MedCPT encodes a few queries at a time.
//
// Messages in:  {type: 'load', manifest, base, keys, mode: 'session' | 'save' | 'saved'}, {type: 'cancel'},
//               {type: 'translate', id, sentences}, {type: 'encode', id, queries},
//               {type: 'tokenize', id, sentences} (the translator's input ids; for tests/test_pack_e2e.py)
// Messages out: {type: 'progress', phase: 'download' | 'load', loaded, total}, {type: 'ready'},
//               {type: 'error', code: 'cancelled' | 'hash' | 'network' | 'space' | 'storage' | 'missing' | 'load', detail},
//               {type: 'result', id, value}, {type: 'failed', id, detail}
import { AutoModel, AutoModelForSeq2SeqLM, AutoTokenizer, PreTrainedTokenizer, Tensor, env }
  from '../vendor/transformers/transformers.min.js';

const CACHE_NAME = 'ariadne-search-pack'; // as in pack.js
const MAX_QUERY_TOKENS = 512; // core/embed.py QUERY_MAX_TOKENS
const QUERY_BATCH = 8; // activations grow with batch × longest query: small batches keep the peak low
const MODEL_FILE = /\.onnx(_data)?$/; // read once by Transformers.js, then let go
const FILES_PATH = '/ariadne-pack/'; // where Transformers.js thinks the files are; it only ever reads them from `files`

let manifest = null;
let keyBase = null; // the page's folder: the Cache Storage keys are the same on both sides (pack.js)
let files = new Map(); // pack path → bytes, while the models are being created
let abort = null;
let translator = null;
let encoder = null;

env.allowRemoteModels = false; // never fetch anything itself
env.allowLocalModels = true;
env.localModelPath = FILES_PATH;
env.useBrowserCache = false;
env.useCustomCache = true;
env.customCache = {
  async match(key) {
    const path = [...files.keys()].find((p) => String(key).endsWith(`/${p}`));
    if (!path) return undefined;
    const buf = files.get(path);
    if (MODEL_FILE.test(path)) files.delete(path); // the only other copy is the one Transformers.js reads now
    return new Response(buf);
  },
  async put() { /* the files are stored by this worker, already checked */ },
};
env.backends.onnx.wasm.wasmPaths = new URL('../vendor/transformers/', import.meta.url).href;
env.backends.onnx.wasm.numThreads = 1; // GitHub Pages can't send the headers multi-threaded WebAssembly needs
env.backends.onnx.wasm.proxy = false;

const cacheKey = (f) => new URL(`ariadne-pack/${f.sha256}/${f.path}`, keyBase).href;
const hex = (buf) => Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, '0')).join('');
const fail = (code, detail = '') => Object.assign(new Error(detail || code), { code });

let lastPost = 0;
function progress(phase, loaded, total, force = false) {
  const now = Date.now();
  if (force || now - lastPost > 200) { lastPost = now; postMessage({ type: 'progress', phase, loaded, total }); }
}

async function download(f, base, signal, done, total) {
  let r;
  try {
    // no-store: "for this visit" must not leave a copy in the HTTP cache either
    r = await fetch(new URL(f.path, base), { signal, cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer' });
  } catch (e) {
    throw signal.aborted ? fail('cancelled') : fail('network', String(e));
  }
  if (!r.ok) throw fail('network', `${f.path}: HTTP ${r.status}`);
  const buf = new Uint8Array(f.bytes);
  const reader = r.body.getReader();
  let n = 0;
  for (;;) {
    let chunk;
    try { chunk = await reader.read(); } catch (e) { throw signal.aborted ? fail('cancelled') : fail('network', String(e)); }
    if (chunk.done) break;
    if (n + chunk.value.length > buf.length) throw fail('hash', `${f.path}: larger than expected`);
    buf.set(chunk.value, n);
    n += chunk.value.length;
    progress('download', done + n, total);
  }
  if (n !== f.bytes) throw fail('hash', `${f.path}: ${n} bytes, expected ${f.bytes}`);
  if (hex(await crypto.subtle.digest('SHA-256', buf)) !== f.sha256) throw fail('hash', `${f.path}: SHA-256 differs`);
  return buf.buffer;
}

async function openCache(mode) {
  if (mode === 'session') return null;
  let cache;
  try { cache = await caches.open(CACHE_NAME); } catch (e) { throw fail('storage', String(e)); }
  if (mode === 'save') {
    const total = manifest.bytes;
    const est = await navigator.storage?.estimate?.().catch(() => null);
    if (est && est.quota - est.usage < total * 1.05) throw fail('space', `${Math.round((est.quota - est.usage) / 1e6)} MB free`);
  }
  return cache;
}

// Downloads (or reads from Cache Storage) one model's files into `files`; returns the bytes done so far.
async function fetchFiles(list, base, mode, cache, signal, done) {
  const total = manifest.bytes;
  for (const f of list) {
    if (signal.aborted) throw fail('cancelled');
    let buf;
    if (mode === 'saved') {
      const r = await cache.match(cacheKey(f));
      if (!r) throw fail('missing', f.path);
      buf = await r.arrayBuffer();
      progress('load', done + f.bytes, total);
    } else {
      buf = await download(f, base, signal, done, total);
      if (cache) {
        try {
          await cache.put(cacheKey(f), new Response(buf, { headers: { 'Content-Type': 'application/octet-stream' } }));
        } catch (e) { throw fail(e?.name === 'QuotaExceededError' ? 'space' : 'storage', String(e)); }
      }
    }
    files.set(f.path, buf);
    done += f.bytes;
  }
  return done;
}

const text = (path) => new TextDecoder().decode(files.get(path));

const OPTIONS = { dtype: 'q8', device: 'wasm', use_external_data_format: true };

async function createTranslator() {
  const tr = manifest.models.translator;
  const marian = JSON.parse(text(`${tr.id}/marian.json`));
  const source = new PreTrainedTokenizer(JSON.parse(text(`${tr.id}/source_tokenizer.json`)), {});
  const ids = new Map(marian.pieces.map((p, i) => [p, i]));
  const special = new Set([marian.eos_id, marian.unk_id, marian.pad_id]);
  const mt = await AutoModelForSeq2SeqLM.from_pretrained(tr.id, OPTIONS);
  translator = {
    // Python's MarianTokenizer: source.spm pieces, each looked up by its text in the model's vocabulary
    encode(sentence) {
      const pieces = source.tokenize(sentence);
      return [...pieces.map((p) => ids.get(p) ?? marian.unk_id).slice(0, marian.max_length - 1), marian.eos_id];
    },
    decode: (out) => out.filter((i) => !special.has(i)).map((i) => marian.pieces[i]).join('').replaceAll('▁', ' ').trim(),
    async translate(sentence) {
      const input = translator.encode(sentence);
      const inputIds = new Tensor('int64', BigInt64Array.from(input, BigInt), [1, input.length]);
      const mask = new Tensor('int64', new BigInt64Array(input.length).fill(1n), [1, input.length]);
      const out = await mt.generate({ input_ids: inputIds, attention_mask: mask, max_new_tokens: 512, num_beams: 1, do_sample: false });
      return translator.decode(Array.from(out.data, Number));
    },
  };
}

async function createEncoder() {
  const en = manifest.models.encoder;
  const tok = await AutoTokenizer.from_pretrained(en.id);
  const model = await AutoModel.from_pretrained(en.id, OPTIONS);
  encoder = {
    async encode(queries) {
      const vectors = [];
      for (let i = 0; i < queries.length; i += QUERY_BATCH) {
        const batch = queries.slice(i, i + QUERY_BATCH);
        const inputs = tok(batch, { padding: true, truncation: true, max_length: MAX_QUERY_TOKENS });
        const { last_hidden_state: h } = await model(inputs);
        const [n, len, dim] = h.dims;
        for (let b = 0; b < n; b++) vectors.push(h.data.slice(b * len * dim, b * len * dim + dim)); // CLS
      }
      return vectors;
    },
  };
}

async function load({ manifest: m, base, keys, mode }) {
  manifest = m;
  keyBase = keys;
  abort = new AbortController();
  try {
    const cache = await openCache(mode);
    let done = 0;
    // one model at a time: its files are in memory only while it is being created
    for (const [key, create] of [['translator', createTranslator], ['encoder', createEncoder]]) {
      const list = manifest.files.filter((f) => f.path.startsWith(`${manifest.models[key].id}/`));
      done = await fetchFiles(list, base, mode, cache, abort.signal, done);
      try { await create(); } catch (e) { throw fail('load', String(e)); }
      files = new Map();
    }
    progress('load', manifest.bytes, manifest.bytes, true);
    if (cache) { // files of an older pack version
      const keep = new Set(manifest.files.map(cacheKey));
      for (const req of await cache.keys()) if (!keep.has(req.url)) await cache.delete(req);
    }
    postMessage({ type: 'ready' });
  } catch (e) {
    translator = encoder = null;
    if (mode === 'save') await caches.delete(CACHE_NAME).catch(() => {}); // don't leave half a pack behind
    postMessage({ type: 'error', code: e.code || 'load', detail: String(e.message || e) });
  } finally {
    files = new Map(); // the models hold their own copy now
    abort = null;
  }
}

self.onmessage = async ({ data }) => {
  if (data.type === 'load') return load(data);
  if (data.type === 'cancel') { abort?.abort(); return undefined; }
  try {
    if (data.type === 'translate') {
      const value = [];
      for (const s of data.sentences) value.push(await translator.translate(s));
      postMessage({ type: 'result', id: data.id, value });
    } else if (data.type === 'tokenize') {
      postMessage({ type: 'result', id: data.id, value: data.sentences.map(translator.encode) });
    } else if (data.type === 'encode') {
      const value = await encoder.encode(data.queries);
      postMessage({ type: 'result', id: data.id, value }, value.map((v) => v.buffer));
    }
  } catch (e) {
    postMessage({ type: 'failed', id: data.id, detail: String(e) });
  }
  return undefined;
};
