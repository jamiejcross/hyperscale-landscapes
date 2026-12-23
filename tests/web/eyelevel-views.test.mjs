// The eye-level view's link, captions, sheets and scene data (brief, stages 3 and 4).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { parseView, viewSearch } from '../../web/js/urlstate.js';
import { dotsAlong, SHEET, widthAt100 } from '../../web/js/scene/eyelevel-math.js';
import { compass, defaultTime, eyeFacts, eyeManifest, leafAt } from '../../web/js/scene/eyelevel-caption.js';
import { A3, pdfOf, pngWithDpi, sheetPlan } from '../../web/js/export/eyelevel-sheet.js';
import { decodeGrid, nearDwelling, nearestRoadPoint, smooth } from '../../web/js/scene/eyelevel-land.js';

const root = new URL('../../', import.meta.url), read = p => JSON.parse(readFileSync(new URL(p, root)));
const gz = p => JSON.parse(gunzipSync(readFileSync(new URL(p, root))));
const VIEW = { E: 320907, N: 690445.5, h: 1.6, dir: 16.7, tilt: -2.5, proj: 'cyl', hfov: 90, surf: 'dtm', avr: 0, wire: true, t: '2026-12-21T12:00' };

test('an eye-level link reads back as the view that wrote it', () => {
  assert.deepEqual(parseView(viewSearch('?site=larbert', { eye: VIEW })).eye, VIEW);
  const high = { ...VIEW, h: 4, reason: 'upstairs window of a public library' };
  assert.deepEqual(parseView(viewSearch('', { eye: high })).eye, high);
});
test('leaving the view takes all its parameters out of the link and no others', () => {
  const s = viewSearch('?site=larbert&lang=en', { eye: VIEW });
  assert.equal(viewSearch(s, { eye: null }), '?site=larbert&lang=en');
});
test('out-of-range and malformed eye-level parameters are dropped', () => {
  assert.equal(parseView('?eye=somewhere').eye, undefined);
  assert.deepEqual(parseView('?eye=1,2&h=9999&dir=700&tilt=80&proj=fisheye&hfov=400&surf=x&avr=3&t=noon').eye, { E: 1, N: 2 });
});
test('dots keep an even spacing across joins, and a runaway stretch cannot stall the page', () => {
  const at = []; let since = 0, from = 0;
  for (const d of [3, 7.5, 0.4, 12, 1]) { const r = dotsAlong(d, since, 4); at.push(...r.dots.map(s => from + s)); since = r.since; from += d; }
  assert.deepEqual(at.map(v => +v.toFixed(6)), [4, 8, 12, 16, 20]);
  assert.deepEqual(dotsAlong(1e9, 2, 4), { dots: [], since: 0 });
  assert.deepEqual(dotsAlong(Infinity, 2, 4), { dots: [], since: 0 });
});
test('at 100% the 39.6° picture is 390 x 260 mm and fits an A3 sheet', () => {
  const [s] = sheetPlan({ proj: 'planar', hfov: 39.6 });
  assert.deepEqual([s.widthMm, s.heightMm, s.scale], [390, 260, 1]);
  assert.ok(s.widthMm + 2 * A3.margin <= A3.w && s.heightMm + A3.top < A3.h);
  const two = sheetPlan({ proj: 'planar', hfov: 39.6 }, { extra150: true })[1];
  assert.equal(two.scale, 1.5);
  assert.ok(Math.abs(Math.tan(two.hfov * Math.PI / 360) * 1.5 - Math.tan(39.6 * Math.PI / 360)) < 1e-9);
});
test('a panorama gets an overview and then sheets that cover it once', () => {
  for (const hfov of [60, 90, 120, 180]) {
    const [all, ...parts] = sheetPlan({ proj: 'cyl', hfov });
    assert.ok(all.overview && all.scale < 1 && Math.abs(all.scale - SHEET.widthMm / widthAt100({ proj: 'cyl', hfov })) < 1e-9);
    assert.ok(Math.abs(parts.reduce((a, p) => a + p.hfov, 0) - hfov) < 1e-9);
    parts.forEach((p, i) => { if (i) assert.ok(Math.abs(p.change.turn - parts[i - 1].change.turn - p.hfov) < 1e-9); });
  }
});
test('the PDF page is A3 landscape and its cross-reference table is right', async () => {
  const jpeg = new Uint8Array([255, 216, 255, 217]), b = Buffer.from(await pdfOf([{ jpeg, pxW: 4961, pxH: 3508, wMm: A3.w, hMm: A3.h }, { jpeg, pxW: 1, pxH: 1, wMm: A3.w, hMm: A3.h }], { title: 'Auchtertool – test' }).arrayBuffer()), s = b.toString('latin1');
  assert.match(s, /MediaBox \[0 0 1190\.551 841\.89\]/); assert.match(s, /\/Count 2/);
  const start = +/startxref\n(\d+)/.exec(s)[1]; assert.equal(s.slice(start, start + 4), 'xref');
  s.slice(start).split('\n').filter(l => / 00000 n/.test(l)).forEach((l, i) => assert.ok(s.startsWith(`${i + 1} 0 obj`, +l.slice(0, 10))));
});
test('the PNG says 300 dpi, with a valid checksum', () => {
  const png = new Uint8Array(45); png.set([137, 80, 78, 71, 13, 10, 26, 10]); const out = Buffer.from(pngWithDpi(png, 300));
  assert.equal(out.length, 66); assert.equal(out.toString('latin1', 37, 41), 'pHYs'); assert.equal(out.readUInt32BE(41), 11811); assert.equal(out[49], 1);
  let c = -1; for (let i = 37; i < 50; i++) { c ^= out[i]; for (let k = 0; k < 8; k++) c = (c >>> 1) ^ (c & 1 ? 0xedb88320 : 0); }
  assert.equal(out.readUInt32BE(50), ~c >>> 0);
});
test('directions and the default time', () => {
  assert.deepEqual([0, 16.7, 90, 225, 359].map(compass), ['N', 'NNE', 'E', 'SW', 'N']);
  assert.equal(defaultTime('US-NY', new Date('2026-12-22T02:00:00Z')), '2026-12-21T12:00');
  assert.equal(defaultTime('GB-SCT', new Date('2026-12-22T02:00:00Z')), '2026-12-22T12:00');
});
test('a stepped traced outline is straightened by no more than 2 m; short outlines are left alone', () => {
  const ring = []; for (let i = 0; i <= 100; i++) ring.push([i, i % 2]); for (let i = 100; i >= 0; i--) ring.push([i, 60 + i % 2]);
  const out = smooth(ring); assert.ok(out.length < 10);
  const off = p => Math.min(...out.map((a, i) => { const b = out[(i + 1) % out.length], dx = b[0] - a[0], dy = b[1] - a[1], t = Math.min(1, Math.max(0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy))); return Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy); }));
  assert.ok(Math.max(...ring.map(off)) <= 2 + 1e-9);
  const box = [[0, 0], [10, 0], [10, 1], [0, 1]]; assert.equal(smooth(box), box);
});
test('every site has a surface or horizon file that decodes to believable heights', () => {
  const dir = new URL('data/sites/', root), files = readdirSync(dir).filter(f => f.endsWith('.eyelevel.json.gz')); assert.equal(files.length, 32);
  for (const f of files) {
    const e = gz(`data/sites/${f}`); assert.equal(e.schema, 'hyperscale-landscapes/site-eyelevel@1');
    for (const G of [e.horizon, e.dsm].filter(g => g?.data)) { const z = decodeGrid(G); assert.equal(z.length, G.w * G.h); for (const v of z) assert.ok(v > -60 && v < 1700, `${f}: ${v}`); }
  }
});
test('curated viewpoints: 3 to 5 at each test site, public places, inside the model, no personal fields', () => {
  for (const id of ['auchtertool-cato', 'larbert', 'chapelcross', 'cayuga-lansing']) {
    const v = read(`data/sites/${id}.geojson`).properties.viewpoints; assert.ok(v.length >= 3 && v.length <= 5, id);
    assert.equal(new Set(v.map(p => p.id)).size, v.length);
    for (const p of v) { assert.deepEqual(Object.keys(p).filter(k => !['id', 'name', 'kind', 'coords', 'direction', 'why', 'why_status', 'source'].includes(k)), []); assert.doesNotMatch(`${p.name} ${p.why}`, /\b(Mr|Mrs|Ms|Dr)\b|@|\bcottage\b/i); }
  }
});
test('the dwelling check and the road finder', () => {
  const sq = (x, y, s) => [[x, y], [x + s, y], [x + s, y + s], [x, y + s]];
  const pack = { buildings: [{ rings: [sq(0, 0, 10)], d: true }, { rings: [sq(100, 0, 10)], d: false }] };
  assert.ok(nearDwelling(pack, 5, 5)); assert.ok(nearDwelling(pack, 18, 5)); assert.ok(!nearDwelling(pack, 25, 5)); assert.ok(!nearDwelling(pack, 105, 5));
  assert.deepEqual(nearestRoadPoint([{ p: [0, 0, 100, 0] }], 40, 30), { at: [40, 0], distance: 30 });
  assert.equal(nearestRoadPoint([{ p: [0, 0, 100, 0] }], 40, 300), null);
});
test('trees are in leaf from May to October unless the user chooses', () => {
  assert.deepEqual(['01', '04', '05', '10', '11', '12'].map(m => leafAt(`2026-${m}-15T12:00`)), ['bare', 'bare', 'in', 'in', 'bare', 'bare']);
});
test('a block this tool placed is never given a line-of-sight result; a published layout is', () => {
  const t = k => k, item = kind => ({ name: 'A', kind, evidence: 'indicative', style: 'dashed', heightM: 15, polys: [], source: 's' });
  const S = { E: 1, N: 2, h: 1.6, dir: 0, tilt: 0, proj: 'planar', hfov: 39.6, surf: 'dtm', avr: 1, dc: true, t: '2026-12-21T12:00', kind: 'default' };
  const P = { cam: { ground: 10, source: 'x' }, sight: { fraction: 0, visible: 0, total: 9 }, toBuilding: { distance: 100 }, ridges: [] };
  const land = kind => ({ pack: { site: 'x', name: 'X', region: 'GB-SCT', bbox: { min_lon: -3, min_lat: 56, max_lat: 56.01 }, buildings: [], items: [item(kind)], zones: [], massing: { extent: { area_m2: 100, height_m: 15 } } }, frame: { epsg: 27700, toApp: () => [0, 0], toAppBearing: () => 0 }, lidar: { res_m: 1 }, bands: () => [{ to: 500, what: 'LiDAR' }], inModel: () => true });
  const placed = eyeFacts(S, land('extent'), P, t), drawn = eyeFacts(S, land('building'), P, t);
  assert.deepEqual([placed.visibility, placed.toBuilding, placed.noSight], [null, null, 'eye.vis.placed']);
  assert.equal(eyeManifest(S, land('extent'), P, t).visibility, null); assert.equal(placed.viewpoint, 'eye.vp.default');
  assert.equal(drawn.visibility, 'eye.vis.none'); assert.equal(drawn.noSight, null); assert.ok(drawn.toBuilding);
});

test('eye level is offered only where the bundle has LiDAR ground', async () => {
  const { readFileSync } = await import('node:fs'), { gunzipSync } = await import('node:zlib');
  const app = readFileSync(new URL('../../web/js/app.js', import.meta.url), 'utf8');
  assert.match(app, /hasEyeLevel = \(\) => !!\(state\.bundle\?\.eyelevel && state\.bundle\.elevation\?\.lidar\)/);
  assert.equal(app.match(/bundle\?\.eyelevel/g).length, 1);      // every check goes through it
  const b = JSON.parse(gunzipSync(readFileSync(new URL('../../data/sites/killean-cowal.bundle.json.gz', import.meta.url))));
  assert.equal(b.elevation.lidar, undefined);
});
