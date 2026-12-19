// Offline harness for the two new UI APIs: feature registry + real-image validation.
import { Readable } from 'node:stream';
import { readFileSync, writeFileSync, existsSync, unlinkSync } from 'node:fs';
import path from 'node:path';
import * as plugin from '../dsh-shelf-inspector/index.js';

const routes = {};
const fakeCtx = {
  effect(fn) { const d = fn(); return () => { if (typeof d === 'function') d(); }; },
  tools: { register() { return () => {}; } },
  get(name) { if (name === 'webServer') return { register(route) { routes[route.path] = route.handler; return () => {}; } }; return undefined; },
};
plugin.apply(fakeCtx);
function mkReq(method, url, body) { const req = Readable.from(body === undefined ? [] : [Buffer.from(body)]); req.method = method; req.url = url; return req; }
function mkRes() { return { status: null, headers: null, chunks: [], ended: false, writeHead(s, h) { this.status = s; this.headers = h; }, end(b) { if (b) this.chunks.push(Buffer.isBuffer(b) ? b : Buffer.from(b)); this.ended = true; }, destroy() {}, text() { return Buffer.concat(this.chunks).toString('utf8'); }, buf() { return Buffer.concat(this.chunks); } }; }
async function call(p, req, res) { await routes[p](req, res); return res; }
const dataUrl = (file, mime = 'image/jpeg') => `data:${mime};base64,` + readFileSync(file).toString('base64');
const storeFile = 'data/feature_entries/entries.json';
const beforeStore = JSON.parse(readFileSync(storeFile, 'utf8'));

// 1) list (seeded)
let res = mkRes(); await call('/shelf-inspector/api/features', mkReq('GET', '/shelf-inspector/api/features'), res);
let list = JSON.parse(res.text()); console.log('GET features', res.status, 'ok', list.ok, 'count', list.entries.length, 'names', list.entries.map((e) => e.name).join(','));
if (!list.ok || list.entries.length < 4) throw new Error('features list failed');

// 2) create entry with two images
const name = 'API测试条目';
res = mkRes();
await call('/shelf-inspector/api/features', mkReq('POST', '/shelf-inspector/api/features', JSON.stringify({
  name, product_image: dataUrl('data/feature_entries/builtin_oreo_original_product.jpg'), slot_image: dataUrl('data/feature_entries/builtin_oreo_original_slot.jpg'),
})), res);
let created = JSON.parse(res.text());
console.log('POST features', res.status, 'ok', created.ok, 'entry', created.entry && created.entry.id, 'dominant', created.entry && created.entry.product.dominant, 'slotDominant', created.entry && created.entry.slot.dominant, 'consistency', created.entry && created.entry.consistency);
if (!created.ok || !created.entry || created.entry.source !== 'user' || created.entry.product.feature_dim !== 119) throw new Error('create feature failed');
const eid = created.entry.id;

// 3) images of the new entry
for (const kind of ['product', 'slot']) {
  res = mkRes(); await call('/shelf-inspector/api/feature-image', mkReq('GET', `/shelf-inspector/api/feature-image?id=${eid}&kind=${kind}`), res);
  console.log('GET feature-image', kind, res.status, res.headers['Content-Type'], res.buf().length, 'bytes');
  if (res.status !== 200 || !String(res.headers['Content-Type']).startsWith('image/')) throw new Error('feature image failed');
}

// 4) real validation with a single compartment (Oreo pile reference)
const slotOreo = 'data/feature_entries/builtin_oreo_original_slot.jpg';
res = mkRes();
await call('/shelf-inspector/api/validate', mkReq('POST', '/shelf-inspector/api/validate', JSON.stringify({ image: dataUrl(slotOreo), image_name: 'oreo_slot_test.jpg' })), res);
let val = JSON.parse(res.text());
console.log('POST validate', res.status, 'ok', val.ok, 'predicted', val.predicted, val.predicted_name, 'confidence', val.confidence, 'review', val.needs_review, 'probs', val.probabilities && val.probabilities.length, 'matches', val.matches && val.matches.length);
if (!val.ok || val.predicted !== 'oreo_original' || val.confidence < 85) throw new Error('validate result unexpected');

// 5) validation with egg pile crop
const slotEgg = 'data/feature_entries/builtin_xiangbala_egg_slot.jpg';
res = mkRes(); await call('/shelf-inspector/api/validate', mkReq('POST', '/shelf-inspector/api/validate', JSON.stringify({ image: dataUrl(slotEgg), image_name: 'egg_slot_test.jpg' })), res);
let val2 = JSON.parse(res.text());
console.log('validate egg', val2.predicted, val2.predicted_name, val2.confidence);
if (!val2.ok || val2.predicted !== 'xiangbala_egg' || val2.confidence < 85) throw new Error('egg validate unexpected');

// cleanup test entry & files, restore store
const store = JSON.parse(readFileSync(storeFile, 'utf8'));
const te = store.entries.find((e) => e.id === eid);
if (te) { for (const f of [te.product_file, te.slot_file]) { const fp = path.join('data/feature_entries', f); if (existsSync(fp)) unlinkSync(fp); } }
store.entries = store.entries.filter((e) => e.id !== eid);
writeFileSync(storeFile, JSON.stringify(store, null, 1), 'utf8');
console.log('cleanup done; entries now', store.entries.length, 'ALL FEATURE API CHECKS PASSED');
