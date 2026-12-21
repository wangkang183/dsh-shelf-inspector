// Offline harness for store-level shelf maintenance API (multi-row shelves + SKU qty).
import { Readable } from 'node:stream';
import { readFileSync, writeFileSync } from 'node:fs';
import * as plugin from '../dsh-shelf-inspector/index.js';
const routes = {};
const fakeCtx = { effect(fn) { const d = fn(); return () => { if (typeof d === 'function') d(); }; }, tools: { register() { return () => {}; } }, get(name) { if (name === 'webServer') return { register(route) { routes[route.path] = route.handler; return () => {}; } }; return undefined; } };
plugin.apply(fakeCtx);
function mkReq(method, url, body) { const req = Readable.from(body === undefined ? [] : [Buffer.from(body)]); req.method = method; req.url = url; return req; }
function mkRes() { return { status: null, headers: null, chunks: [], ended: false, writeHead(s, h) { this.status = s; this.headers = h; }, end(b) { if (b) this.chunks.push(Buffer.isBuffer(b) ? b : Buffer.from(b)); this.ended = true; }, destroy() {}, text() { return Buffer.concat(this.chunks).toString('utf8'); } }; }
async function call(p, req, res) { await routes[p](req, res); return res; }
const storeFile = 'data/shelf_maintenance.json';
let res = mkRes(); await call('/shelf-inspector/api/store', mkReq('GET', '/shelf-inspector/api/store'), res);
let d = JSON.parse(res.text());
let st = d.store; let cells = 0, units = 0, filled = 0;
for (const r of st.rows) for (const row of r.grid) for (const c of row) { cells += 1; if (c) { filled += 1; units += c.qty; } }
console.log('GET store', res.status, 'ok', d.ok, 'name', st.name, 'rows', st.rows.length, 'cells', cells, 'filled', filled, 'units', units, 'firstCell', JSON.stringify(st.rows[0].grid[0][0]));
if (!d.ok || st.version !== 2 || st.rows.length !== 4 || cells !== 64 || !st.rows[0].grid[0][0].qty) throw new Error('GET store unexpected');
const backup = readFileSync(storeFile, 'utf8');
// update: edit row1 name, put 25 eggs in L1-C1, change qty of L1-C2 to 18
const rows = st.rows.map((r) => ({ ...r, grid: r.grid.map((row) => row.map((c) => c ? { ...c } : null)) }));
rows[0].name = '第 1 排货架（测试）'; rows[0].grid[0][0] = { sku: 'xiangbala_egg', qty: 25 }; rows[0].grid[0][1] = { sku: 'lays_cucumber', qty: 18 };
res = mkRes(); await call('/shelf-inspector/api/store', mkReq('POST', '/shelf-inspector/api/store', JSON.stringify({ name: '测试门店', rows })), res);
let u = JSON.parse(res.text()); console.log('POST update', res.status, 'ok', u.ok, 'name', u.store && u.store.name, 'row1', u.store && u.store.rows[0].name, 'cell', u.store && JSON.stringify(u.store.rows[0].grid[0][0]));
if (!u.ok || u.store.name !== '测试门店' || u.store.rows[0].grid[0][0].qty !== 25 || u.store.rows.length !== 4) throw new Error('update failed');
// add a 5th row 2 layers x 3 cols
const grid2 = [[{ sku: 'lays_original', qty: 10 }, null, { sku: 'oreo_original', qty: 6 }], [{ sku: 'xiangbala_egg', qty: 20 }, { sku: 'lays_cucumber', qty: 12 }, null]];
res = mkRes(); await call('/shelf-inspector/api/store', mkReq('POST', '/shelf-inspector/api/store', JSON.stringify({ name: '测试门店', rows: [...u.store.rows, { name: '第 5 排货架', layers: 2, columns: 3, grid: grid2 }] })), res);
let n = JSON.parse(res.text()); console.log('POST add row', res.status, 'ok', n.ok, 'rows', n.store && n.store.rows.length, 'last', n.store && n.store.rows[4].name, n.store && n.store.rows[4].layers + 'x' + n.store.rows[4].columns);
if (!n.ok || n.store.rows.length !== 5 || n.store.rows[4].grid[0][0].qty !== 10) throw new Error('add row failed');
// invalid qty 0
res = mkRes(); await call('/shelf-inspector/api/store', mkReq('POST', '/shelf-inspector/api/store', JSON.stringify({ name: 'bad', rows: [{ name: 'r', layers: 1, columns: 1, grid: [[{ sku: 'lays_original', qty: 0 }]] }] })), res);
let b = JSON.parse(res.text()); console.log('POST invalid qty', res.status, 'ok', b.ok, 'error', String(b.error).slice(0, 50));
if (b.ok) throw new Error('invalid qty should fail');
// invalid grid shape
res = mkRes(); await call('/shelf-inspector/api/store', mkReq('POST', '/shelf-inspector/api/store', JSON.stringify({ name: 'bad', rows: [{ name: 'r', layers: 2, columns: 2, grid: [[null]] }] })), res);
let b2 = JSON.parse(res.text()); console.log('POST invalid grid', res.status, 'ok', b2.ok, 'error', String(b2.error).slice(0, 50));
if (b2.ok) throw new Error('invalid grid should fail');
writeFileSync(storeFile, backup, 'utf8');
console.log('restored store; ALL STORE API CHECKS PASSED');
