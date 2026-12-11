import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { ENV_GROUPS, envCaption, envKeyItems, envLayers, envLegend, envLegendHTML } from '../../web/js/scene/env-quality-math.js';
import { modelSizeM, recordCard, recordLayers, recordsCaption } from '../../web/js/scene/record-pins-math.js';
import { usRecords } from '../../web/js/data/sections.js';
import { recordsGeoJSON, recordsManifest } from '../../web/js/export/records.js';

const bundle = id => JSON.parse(gunzipSync(readFileSync(new URL(`../../data/sites/${id}.bundle.json.gz`, import.meta.url))));
const NY = ['cayuga-lansing', 'ilion-remington', 'kenwood-albany', 'lysander', 'tonawanda-coke'];

test('every environmental quality record, line and area lies inside the model', () => {
  for (const id of NY) {
    const b = bundle(id), [W, H] = modelSizeM(b.bbox);
    assert.ok(b.environment.records.length, id);
    const inside = (x, y) => x >= -0.2 && y >= -0.2 && x <= W + 0.2 && y <= H + 0.2;
    for (const r of b.environment.records) {
      assert.ok(r.in_bbox && inside(...r.app), `${id} ${r.kind} ${r.id}`);
      const flat = [...(r.lines || []), ...(r.area || []).flat()];
      for (const f of flat) for (let k = 0; k < f.length; k += 2) assert.ok(inside(f[k], f[k + 1]), `${id} ${r.id}`);
    }
  }
});

test('every record belongs to a known kind, and every layer read is named as a source', () => {
  for (const id of NY) {
    const e = bundle(id).environment, n = envLayers({ environment: e }).reduce((s, L) => s + L.records.length, 0);
    assert.equal(n, e.records.length, id);
    const kinds = new Set(e.sources.map(s => s.kind));
    for (const r of e.records) assert.ok(kinds.has(r.kind), `${id} ${r.kind}`);
    assert.match(e.portal, /gisservices\.dec\.ny\.gov/);
  }
});

test('no owner, operator, contact or phone details are carried', () => {
  for (const id of NY) {
    const s = JSON.stringify(bundle(id).environment.records);
    assert.doesNotMatch(s, /OWNER|OPERNAME|\bPHONE|\(\d{3}\) \d{3}-\d{4}|STANKOWSKI|MOSHER|SILVAROLE/i, id);
  }
});

test('letters within a group are distinct', () => {
  for (const G of ENV_GROUPS) { const l = Object.values(G.kinds).map(k => k.letter); assert.equal(new Set(l).size, l.length, G.id); }
});

test('the legend lists only groups shown and kinds on the model', () => {
  const layers = recordLayers(bundle('lysander'));
  assert.deepEqual(envLegend(layers, new Set()), []);
  const leg = envLegend(layers, new Set(['env-water', 'env-air']));
  assert.deepEqual(leg.map(g => g.id), ['env-water']);
  assert.deepEqual(leg[0].rows.map(r => r.text).sort(), ['Assessed water body: Needs Verification', 'Assessed water body: Unassessed']);
  assert.equal(envKeyItems(leg).length, 2);
  for (const id of NY) {
    const L = recordLayers(bundle(id)).filter(x => x.env), all = envLegend(L, new Set(L.map(x => x.id)));
    assert.equal(all.flatMap(g => g.rows).reduce((s, r) => s + r.n, 0), L.reduce((s, x) => s + x.records.length, 0), id);
    assert.doesNotMatch(envLegendHTML(all), /undefined|NaN/);
  }
});

test('the Data notes line names the source, date and limits, only while shown', () => {
  const b = bundle('kenwood-albany'), layers = recordLayers(b);
  assert.equal(envCaption(layers, new Set(['tri'])), null);
  const c = recordsCaption(layers, new Set(['env-air']));
  assert.match(c, /^Environmental quality \(REGULATORY\): air \(4\)/);
  assert.match(c, /DECinfo Locator .*Air Permits Title V.*retrieved \d{4}-\d\d-\d\d.*inside the model area.*not a measurement/);
  assert.doesNotMatch(c, /Petroleum/);
  assert.match(recordsCaption(layers, new Set(['tri', 'env-air'])), /^Pins: .*Environmental quality/);
});

test('cards escape text; downloads and the offline viewer carry the layers', () => {
  const b = bundle('kenwood-albany'), layers = recordLayers(b), L = layers.find(x => x.id === 'env-storage');
  assert.match(recordCard(L, { ...L.records[0], name: '<b>x</b>' }), /&lt;b&gt;x/);
  assert.equal(recordLayers(usRecords(b)).length, layers.length);
  const gj = recordsGeoJSON(layers, b);
  const n = b.environment.records.filter(r => r.lines || r.area).length;
  assert.equal(gj.features.filter(f => f.properties.clipped_to_model && f.properties.layer.startsWith('env-')).length, n);
  const m = recordsManifest(layers, { shown: new Set() }).layers['env-storage'];
  assert.ok(m.sources.every(s => ['petroleum', 'chemical', 'major_oil'].includes(s.kind)) && m.licence);
});
