// Eye-level maths (brief, stage 1), on the fixture shared with pipeline/tests/test_eyelevel.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as em from '../../web/js/scene/eyelevel-math.js';

const F = JSON.parse(readFileSync(new URL('../../pipeline/tests/fixtures/eyelevel_cases.json', import.meta.url)));
const near = (a, b, tol = 1e-6, msg) => assert.ok(Math.abs(a - b) <= tol, `${msg || ''} ${a} vs ${b}`);

test('field of view: 50 mm on full frame is 39.6 degrees', () => {
  for (const c of F.hfov) near(em.hfovFromLens(c.focal_mm, c.sensor_mm), c.hfov, c.tol);
  near(em.vfovFromHfov(F.vfov.hfov, F.vfov.aspect), F.vfov.vfov, F.vfov.tol);
});
test('curvature drop at 1, 5 and 10 km', () => { for (const c of F.drop) near(em.curvatureDrop(c.d), c.drop, c.tol); });
test('camera placement on a slope', () => {
  const s = F.slope, g = (x, y) => ({ z: s.a + s.bx * x + s.by * y, source: 'test' });
  for (const c of s.cases) { const p = em.placeCamera(c, g); near(p.ground, c.ground); near(p.z, c.z); assert.equal(p.source, 'test'); }
  assert.throws(() => em.placeCamera({ x: 0, y: 0 }, () => null));
});
test('lens height outside 1.5-1.65 m needs a reason', () => {
  for (const c of F.lens_ok) assert.equal(em.checkLens(c.h, c.reason), c.h);
  for (const c of F.lens_errors) assert.throws(() => em.checkLens(c.h, c.reason));
});
test('distance to the red line', () => {
  for (const c of F.red_line.cases) {
    const d = em.distanceToPolygons(c.x, c.y, F.red_line.polys);
    near(d.distance, c.distance); near(d.at[0], c.at[0]); near(d.at[1], c.at[1]); assert.equal(d.inside, c.inside);
  }
  assert.equal(em.distanceToPolygons(0, 0, []), null);
});
test('visibility over a ridge: hidden, part hidden, visible', () => {
  const r = F.ridge, pts = r.heights.map(z => ({ x: 0, y: r.target_y, z }));
  for (const c of r.cases) {
    const v = em.visibility(r.eye, pts, (x, y) => (y >= r.y0 && y <= r.y1 ? c.ridge : 0));
    near(v.fraction, c.fraction); assert.equal(v.highest?.z ?? null, c.highest);
  }
});
test('sun position', () => {
  for (const c of F.sun) { const s = em.sunPosition(...c.date, c.utc_hours, c.lat, c.lon); near(s.altitude, c.altitude, c.tol, c.note); near(s.azimuth, c.azimuth, c.tol * 2, c.note); }
});
test('local clock time to UTC, with summer time', () => {
  assert.equal(em.localToUTC('2026-12-20T12:00', 'GB-SCT').hours, 12);
  assert.equal(em.localToUTC('2026-06-20T12:00', 'GB-SCT').hours, 11);
  assert.equal(em.localToUTC('2026-12-20T12:00', 'US-NY').hours, 17);
  assert.equal(em.localToUTC('2026-02-30T12:00', 'GB-SCT'), null);
});
test('grid references: OS letters both ways, and UTM', () => {
  assert.equal(em.gridRef(27700, 321400, 692100), 'NT 21400 92100');
  assert.equal(em.gridRef(27700, 321460, 692180, { round: true }), 'NT 214 921');
  assert.equal(em.gridRef(27700, 216600, 771200), 'NN 16600 71200');       // Ben Nevis
  assert.deepEqual(em.parseGridRef('NT 2140 9210', 27700), [321400, 692100]);
  assert.deepEqual(em.parseGridRef('NN166712', 27700), [216600, 771200]);
  assert.deepEqual(em.parseGridRef('321400, 692100', 27700), [321400, 692100]);
  assert.deepEqual(em.parseGridRef('UTM zone 18N, 370123 E 4718456 N', 26918), [370123, 4718456]);
  assert.equal(em.parseGridRef('somewhere', 27700), null);
});
test('projection: planar edges, cylinder edges and tilt', () => {
  const v = { x: 0, y: 0, z: 0, dir: 90, tilt: 0, proj: 'planar', hfov: 39.6 }, W = 1500, H = 1000;
  let p = em.projector(v, W, H)(100, 0, 0); near(p.x, 750); near(p.y, 500, 0.02);
  const a = 19.8 * Math.PI / 180;
  p = em.projector(v, W, H)(100 * Math.cos(a), -100 * Math.sin(a), 0); near(p.x, 1500, 1e-6);          // right of east is south
  p = em.projector({ ...v, tilt: 5 }, W, H)(100, 0, 100 * Math.tan(5 * Math.PI / 180)); near(p.y, 500, 0.1);
  const c = { ...v, proj: 'cyl', hfov: 90 };
  p = em.projector(c, 1800, 500)(100, -100, 0); near(p.x, 1800, 1e-6);
  p = em.projector({ ...c, tilt: 5 }, 1800, 500)(100, 0, 100 * Math.tan(5 * Math.PI / 180)); near(p.y, 250, 0.1);
});
test('the 100 % frame is 390 x 260 mm at about 542 mm', () => {
  near(em.widthAt100(em.PLANAR), 390, 1e-9); near(em.SHEET.viewMm, 541.7, 0.3);
  near(em.widthAt100({ proj: 'cyl', hfov: 90 }), 850.9, 0.5);
  near(em.widthAt100({ proj: 'cyl', hfov: 90 }) * em.pictureAspect({ proj: 'cyl', hfov: 90 }), 260, 0.1);
});
test('ridges: a hill in front of a plain, and an open edge', () => {
  const hill = (x, y) => (Math.hypot(x, y) > 480 && Math.hypot(x, y) < 520 ? 20 : 0);
  const [r] = em.ridges([0, 0, 1.6], hill, () => 3000, { from: 0, to: 1, stepDeg: 1 });
  assert.equal(r.edge, false); assert.ok(r.sky[0] > 470 && r.sky[0] < 525);
  const [flat] = em.ridges([0, 0, 1.6], () => 0, () => 3000, { from: 0, to: 1, stepDeg: 1 });
  assert.equal(flat.edge, true);
});
test("the proposal's own solids hide what is behind them", () => {
  const items = [{ name: 'a', polys: [[[[-20, 100], [20, 100], [20, 140], [-20, 140]]]], level: 0, top: 20 }].map(i => ({ ...i, polys: i.polys[0].map(r => [r]) }));
  assert.equal(em.hiddenByItems([0, 0, 1.6], [0, 200, 5], items), true);
  assert.equal(em.hiddenByItems([0, 0, 1.6], [0, 200, 60], items), false);
  assert.equal(em.hiddenByItems([0, 0, 1.6], [0, 100, 5], items), false);
  assert.equal(em.hiddenByItems([0, 0, 1.6], [0, 140, 5], items), true);
  assert.ok(em.proposalPoints(items).every(p => p.above >= 0 && p.above <= 20));
});
