// Building heights: the same rule and wording as the Python tier, and heights
// read back from the finished mesh (GIS quality brief, Stage 2).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { chooseHeight, decodeHeights, heightsText } from '../../web/js/geom/building-height.js';
import { parseOSM } from '../../web/js/data/overpass.js';

const F = JSON.parse(readFileSync(new URL('../../pipeline/tests/fixtures/building_heights.json', import.meta.url)));

test('the order of sources is the Python tier\'s', () => {
  for (const c of F.choose) assert.deepEqual(chooseHeight(c.tags, c.measured), { h: c.h, source: c.source }, c.why);
});
test('the wording is the Python tier\'s', () => {
  for (const c of F.text) assert.equal(heightsText(c.counts, c.years, c.raised), c.text);
});

const way = (id, lon, lat, tags = {}) => ({ type: 'way', id, tags: { building: 'yes', ...tags }, geometry: [[0, 0], [3e-4, 0], [3e-4, 2e-4], [0, 2e-4], [0, 0]].map(([x, y]) => ({ lon: lon + x, lat: lat + y })) });
const section = { fields: ['p90_dm', 'med_dm', 'cells', 'programme', 'check'], checks: ['', 'no roof found'], programmes: [{ id: 'phase-5', years: '2020-2021' }],
  rows: { w1: [40, 38, 200, 0, 0], w2: [80, 75, 200, 0, 0], w3: [200, 190, 200, 0, 0], w4: [3, 1, 200, 0, 1] } };

test('measurements reach their building by id, apart from its tags', () => {
  const osm = parseOSM({ elements: [way(1, -3, 56), way(9, -3.001, 56, { height: '7' })] }, { heights: decodeHeights(section) });
  assert.equal(osm.buildings[0].osm, 'w1'); assert.equal(osm.buildings[0].measured.p90, 4); assert.equal(osm.buildings[0].tags.height, undefined);
  assert.equal(osm.buildings[1].measured, null); assert.equal(osm.buildings[1].tags.height, '7');
});

test('blocks of 4, 8 and 20 m stand 4, 8 and 20 m tall, and nothing raises a low one', async () => {
  const { buildingBlock, MM } = await import('../../web/js/geom/model.js');
  assert.equal(MM.buildingMin, undefined);
  const k = 150 / 3200, ring = [[10, 10], [12, 10], [12, 12], [10, 12]], top = m => { let z = -Infinity; for (let i = 2; i < m.positions.length; i += 3) z = Math.max(z, m.positions[i]); return z; };
  const block = (p90, o) => buildingBlock({ rings: [ring], tags: {}, measured: { p90, med: p90, check: null } }, () => 7, k, o);
  for (const h of [2.1, 4, 8, 20]) assert.ok(Math.abs((top(block(h).mesh) - 7) / k - h) < 1e-3, `${h} m`);
  assert.ok(Math.abs((top(block(2.1, { buildingMinM: 4 }).mesh) - 7) / k - 4) < 1e-3);      // only when asked for
  assert.equal(block(8).source, 'lidar');
});

test('a ridge behind a taller block is hidden, and one above or in front of it is not', async () => {
  const { blockTops, behindBlock } = await import('../../web/js/scene/eyelevel-math.js');
  const tops = blockTops([0, 0, 2], [{ rings: [[[-10, 50], [10, 50], [10, 60], [-10, 60]]], top: 12 }], 3600);
  assert.equal(tops[0].length, 2);                                   // north: the near and far walls
  assert.ok(behindBlock(tops[0], [200, 0.1]) && !behindBlock(tops[0], [200, 0.25]) && !behindBlock(tops[0], [30, 0.1]));
  assert.equal(tops[900].length + tops[1800].length + tops[2700].length, 0);
});
