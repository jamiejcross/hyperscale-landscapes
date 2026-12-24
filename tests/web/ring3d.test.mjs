// Buildings and trees in 3D across the detail ring (trial): web/js/scene/ring3d-math.js.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { ring3dFile } from '../../web/js/data/sites.js';
import { bySquare, ringBlocks, ringFootprints, ringTrees, softened } from '../../web/js/scene/ring3d-math.js';

const square = (id, x, tags = {}) => ({ t: 'w', id, tags: { building: 'yes', ...tags }, g: [0, x, 0, 10, 10, 0, 0, -10, -10, 0] });       // micro-degrees
const section = { rows: { w1: [82, 60, 90, 0, 0], w2: [10, 5, 90, 0, 1] }, checks: ['', 'no roof found'], programmes: [{ id: 'p', years: '2020-2021' }], cut: { w3: [[[[-4, 0], [0, 0], [0, 4], [-4, 4], [-4, 0]]]] } };
const toMm = (lon, lat) => [lon * 1e6, lat * 1e6];

test('heights follow the model\'s rule, and a building on the edge uses its cut outline', () => {
  const F = ringFootprints([square(1, 0), square(2, 100, { 'building:levels': '2' }), square(3, 200), { t: 'w', id: 4, tags: { highway: 'path' }, g: [0, 0, 5, 5] }], { buildings: section }, toMm, 0.5);
  assert.deepEqual(F.map(f => f.osm), ['w1', 'w2', 'w3']);
  assert.deepEqual(F[2].rings[0][0], [-2, 0]);                          // metres x mm per metre
  const B = ringBlocks(F, () => 5, 0.5), top = B.at.map(b => { let z = -Infinity; for (let i = b.start; i < b.start + b.count; i++) z = Math.max(z, B.positions[3 * i + 2]); return +z.toFixed(3); });
  assert.deepEqual(top, [5 + 8.2 / 2, 5 + 6 / 2, 5 + 6 / 2]);            // LiDAR; storeys, as no roof was found; assumed
  assert.deepEqual(B.sources, { lidar: 1, storeys: 1, assumed: 1 });
});

test('blocks are walls and roofs only, facing outward', () => {
  const B = ringBlocks(ringFootprints([square(1, 0)], { buildings: section }, toMm, 0.5), () => 5, 0.5);
  assert.equal(B.positions.length / 9, 10);                              // 4 walls and a roof, two triangles each
  for (let i = 0; i < B.roof.length; i++) {
    assert.ok(Math.abs(B.normals[3 * i + 2] - (B.roof[i] ? 1 : 0)) < 1e-6);
    if (!B.roof[i]) assert.ok((B.positions[3 * i] - 5) * B.normals[3 * i] + (B.positions[3 * i + 1] - 5) * B.normals[3 * i + 1] > 0);
  }
});

test('squares hold every item once, and softening moves toward grey and the background', () => {
  const at = [[0, 0], [5, 5], [-1, 0], [12, 3]], S = bySquare(4, i => at[i], 10);
  assert.deepEqual([...S.values()].flat().sort(), [0, 1, 2, 3]); assert.equal(S.size, 3);
  assert.deepEqual(softened([200, 100, 0], { desat: 0, blend: 0 }, [0, 0, 0]), [200, 100, 0]);
  assert.deepEqual(softened([200, 100, 0], { desat: 1, blend: 0 }, [0, 0, 0]).map(Math.round), [119, 119, 119]);
  assert.deepEqual(softened([200, 100, 0], { desat: 0, blend: 1 }, [9, 8, 7]), [9, 8, 7]);
});

test('phones and tablets load the lighter file, computers the full one where there is one', () => {
  const both = { file: 'a', full: { file: 'b' } };
  assert.deepEqual([ring3dFile(both, true), ring3dFile(both, false), ring3dFile({ file: 'a' }, false)], ['a', 'b', 'a']);
});

test('each baked file has every tree in the ring, and nothing that prints reads it', () => {
  const dir = new URL('../../data/sites/', import.meta.url);
  for (const f of readdirSync(dir).filter(n => n.endsWith('.ring3d.json.gz'))) {
    const pack = JSON.parse(gunzipSync(readFileSync(new URL(f, dir)))), b = JSON.parse(gunzipSync(readFileSync(new URL(f.replace('ring3d', 'bundle'), dir))));
    const M = 111320, W = (b.bbox.max_lon - b.bbox.min_lon) * M * Math.cos((b.bbox.min_lat + b.bbox.max_lat) / 2 * Math.PI / 180), H = (b.bbox.max_lat - b.bbox.min_lat) * M;
    const T = ringTrees(pack, W, H); assert.equal(T.count, b.ring3d.trees);
    if (b.ring3d.full) { const E = JSON.parse(gunzipSync(readFileSync(new URL(b.ring3d.full.file, dir)))); assert.ok(E.trees.every); assert.equal(ringTrees(E, W, H).count, b.ring3d.full.trees); }
    for (let i = 0; i < T.count; i++) if (T.d[i] > b.detail.pad_m * 1.5 || T.h[i] < 4 || T.crownR[i] <= 0) assert.fail(`${f}: tree ${i}`);
  }
  for (const f of ['geom/model.js', 'export/threemf.js', 'export/stl.js', 'export/section.js', 'export/walls.js']) {
    const u = new URL(`../../web/js/${f}`, import.meta.url); assert.ok(existsSync(u)); assert.doesNotMatch(readFileSync(u, 'utf8'), /ring3d/);
  }
});
