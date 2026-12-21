// Offline harness for shelf maintenance APIs (GET/POST /shelves).
import { Readable } from 'node:stream';
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import * as plugin from '../dsh-shelf-inspector/index.js';
const routes = {};
const fakeCtx = { effect(fn) { const d = fn(); return () => { if (typeof d === 'function') d(); }; }, tools: { register() { return () => {}; } }, get(name) { if (name === 'webServer') return { register(route) { routes[route.path] = route.handler; return () => {}; } }; return undefined; } };
plugin.apply(fakeCtx);
function mkReq(method, url, body) { const req = Readable.from(body === undefined ? [] : [Buffer.from(body)]); req.method = method; req.url = url; return req; }
function mkRes() { return { status: null, headers: null, chunks: [], ended: false, writeHead(s, h) { this.status = s; this.headers = h; }, end(b) { if (b) this.chunks.push(Buffer.isBuffer(b) ? b : Buffer.from(b)); this.ended = true; }, destroy() {}, text() { return Buffer.concat(this.chunks).toString('utf8'); } }; }
async function call(p, req, res) { await routes[p](req, res); return res; }
const storeFile = 'data/shelf_maintenance.json';
let res = mkRes(); await call('/shelf-inspector/api/shelves', mkReq('GET', '/shelf-inspector/api/shelves'), res);
let d = JSON.parse(res.text());
console.log('GET shelves', res.status, 'ok', d.ok, 'count', d.shelves.length, 'active', d.activeId, 'first', d.shelves[0].name, d.shelves[0].layers + 'x' + d.shelves[0].columns);
if (!d.ok || d.shelves.length < 2 || d.shelves[0].layers !== 4 || d.shelves[0].columns !== 4) throw new Error('GET shelves unexpected');
const backup = readFileSync(storeFile, 'utf8');
const sh = d.shelves[0]; const grid = sh.grid.map((r) => r.slice()); grid[0][0] = 'xiangbala_egg';
res = mkRes(); await call('/shelf-inspector/api/shelves', mkReq('POST', '/shelf-inspector/api/shelves', JSON.stringify({ id: sh.id, name: '四排四层货架（测试）', layers: 4, columns: 4, grid })), res);
let u = JSON.parse(res.text()); console.log('POST update', res.status, 'ok', u.ok, 'name', u.shelf && u.shelf.name, 'cell', u.shelf && u.shelf.grid[0][0], 'entries', u.shelves && u.shelves.length);
if (!u.ok || u.shelf.name !== '四排四层货架（测试）' || u.shelf.grid[0][0] !== 'xiangbala_egg') throw new Error('update failed');
res = mkRes(); await call('/shelf-inspector/api/shelves', mkReq('POST', '/shelf-inspector/api/shelves', JSON.stringify({ name: '测试小货架', layers: 2, columns: 3, grid: [['lays_original', null, 'oreo_original'], ['xiangbala_egg', 'lays_cucumber', null]] })), res);
let n = JSON.parse(res.text()); console.log('POST new', res.status, 'ok', n.ok, 'id', n.shelf && n.shelf.id, 'count', n.shelves && n.shelves.length, 'meta', n.shelf && (n.shelf.layers + 'x' + n.shelf.columns));
if (!n.ok || n.shelf.layers !== 2 || n.shelf.columns !== 3 || n.shelves.length !== d.shelves.length + 1) throw new Error('new shelf failed');
res = mkRes(); await call('/shelf-inspector/api/shelves', mkReq('POST', '/shelf-inspector/api/shelves', JSON.stringify({ id: sh.id, name: 'bad', layers: 4, columns: 4, grid: [[null]] })), res);
let b = JSON.parse(res.text()); console.log('POST invalid', res.status, 'ok', b.ok, 'error', String(b.error).slice(0, 40));
if (b.ok) throw new Error('invalid grid should fail');
writeFileSync(storeFile, backup, 'utf8');
console.log('restored store; ALL SHELF API CHECKS PASSED');
