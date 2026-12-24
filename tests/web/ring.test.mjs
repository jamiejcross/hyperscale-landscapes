// The detail ring's pure functions (web/js/scene/ring-math.js), its place in the
// context views, and that it stays out of the print.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { bandMesh, boxed, decodeElements, groupByTile, plainContext, ringRect, ringSampler, ringSoften, ringVectors, RING_SOFTEN, RING_TEXTURE_MAX, stripTiles, tilePlan, tileVectors } from '../../web/js/scene/ring-math.js';
import { decodeContextGrid } from '../../web/js/scene/apron-math.js';
import { CONTEXT_VIEWS, parseView, viewSearch } from '../../web/js/urlstate.js';
import { contextViews } from '../../web/js/scene/extras.js';
import { parseOSM } from '../../web/js/data/overpass.js';

const encode = (rows) => { const d = Int16Array.from(rows.flatMap(r => r.map((v, i) => Math.round(v * 10) - (i ? Math.round(r[i - 1] * 10) : 0)))); return Buffer.from(d.buffer).toString('base64'); };
const area = m => { let s = 0; for (let i = 0; i < m.indices.length; i += 3) { const [a, b, c] = [0, 1, 2].map(k => m.indices[i + k]), P = m.positions; s += ((P[3 * b] - P[3 * a]) * (P[3 * c + 1] - P[3 * a + 1]) - (P[3 * b + 1] - P[3 * a + 1]) * (P[3 * c] - P[3 * a])) / 2; } return s; };
const model = { x0: 0, y0: 0, x1: 100, y1: 50 }, ground = (x, y) => 5 + 0.02 * x + Math.sin(y / 9);
const inner = { xs: Array.from({ length: 41 }, (_, i) => i * 2.5), ys: Array.from({ length: 21 }, (_, i) => i * 2.5), z: (x, y) => ground(x, y) + 0.3 };

test('the ring shares the edge vertices it joins, covers its area once and faces up', () => {
  const a = bandMesh({ outer: { x0: -30, y0: -31, x1: 131, y1: 80 }, inner, z: ground, step: 1.7 });
  const at = new Set(a.inner.map(i => [0, 1, 2].map(k => a.positions[3 * i + k].toFixed(3)).join()));
  for (const x of inner.xs) for (const y of [0, 50]) assert.ok(at.has([x, y, inner.z(x, y)].map(v => Math.fround(v).toFixed(3)).join()), `${x},${y}`);
  assert.equal(a.inner.length, 2 * (inner.xs.length + inner.ys.length) - 4);
  assert.ok(Math.abs(area(a) - (161 * 111 - 100 * 50)) < 0.5);       // no gap, no overlap
  for (let i = 2; i < a.normals.length; i += 3) assert.ok(a.normals[i] > 0);
  // the next band, at a wider spacing, takes the first one's outer vertices as they are
  const b = bandMesh({ outer: { x0: -60, y0: -61, x1: 161, y1: 110 }, inner: a.edge, z: ground, step: 4 });
  assert.equal(b.inner.length, 2 * (a.edge.xs.length + a.edge.ys.length) - 4);
  assert.ok(Math.abs(area(b) - (221 * 171 - 161 * 111)) < 0.5);
  const outerA = new Set(); for (let i = 0; i < a.positions.length; i += 3) outerA.add([0, 1, 2].map(k => a.positions[i + k].toFixed(3)).join());
  for (const i of b.inner) assert.ok(outerA.has([0, 1, 2].map(k => b.positions[3 * i + k].toFixed(3)).join()));
});

test('heights: 4 m cells near, 8 m beyond, the model where the ring leaves it out', () => {
  const near = { w: 8, h: 6, dx_m: 1, dy_m: 1, x0_m: -2, y_top_m: 4, hole: { row0: 2, row1: 4, col0: 2, col1: 6 }, data: encode(Array.from({ length: 6 }, () => Array(8).fill(10))) };
  const far = { w: 8, h: 7, dx_m: 2, dy_m: 2, x0_m: -6, y_top_m: 8, hole: { row0: 2, row1: 5, col0: 2, col1: 6 }, data: encode(Array.from({ length: 7 }, () => Array(8).fill(20))) };
  const s = ringSampler({ elevation: near, elevation_far: far }, () => 12);
  assert.equal(s(-1.5, 1), 10); assert.equal(s(-5, 1), 20); assert.equal(s(1, 1), 12);
  assert.ok(s(0, 1) > 10.9 && s(0, 1) < 11.1);                        // half way across the model's edge
  assert.deepEqual(ringRect({ elevation: near, elevation_far: far }), { x0: -6, y0: -6, x1: 10, y1: 8 });
});

test('the coded features are Overpass elements again', () => {
  const [n, w, r] = decodeElements([{ t: 'n', id: 1, tags: {}, g: [56100000, -3200000] }, { t: 'w', id: 2, tags: { highway: 'track' }, g: [56100000, -3200000, 1, -2, null, 100, 100] },
    { t: 'r', id: 3, tags: {}, m: [['outer', [56000000, -3000000, 5, 5]]] }]);
  assert.deepEqual([n.lat, n.lon], [56.1, -3.2]);
  assert.deepEqual(w.geometry, [{ lat: 56.1, lon: -3.2 }, { lat: 56.100001, lon: -3.200002 }, null, { lat: 56.100101, lon: -3.199902 }]);
  assert.deepEqual(r.members, [{ type: 'way', role: 'outer', geometry: [{ lat: 56, lon: -3 }, { lat: 56.000005, lon: -2.999995 }] }]);
});

test('tiles cover the ring once, within the texture limits', () => {
  const ring = { x0: -140, y0: -140, x1: 290, y1: 215 }, m = { x0: 0, y0: 0, x1: 150, y1: 75 };
  for (const px of [4096 / 150, 6144 / 150]) {
    const p = tilePlan({ model: m, ring, nearMm: 37.5, pxPerMm: px, maxPx: 8064 });
    assert.ok(p.bytes <= RING_TEXTURE_MAX);
    const sum = p.tiles.reduce((s, t) => s + (t.x1 - t.x0) * (t.y1 - t.y0), 0);
    assert.ok(Math.abs(sum - (430 * 355 - 150 * 75)) < 1e-6);
    for (const t of p.tiles) assert.ok((t.x1 - t.x0) * t.pxPerMm <= 8064.01 && (t.y1 - t.y0) * t.pxPerMm <= 8064.01);
    assert.ok(p.nearScale > 0.9);                                     // the model's own sharpness by its edge
  }
  assert.equal(stripTiles(m, m, 10, 100).length, 0);
  const g = groupByTile({ positions: [0, 0, 0, 1, 0, 0, 0, 1, 0, 10, 0, 0, 11, 0, 0, 10, 1, 0], indices: [3, 4, 5, 0, 1, 2] }, [{ x0: 0, y0: 0, x1: 5, y1: 5 }, { x0: 5, y0: 0, x1: 20, y1: 5 }]);
  assert.deepEqual([[...g.indices], g.groups], [[0, 1, 2, 3, 4, 5], [{ start: 0, count: 3, tile: 0 }, { start: 3, count: 3, tile: 1 }]]);
});

test('softening: flat on a narrow ring, growing to the edge on a wide one', () => {
  assert.deepEqual(ringSoften(700, 800), { desat: RING_SOFTEN.desat, blend: RING_SOFTEN.blend });
  assert.deepEqual(ringSoften(0, 3000), { desat: 0.25, blend: 0.1 });
  const e = ringSoften(3000, 3000); assert.ok(Math.abs(e.desat - 0.45) < 1e-9 && Math.abs(e.blend - 0.2) < 1e-9);
  assert.deepEqual(ringSoften(3000, 3000, { desat: 0, blend: 0, edge: null, rampOverM: 800 }), { desat: 0, blend: 0 });
});

test('a feature that crosses a tile is moved whole; one out of reach is left out', () => {
  const V = boxed({ roads: [{ k: 'primary', p: [0, 0, 50, 50] }, { k: 'primary', p: [90, 90, 95, 95] }], lakes: [{ rings: [[5, 5, 9, 5, 9, 9, 5, 5]] }], residues: [{ disc: [6, 6, 1.6] }] });
  const t = tileVectors(V, { x0: 5, y0: 5, x1: 20, y1: 20 }, 1);
  assert.deepEqual(t.roads.map(r => r.p), [[-5, -5, 45, 45]]); assert.deepEqual(t.lakes[0].rings, [[0, 0, 4, 0, 4, 4, 0, 0]]); assert.deepEqual(t.residues[0].disc, [1, 1, 1.6]);
  assert.deepEqual(V.roads[0].p, [0, 0, 50, 50]);
});

test('the wider context cut back is the grid it was', () => {
  const rows = Array.from({ length: 11 }, (_, r) => Array.from({ length: 13 }, (_, c) => 100 + r * 3 + c)), E = { w: 13, h: 11, dx_m: 20, dy_m: 20, x0_m: -80, y_top_m: 140, pad_cells_x: 4, pad_cells_y: 4, model_cells_x: 4, model_cells_y: 2, data: encode(rows) };
  const { z, context } = plainContext({ pad_m: 80, pad_plain_m: 40, elevation: E });
  assert.deepEqual([context.pad_m, context.elevation.w, context.elevation.h, context.elevation.x0_m, context.elevation.y_top_m, context.elevation.pad_cells_x], [40, 9, 7, -40, 100, 2]);
  const all = decodeContextGrid(E); assert.equal(z[0], all[2 * 13 + 2]); assert.equal(z[z.length - 1], all[8 * 13 + 10]);
  const c = { pad_m: 80, elevation: E }; assert.equal(plainContext(c).context, c);          // (no ring: as it is)
});

test('context views: any of Terrain, Electricity Grid and Detail ring; Geological and Visual screening alone', () => {
  const all = ['landscape', 'energy', 'detail', 'geology', 'screening'];
  assert.equal(CONTEXT_VIEWS.length, 9);
  for (const v of CONTEXT_VIEWS) {
    assert.deepEqual(parseView(`?ctx=${v}`), { ctx: v });
    assert.deepEqual(parseView(`?ctx=${v.split(',').reverse().join(',')}`), { ctx: v });
    assert.deepEqual(parseView(viewSearch('', { ctx: v })), { ctx: v });
    assert.equal(contextViews(v, all).join(','), v);
  }
  assert.deepEqual(contextViews('detail,geology', all), ['geology']);
  assert.deepEqual(parseView('?ctx=detail,geology'), {});
  assert.deepEqual(contextViews(null, all), []);                                                 // only the model at first
  assert.deepEqual(contextViews('landscape,detail', ['landscape', 'energy']), ['landscape']);    // a site with no ring
  assert.deepEqual(contextViews('landscape,energy', all), ['landscape', 'energy']);             // links made before the ring
  assert.deepEqual(contextViews(null, ['geology']), []);
});

test('the print never reads the ring', () => {
  for (const f of ['geom/model.js', 'export/threemf.js', 'export/stl.js', 'export/section.js', 'export/walls.js']) {
    const s = readFileSync(new URL(`../../web/js/${f}`, import.meta.url), 'utf8');
    assert.doesNotMatch(s, /\.detail\b|scene\/ring/, f);
  }
});

test('the ring paints what the model paints, from the same features', async () => {
  const { buildModel } = await import('../../web/js/geom/model.js').catch(() => ({}));
  const dir = new URL('../../data/sites/', import.meta.url), f = readdirSync(dir).find(n => n.startsWith('auchtertool-cato') && n.endsWith('.bundle.json.gz'));
  const b = JSON.parse(gunzipSync(readFileSync(new URL(f, dir)))), osm = parseOSM(b.osm);
  const V = ringVectors(osm, (lon, lat) => [(lon - b.bbox.min_lon) * 1000, (lat - b.bbox.min_lat) * 1000], 0.05);
  assert.ok(buildModel); assert.ok(V.footprints.length > 0 && V.footprints.length <= osm.buildings.length);
  assert.equal(V.lakes.length >= osm.water.length, true); assert.equal(V.waterways.length >= osm.waterways.length, true);
  const src = readFileSync(new URL('../../web/js/geom/model.js', import.meta.url), 'utf8');
  for (const k of Object.keys(V).filter(k => k !== 'powerPoints')) assert.match(src, new RegExp(`${k}: \\[\\]`), k);     // the same lists as the model's
});

test('the sources download states the width, the thinning, the survey and the map data date', async () => {
  const { ringManifest } = await import('../../web/js/export/ring.js');
  const E = { source: 'scottish-lidar-phase-5', programmes: ['phase-5'], gap_fraction: 0.02, gap_fill_source: 'copernicus-30m', res_m: 4, w: 2, h: 2, data: 'AAAA', attribution: 'Elevation: x' };
  const m = ringManifest({ label: 'CONTEXT', pad_m: 2000, pad_requested_m: 3000, bbox: {}, thinning: ['lidar_8m'], elevation: E, osm: { query: 'web-v2', osm_base: '2026-12-22T00:00:00Z', kept: 5, dropped_inside: 2, dropped_cultural: 0, attribution: '© OpenStreetMap contributors', elements: [{}] } },
    { name: 'X', context: { elevation: { source: 'copernicus-30m', offset_m: 1, offset_ring_m: 2 } }, shown: true });
  assert.deepEqual([m.width_m, m.width_requested_m, m.thinning_to_fit, m.label, m.shown], [2000, 3000, ['lidar_8m'], 'CONTEXT', true]);
  assert.deepEqual([m.elevation.programmes, m.elevation.gap_fraction, m.elevation.gap_fill_source, m.features.map_data_as_of, m.surrounding_terrain.offset_to_ring_m], [['phase-5'], 0.02, 'copernicus-30m', '2026-12-22T00:00:00Z', 2]);
  assert.doesNotMatch(JSON.stringify(m), /AAAA/);                      // sources, not data
});
