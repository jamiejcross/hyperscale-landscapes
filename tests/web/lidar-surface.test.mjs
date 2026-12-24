// The LiDAR surface files and the triangles made from them (lidar-math.js), against the baked files.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { decodeLevel, levelMesh, levelRect, levelHeight, thinLevels } from '../../web/js/scene/lidar-math.js';
import { contextViews } from '../../web/js/scene/extras.js';
import { parseView, viewSearch } from '../../web/js/urlstate.js';
import { SURFACES, isPhoto } from '../../web/js/data/imagery.js';

const dir = new URL('../../data/sites/', import.meta.url), index = JSON.parse(readFileSync(new URL('lidar.json', dir)));
const load = id => JSON.parse(gunzipSync(readFileSync(new URL(index[id].file, dir))));
const level = (w, h, dx, x0, yTop) => ({ w, h, dx_m: dx, dy_m: dx, x0_m: x0, y_top_m: yTop });

test('every listed site has its files, and only the 10 km sites a circle', () => {
  assert.ok(Object.keys(index).length >= 26);
  for (const [id, e] of Object.entries(index)) {
    const d = load(id);
    for (const f of [d.shade.near.file, d.shade.wide.file, ...(e.screen ? [d.screen.screened.file, d.screen.bare.file] : [])]) assert.ok(existsSync(new URL(f, dir)), f);
    assert.equal(e.circle, d.levels.length === 3);
  }
  assert.deepEqual(Object.keys(index).filter(k => index[k].circle).sort(), ['auchtertool-cato', 'larbert']);
  assert.equal(Object.values(index).filter(e => e.screen).length, 9);
});

test('levels meet without a crack, at full detail and thinned', () => {
  const d = load('larbert'), full = d.levels.map(v => ({ v, z: decodeLevel(v, d.gap_dm) }));
  for (const levels of [full, thinLevels(full)]) for (let k = 0; k + 1 < levels.length; k++) {
    const a = levels[k], b = levels[k + 1], n = Math.round(b.v.dx_m / a.v.dx_m);
    const c0 = Math.round((a.v.x0_m - b.v.x0_m) / b.v.dx_m), r0 = Math.round((b.v.y_top_m - a.v.y_top_m) / b.v.dy_m);
    assert.ok(Math.abs(b.v.x0_m + c0 * b.v.dx_m - a.v.x0_m) < 0.05, 'edges on shared lines');
    for (let i = 0; i * n < a.v.w; i++) {
      const p = a.z[i * n], q = b.z[r0 * b.v.w + c0 + i];
      if (Number.isFinite(p) && Number.isFinite(q)) assert.ok(Math.abs(p - q) < 0.11, `level ${k}, column ${i}: ${p} and ${q}`);
    }
  }
});

test('cells with a gap and cells inside the hole are left out', () => {
  const v = level(4, 4, 10, 0, 30), z = new Float32Array(16).fill(5), app = [0, 0, 30, 30], place = (x, y, h) => [x, y, h];
  assert.equal(levelMesh(v, z, { app, place }).indices.length, 9 * 6);
  z[0] = NaN;
  assert.equal(levelMesh(v, z, { app, place }).indices.length, 8 * 6);
  assert.equal(levelMesh(v, z, { app, place, hole: { x0: 10, y0: 10, x1: 20, y1: 20 } }).indices.length, 7 * 6);
  assert.deepEqual(levelRect(v), { x0: 0, y0: 0, x1: 30, y1: 30 });
  assert.equal(levelHeight([{ v, z }], 10, 10), 5);
});

test('Visual screening stands alone, and is kept in the address', () => {
  const views = ['landscape', 'energy', 'detail', 'geology', 'screening'];
  assert.deepEqual([].concat(contextViews('screening', views)), ['screening']);
  assert.deepEqual([].concat(contextViews('landscape,screening', views)), ['screening']);
  assert.equal(parseView('?ctx=screening').ctx, 'screening');
  assert.deepEqual(parseView('?ctx=screening,energy'), {});
  assert.equal(viewSearch('', { ctx: 'screening' }), '?ctx=screening');
});

test('LiDAR is a surface and not a photograph', () => { assert.equal(SURFACES.lidar.label, 'LiDAR'); assert.ok(!isPhoto('lidar')); });
