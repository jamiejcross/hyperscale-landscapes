import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { ENV_GROUPS } from '../../web/js/scene/env-quality-math.js';
import { recordLayers } from '../../web/js/scene/record-pins-math.js';
import { recordsCSV, recordsGeoJSON, recordsManifest } from '../../web/js/export/records.js';
import { screenSections, usRecords } from '../../web/js/data/sections.js';

const bundle = id => JSON.parse(gunzipSync(readFileSync(new URL(`../../data/sites/${id}.bundle.json.gz`, import.meta.url))));
const b = bundle('tonawanda-coke'), layers = recordLayers(b);

test('the CSV has one evidence class per row and every layer', () => {
  const lines = recordsCSV(layers).trim().split('\n');
  assert.equal(lines[0].split(',')[0], 'layer');
  const rows = lines.slice(1).map(l => l.split(',').slice(0, 2));
  const ev = { tri: 'REPORTED', nei: 'INVENTORY', eia860: 'REPORTED', remediation: 'REGULATORY', wells: 'REGULATORY', orphaned: 'REGULATORY', mines: 'REGULATORY', ...Object.fromEntries(ENV_GROUPS.map(G => [G.id, 'REGULATORY'])) };
  for (const [layer, evidence] of rows) assert.equal(evidence, ev[layer], layer);
  assert.deepEqual([...new Set(rows.map(r => r[0]))], layers.map(L => L.id));
  assert.doesNotMatch(recordsCSV(layers), /undefined|NaN|\[object/);
});

test('the GeoJSON has a point per record and closed DEC boundaries, labelled as not application boundaries', () => {
  const gj = recordsGeoJSON(layers, b, { name: 'Tonawanda' });
  const pts = gj.features.filter(f => f.geometry.type === 'Point'), polys = gj.features.filter(f => f.properties.layer === 'remediation_boundary');
  assert.equal(pts.length, layers.reduce((n, L) => n + L.records.length, 0));
  assert.ok(pts.every(f => f.properties.evidence && !('app' in f.properties)));
  assert.equal(polys.length, b.regulatory.remediation.boundaries.length);
  for (const f of polys) {
    assert.match(f.properties.note, /not a planning application boundary/);
    for (const ring of f.geometry.coordinates.flat()) {
      assert.deepEqual(ring[0], ring[ring.length - 1]);
      for (const [lon, lat] of ring) assert.ok(lon >= b.bbox.min_lon - 1e-5 && lon <= b.bbox.max_lon + 1e-5 && lat >= b.bbox.min_lat - 1e-5 && lat <= b.bbox.max_lat + 1e-5);
    }
  }
});

test('the manifest lists every layer with its class, credit and licence', () => {
  const m = recordsManifest(layers, { name: 'Tonawanda', bbox: b.bbox, shown: new Set(['tri']) });
  assert.deepEqual(Object.keys(m.layers), layers.map(L => L.id));
  for (const [id, L] of Object.entries(m.layers)) assert.ok(L.label && L.attribution && L.licence && L.fetched, id);
  assert.equal(m.layers.tri.shown, true); assert.equal(m.layers.nei.shown, false);
});

test('the offline viewer packs the records for New York bundles only', () => {
  assert.ok(screenSections(b).includes('records'));
  assert.deepEqual(recordLayers(usRecords(b)).map(L => L.id), layers.map(L => L.id));
  assert.equal(usRecords(bundle('duns')), null);
  assert.ok(!screenSections(bundle('duns')).includes('records'));
});
