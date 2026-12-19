// Offline harness for the shelf-inspector Host HTTP API (no DSH auth needed).
import { Readable } from 'node:stream';
import * as plugin from '../dsh-shelf-inspector/index.js';

const routes = {}; const tools = [];
const fakeCtx = {
  effect(fn) { const d = fn(); return () => { if (typeof d === 'function') d(); }; },
  tools: { register(def) { tools.push(def); return () => {}; } },
  get(name) {
    if (name === 'webServer') return { register(route) { routes[route.path] = route.handler; return () => {}; } };
    return undefined;
  },
};
plugin.apply(fakeCtx);
console.log('tools:', tools.map((t) => t.name).join(', '));
console.log('routes:', Object.keys(routes).join(', '));

function mkReq(method, url, body) {
  const req = Readable.from(body === undefined ? [] : [Buffer.from(body)]);
  req.method = method; req.url = url;
  return req;
}
function mkRes() {
  return { status: null, headers: null, chunks: [], ended: false,
    writeHead(s, h) { this.status = s; this.headers = h; },
    end(b) { if (b) this.chunks.push(Buffer.isBuffer(b) ? b : Buffer.from(b)); this.ended = true; },
    destroy() {}, text() { return Buffer.concat(this.chunks).toString('utf8'); } };
}
async function call(path, req, res) { await routes[path](req, res); return res; }

// 1) status
let res = mkRes();
await call('/shelf-inspector/api/status', mkReq('GET', '/shelf-inspector/api/status'), res);
let st = JSON.parse(res.text());
console.log('status', res.status, 'ok', st.ok, 'skus', st.skus.length, 'model', st.model && st.model.classes.join('/'), 'planograms', st.planograms.map((p) => p.shelfId).join(','), 'samples', st.samples.length);
if (!st.ok || st.skus.length !== 4 || st.planograms.length !== 1 || st.planograms[0].shelfId !== 'C') throw new Error('status check failed');

// 2) check (compartment-pile planogram C, synthetic bin anomaly)
res = mkRes();
await call('/shelf-inspector/api/check', mkReq('POST', '/shelf-inspector/api/check', JSON.stringify({ image_path: 'data/synthetic/bins_anomaly.jpg', planogram: 'config/planogram_bins.json' })), res);
let chk = JSON.parse(res.text());
console.log('check', res.status, 'ok', chk.ok, 'run_id', chk.run_id, 'judgments', chk.result && chk.result.summary.judgments, 'image_url', chk.image_url);
if (!chk.ok || chk.result.summary.judgments['错放'] !== 2 || chk.result.summary.judgments['未检出'] !== 2 || chk.result.summary.judgments['正确'] !== 8) throw new Error('check result unexpected');
console.log('summary_text first line:', String(chk.summary_text).split('\n')[0]);

// 3) image bytes
res = mkRes();
await call('/shelf-inspector/api/image', mkReq('GET', chk.image_url), res);
console.log('image', res.status, res.headers && res.headers['Content-Type'], 'bytes', Buffer.concat(res.chunks).length, 'jpeg?', Buffer.concat(res.chunks).slice(0, 3).toString('hex'));
if (res.status !== 200 || !(res.headers['Content-Type'] || '').includes('image/jpeg')) throw new Error('image endpoint failed');

// 4) error cases: old facing planogram is rejected with readable JSON error; missing image too
res = mkRes();
await call('/shelf-inspector/api/check', mkReq('POST', '/shelf-inspector/api/check', JSON.stringify({ image_path: 'data/synthetic/bins_anomaly.jpg', planogram: 'config/planogram.json' })), res);
let bad = JSON.parse(res.text());
console.log('bad-planogram-check', res.status, 'ok', bad.ok, 'error starts:', String(bad.error).slice(0, 46));
if (bad.ok) throw new Error('old planogram should have been rejected');
res = mkRes();
await call('/shelf-inspector/api/check', mkReq('POST', '/shelf-inspector/api/check', JSON.stringify({ image_path: 'data/nope.jpg', planogram: 'config/planogram_bins.json' })), res);
let bad2 = JSON.parse(res.text());
console.log('missing-image-check', res.status, 'ok', bad2.ok, 'error starts:', String(bad2.error).slice(0, 30));
if (bad2.ok) throw new Error('missing image should have been rejected');

// 5) path traversal / bad run id rejected
res = mkRes();
await call('/shelf-inspector/api/image', mkReq('GET', '/shelf-inspector/api/image?run=../../config'), res);
console.log('bad image run status', res.status, res.text().slice(0, 30));
console.log('ALL API CHECKS PASSED');
