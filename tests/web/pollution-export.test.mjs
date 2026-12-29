// Pollution brief, Stage 4: the legend groups, the caption field, the
// manifest and the CSV, all generated from the bundles.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import zlib from 'node:zlib';
import { mapKeyItems, POLLUTION_GROUPS, WATER_GROUPS, MARKS } from '../../web/js/scene/legend.js';
import { captionLines } from '../../web/js/scene/caption.js';
import { pollutionCSV, pollutionManifest, CSV_COLUMNS } from '../../web/js/export/pollution.js';
import { MODULES } from '../../web/js/export/viewer.js';

const sites = new URL('../../data/sites/', import.meta.url);
const bundle = id => JSON.parse(zlib.gunzipSync(fs.readFileSync(new URL(`${id}.bundle.json.gz`, sites))));
const shared = JSON.parse(fs.readFileSync(new URL('../../data/naei_breaks.json', import.meta.url)));
function fakeLi(text, dataset, inputData) {
  const input = { checked: true, dataset: inputData };
  return { dataset, querySelector: s => (s.startsWith('label.check input') ? input : s === 'label.check' ? { textContent: text } : null) };
}
// A CSV parser good enough for RFC 4180 output.
function parseCSV(t) {
  const rows = []; let row = [], f = '', q = false;
  for (let i = 0; i < t.length; i++) {
    const c = t[i];
    if (q) { if (c === '"' && t[i + 1] === '"') { f += '"'; i++; } else if (c === '"') q = false; else f += c; }
    else if (c === '"') q = true; else if (c === ',') { row.push(f); f = ''; }
    else if (c === '\r') {} else if (c === '\n') { row.push(f); rows.push(row); row = []; f = ''; } else f += c;
  }
  return rows;
}

test('the map key groups pollution marks REPORTED, MODELLED, ASSUMED, SCHEMATIC, after the water groups', () => {
  const list = { querySelectorAll: () => [
    fakeLi('Reported industrial releases (SPRI) (7)', { media: '["Air","Water"]', sites: '7', regulated: '1', edge: '1', sel: 'SPRI 2025', assumed: 'log scale', join: 'by name' }, { pollution: 'spri' }),
    fakeLi('Modelled emissions (NAEI, 1 km)', { legend: JSON.stringify([{ colour: '#ffffd4', text: 'up to 0.2 t/km²/yr (MODELLED)' }]), unit: 'NOx', caveat: 'not measured', assumed: 'quantiles' }, { pollution: 'naei' }),
    fakeLi('Water supply catchments (1)', { assumed: 'simplified 4 m' }, { water: 'supply' }),
  ] };
  const items = mapKeyItems(list);
  const heads = items.filter(i => i.head).map(i => i.head);
  assert.deepEqual(heads, ['On the map', WATER_GROUPS[0][1], WATER_GROUPS[2][1], ...POLLUTION_GROUPS.map(g => g[1])]);
  const at = h => items.findIndex(i => i.head === h);
  const [r, m, a, s] = POLLUTION_GROUPS.map(g => at(g[1]));
  const rep = items.slice(r + 1, m);
  assert.deepEqual(rep.filter(i => i.mark).map(i => i.mark), ['pin:Air', 'pin:Water', 'pinNone', 'pinPale']);
  assert.ok(items.slice(m + 1, a).some(i => i.swatch === '#ffffd4'));
  assert.deepEqual(items.slice(a + 1, s).map(i => i.note), ['log scale', 'by name', 'quantiles']);
  assert.ok(items.slice(s + 1).some(i => i.mark === 'pinEdge'));
  for (const it of items) if (it.mark) assert.ok(MARKS[it.mark], `mark ${it.mark} is drawable`);
  // nothing ticked: no pollution headings
  assert.ok(!mapKeyItems({ querySelectorAll: () => [] }).some(i => i.head?.startsWith('Pollution')));
});

test('the pollution caption line rides with the image caption, apart from the red line', () => {
  const c = captionLines({ name: 'X', exaggeration: 'x2', sources: 'A', legend: 'Red line: council.', pollution: 'SPRI releases, 2025 (REPORTED…). Licence to verify.' });
  assert.equal(c.legend, 'Red line: council.'); assert.match(c.pollution, /Licence to verify/);
  assert.ok(!('pollution' in captionLines({ name: 'X', exaggeration: 'x2', sources: 'A' })));
});

test('manifest for Larbert: from the bundle, SPRI and NAEI kept apart, licences confirmed', () => {
  const b = bundle('larbert'), p = b.pollution;
  const m = pollutionManifest(p, { name: 'Larbert', bbox: b.bbox, shown: { spri: true, naei: true }, naeiView: { code: 'nox', mode: 'sites', opacity: 0.7 }, shared });
  assert.equal(m.schema, 'hyperscale-landscapes/pollution-manifest@1');
  assert.equal(m.layers.spri.label, 'REPORTED'); assert.equal(m.layers.naei.label, 'MODELLED');
  assert.equal(m.layers.spri.sites, p.spri.sites.length);
  assert.deepEqual(m.layers.spri.files, p.spri.files);
  assert.ok(Object.values(m.layers.spri.files).every(f => /^[0-9a-f]{64}$/.test(f.sha256)));
  assert.equal(m.layers.spri.assumed.buffer_m, 2000);
  assert.deepEqual(m.layers.naei.pollutants.nox.class_breaks, shared.pollutants.nox.breaks);
  assert.match(m.layers.naei.pollutants.nox.file.sha256, /^[0-9a-f]{64}$/);
  assert.match(m.layers.spri.licence_status, /^confirmed by JC/); assert.match(m.layers.naei.licence_status, /^confirmed by JC/);
  assert.deepEqual(Object.keys(m.label_groups), ['REPORTED', 'MODELLED', 'ASSUMED', 'SCHEMATIC']);
});

test('CSV for Irvine: one row per release, permit and cell, with provenance; quoting survives commas', () => {
  const p = bundle('irvine-i3').pollution, rows = parseCSV(pollutionCSV(p));
  assert.deepEqual(rows[0], CSV_COLUMNS);
  const col = k => CSV_COLUMNS.indexOf(k), body = rows.slice(1);
  assert.ok(body.every(r => r.length === CSV_COLUMNS.length));
  const rel = body.filter(r => r[col('record')] === 'spri_release'), cells = body.filter(r => r[col('record')] === 'naei_cell');
  assert.equal(rel.length, p.spri.sites.reduce((t, s) => t + s.releases.length, 0));
  assert.equal(body.filter(r => r[col('record')] === 'permit_no_spri_return').length, p.spri.regulated_no_spri.length);
  assert.equal(cells.length, Object.values(p.naei.pollutants).reduce((t, x) => t + x.grid.w * x.grid.h, 0));
  assert.ok(rel.every(r => r[col('label')] === 'REPORTED' && /^https:/.test(r[col('source')]) && r[col('source_sha256')].length === 64));
  assert.ok(cells.every(r => r[col('label')] === 'MODELLED' && r[col('measurement')] === 'modelled estimate'));
  assert.ok(rel.some(r => r[col('activity')].includes(',')), 'a comma in a field is quoted, not split');
  const nox = cells.find(r => r[col('pollutant')] === 'NOx');
  const g = p.naei.pollutants.nox.grid;
  assert.equal(+nox[col('bng_e')], g.origin_bng[0] + 500); assert.equal(+nox[col('bng_n')], g.origin_bng[1] - 500);
});

test('the offline viewer packs the pollution modules', () => {
  for (const k of ['hl/pollution-pins', 'hl/pollution-pins-math', 'hl/emissions-drape', 'hl/emissions-drape-math']) assert.ok(MODULES[k], k);
});
