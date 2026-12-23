// The woodland layer: the same cells are kept as in the Python tier.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { decodeWoodland, printable, woodlandText } from '../../web/js/geom/woodland.js';
import { printObjects } from '../../web/js/geom/model.js';

const cases = JSON.parse(fs.readFileSync(new URL('../../pipeline/tests/fixtures/woodland.json', import.meta.url)));
for (const c of cases) test(`kept for print: ${c.name}`, () => {
  const r = printable({ z: Float64Array.from(c.z_dm, v => v / 10), w: c.w, h: c.h, cell_m: 8 }, c.mm_per_m);
  assert.equal([...r.mask].join(''), c.mask); assert.deepEqual(r.facts, c.facts);
});
test('decoding and wording', () => {
  assert.equal(decodeWoodland(null), null);
  assert.deepEqual([...decodeWoodland({ w: 2, h: 1, step_m: 0.2, data: btoa(String.fromCharCode(0, 60)) }).z], [0, 12]);
  assert.equal(woodlandText({ printed_ha: 44.3, dropped_ha: 8.6 }, ['2020-2021'], 0), 'Woodland: 44.3 ha of tree canopy at its average height, from LiDAR surveyed 2020–2021; 8.6 ha too small to print is left out');
});
test('woodland takes the land\'s filament unless the set has one for it', () => {
  const tri = { positions: new Float32Array([0, 0, 0, 1, 0, 0, 0, 1, 0]), indices: new Uint32Array([0, 1, 2]) }, model = { layers: { terrain: tri, woodland: tri } };
  const set = id => JSON.parse(fs.readFileSync(new URL(`../../data/presets/${id}.json`, import.meta.url)));
  const n = (id, name, m = model) => printObjects(m, set(id)).find(o => o.name === name).mesh.indices.length;
  assert.equal(n('power-and-place', 'Land'), 3); assert.equal(n('woodland', 'Land'), 3);
  assert.equal(set('woodland').objects.find(o => o.name === 'Woodland').colour, '#4F7A3A'); assert.equal(n('woodland', 'Woodland'), 3);
  assert.equal(n('power-and-place', 'Land', { layers: { terrain: tri } }), 3);
});
