// Buildings mapped as relations, and much taller parts (geom/building-height.js).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { buildingPolygons, parseOSM } from '../../web/js/data/overpass.js';

const { cases } = JSON.parse(readFileSync(new URL('../../pipeline/tests/fixtures/building_relations.json', import.meta.url)));
for (const c of cases) test(c.why, () => {
  assert.deepEqual(buildingPolygons(c.relation, new Set(c.drawn)).map(p => p.map(r => r.length)), c.points);
});

test('a relation is one building with its courtyard, and not a second time', () => {
  const osm = parseOSM({ elements: [cases[0].relation, cases[0].relation, { type: 'relation', id: 9, tags: { building: 'yes' } }] });
  assert.equal(osm.buildings.length, 1);
  assert.equal(osm.buildings[0].osm, 'r1');
  assert.equal(osm.buildings[0].geometry.coordinates.length, 2);
});

test('a much taller part is a second block with the same id', () => {
  const heights = new Map([['r1', { p90: 10, med: 10, n: 400, check: 'part much taller', parts: [{ p90: 30, ring: [[1, 1], [3, 1], [3, 3], [1, 1]] }] }]]);
  const [a, b, ...more] = parseOSM({ elements: [cases[0].relation] }, { heights }).buildings;
  assert.equal(more.length, 0);
  assert.deepEqual([a.part, b.part, b.osm, b.measured.p90, b.measured.parts], [undefined, true, 'r1', 30, null]);
});
