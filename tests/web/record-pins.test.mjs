import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { ENV_GROUPS } from '../../web/js/scene/env-quality-math.js';
import { RECORD_LAYERS, SHAPES, recordCard, recordLayers, recordsCaption, remediationBoundaries } from '../../web/js/scene/record-pins-math.js';

const dir = new URL('../../data/sites/', import.meta.url);
const idx = JSON.parse(readFileSync(new URL('index.json', dir)));
const bundle = id => JSON.parse(gunzipSync(readFileSync(new URL(`${id}.bundle.json.gz`, dir))));
const us = idx.sites.filter(s => s.region === 'US-NY').map(s => s.id);

test('each layer keeps its own evidence class, and each class its own head shape', () => {
  const ev = { tri: 'REPORTED', nei: 'INVENTORY', eia860: 'REPORTED', remediation: 'REGULATORY', wells: 'REGULATORY', orphaned: 'REGULATORY', mines: 'REGULATORY' };
  for (const L of RECORD_LAYERS) assert.equal(L.evidence, ev[L.id], L.id);
  assert.equal(new Set(Object.values(SHAPES)).size, 3);
  assert.equal(new Set(RECORD_LAYERS.map(L => L.colour)).size, RECORD_LAYERS.length);
});

test('Scottish bundles have no record layers (their pollution pins are unchanged)', () => {
  for (const s of idx.sites.filter(s => !s.region).slice(0, 5)) assert.deepEqual(recordLayers(bundle(s.id)), [], s.id);
});

test('every New York bundle gives drawable layers, cards and a caption', () => {
  for (const id of us) {
    const b = bundle(id), layers = recordLayers(b);
    for (const L of layers) {
      for (const r of L.records) {
        assert.ok(r.app.length === 2 && (r.in_bbox || r.bearing_deg != null), `${id} ${L.id}`);
        const html = recordCard(L, r);
        assert.match(html, new RegExp(L.evidence));
        assert.doesNotMatch(html, /undefined|NaN/, `${id} ${L.id}`);
      }
    }
    const cap = recordsCaption(layers, new Set(layers.map(L => L.id)));
    if (layers.length) assert.match(cap, /^Pins: /);
    for (const bd of remediationBoundaries(b)) assert.ok(bd.rings.every(r => r.length >= 6 && r.length % 2 === 0), id);
  }
});

test('Tonawanda carries the DEC records baked on 3 Dec 2026', () => {
  const layers = recordLayers(bundle('tonawanda-coke'));
  assert.deepEqual(layers.map(L => L.id), ['tri', 'nei', 'eia860', 'remediation', 'wells', 'orphaned', 'mines', ...ENV_GROUPS.map(G => G.id)]);
  assert.ok(remediationBoundaries(bundle('tonawanda-coke')).length > 0);
});

test('no caption while no layer is shown; cards escape record text', () => {
  const L = { ...RECORD_LAYERS[3], section: {}, records: [] };
  assert.equal(recordsCaption([L], new Set()), null);
  const html = recordCard(L, { name: '<b>x</b>', program_name: 'p', program_number: '1', app: [0, 0], in_bbox: true });
  assert.ok(!html.includes('<b>x</b>') && html.includes('&lt;b&gt;x&lt;/b&gt;'));
});

test('a bearing computed from position matches the providers\' (TRI records carry both)', async () => {
  const { modelSizeM, bearingFromCentre } = await import('../../web/js/scene/record-pins-math.js');
  const b = bundle('tonawanda-coke'), [W, H] = modelSizeM(b.bbox);
  for (const f of b.pollution.tri.facilities) assert.ok(Math.abs(bearingFromCentre(f.app, W, H) - f.bearing_deg) < 0.5, f.name);
});
