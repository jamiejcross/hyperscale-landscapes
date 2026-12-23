// Separate trees in the eye-level view (GIS quality brief, stage 8).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { parseView, viewSearch } from '../../web/js/urlstate.js';
import { cardCount, decodeBits, decodeTrees, plant, SECTORS } from '../../web/js/scene/eyelevel-trees.js';

const gz = p => JSON.parse(gunzipSync(readFileSync(new URL(`../../${p}`, import.meta.url))));
// A flat 200 m square with 2 m cells: one 12 m tree of 4 m radius at (100, 150), and a 1.5 m hedge cell.
function land({ masked = false, roof = 12 } = {}) {
  const A = { w: 100, h: 100 }, n = 10000, above = new Float32Array(n), low = new Uint8Array(n), m = new Uint8Array(n), at = (x, y) => Math.floor((200 - y) / 2) * 100 + Math.floor(x / 2);
  for (let r = 0; r < 100; r++) for (let c = 0; c < 100; c++) { const d = Math.hypot(c * 2 + 1 - 100, 200 - r * 2 - 1 - 150); if (d < 5) { above[r * 100 + c] = roof; m[r * 100 + c] = masked ? 1 : 0; } }
  above[at(60, 60)] = 1.5; low[at(60, 60)] = 1;
  const f = v => new Float32Array([v]);
  return { A, W: 200, H: 200, above, low, masked: m, kind: new Uint8Array(n).fill(1), dtm: () => 50, trees: { n: 1, x: f(100), y: f(150), h: f(12), r: f(4), base: f(3), type: new Uint8Array(1), assumed: new Uint8Array(1) } };
}
const EYE = [100, 100, 51.6], tops = p => { let z = -1e9; for (let i = 0; i < p.n; i++) if (p.S[4 * i + 2] === 0) z = Math.max(z, p.C[4 * i + 2]); return z; };

test('the same viewpoint always gives the same trees', () => { assert.deepEqual(plant(land(), EYE), plant(land(), EYE)); });
test('leaves stay inside the measured crown, and above its base', () => {
  const { cards } = plant(land(), EYE); let k = 0;
  for (let i = 0; i < cards.n; i++) if (cards.S[4 * i + 2] === 0) { k++; assert.ok(Math.hypot(cards.C[4 * i] - 100, cards.C[4 * i + 1] - 150) <= 4.01); assert.ok(cards.C[4 * i + 2] > 53 && cards.C[4 * i + 2] < 62); }
  assert.equal(k, cardCount(50, 4, 9));
});
test('no leaf is drawn above the surveyed height at its own spot', () => { assert.ok(tops(plant(land(), EYE).cards) > 60); assert.ok(tops(plant(land({ roof: 8 }), EYE).cards) <= 58); });
test('a tree inside a proposed footprint goes with the proposal, and only then', () => {
  const on = plant(land({ masked: true }), EYE), off = plant(land({ masked: true }), EYE, { proposal: false });
  assert.deepEqual([on.trees, on.hidden, off.trees, off.hidden], [0, 1, 1, 0]);
});
test('4 m round the lens is clear', () => {
  const { cards, wood } = plant(land(), [100, 148, 51.6]); for (let i = 0; i < cards.n; i++) assert.ok(Math.hypot(cards.C[4 * i] - 100, cards.C[4 * i + 1] - 148) >= 3.999); assert.equal(wood.n, 0);
});
test('the number of leaves falls smoothly with distance and never to none', () => {
  for (let d = 1, was = Infinity; d < 6000; d *= 1.1) { const n = cardCount(d, 4.5, 9); assert.ok(n <= was && n >= 5); was = n; }
});
test('every card is in one sector, so nothing is drawn twice or left out', () => {
  const { cards, wood } = plant(land(), EYE); for (const p of [cards, wood]) { assert.equal(p.first.length, SECTORS + 2); assert.equal(p.first[SECTORS + 1], p.n); assert.equal(p.C?.length ?? p.A.length, 4 * p.n); }
});
test('bare branches: more wood on a broadleaf, the same leaf positions', () => { const a = plant(land(), EYE), b = plant(land(), EYE, { bare: true }); assert.ok(b.wood.n > a.wood.n); assert.deepEqual(a.cards.C, b.cards.C); });
test('the baked trees decode to believable values and match the surface grid', () => {
  for (const id of ['larbert', 'auchtertool-cato']) {
    const doc = gz(`data/sites/${id}.eyelevel.json.gz`), t = decodeTrees(doc.trees), low = decodeBits(doc.trees.low); assert.equal(t.n, gz(`data/sites/${id}.bundle.json.gz`).eyelevel.trees);
    assert.equal(low.length, doc.trees.low.w * doc.trees.low.h); assert.equal(t.assumed.reduce((a, b) => a + b, 0), doc.trees.crown_base.assumed);
    for (let i = 0; i < t.n; i++) assert.ok(t.h[i] > 1 && t.h[i] < 45.1 && t.r[i] >= 1 && t.r[i] <= 9 && t.base[i] <= 0.42 * t.h[i] + 0.11 && t.type[i] < 5, `${id} ${i}`);
  }
});
test('the tree settings are kept in the link; the usual ones are left out', () => {
  const v = { E: 1, N: 2, h: 1.6, dir: 3, tilt: 0, proj: 'planar', hfov: 39.6, surf: 'dsm', avr: 1, t: '2026-12-21T12:00' };
  assert.deepEqual(parseView(viewSearch('', { eye: { ...v, veg: 'surface', leaf: 'bare' } })).eye, { ...v, veg: 'surface', leaf: 'bare' });
  assert.deepEqual(parseView(viewSearch('', { eye: { ...v, veg: 'trees', leaf: 'in' } })).eye, v);
});
