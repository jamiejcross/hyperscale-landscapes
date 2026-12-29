// Water layers, Stage 4: grouped legend, caption separation, the GeoJSON and
// manifest downloads, and the offline viewer's packing.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import zlib from 'node:zlib';
import { appToLonLat, cellRects, waterGeoJSON, waterManifest } from '../../web/js/export/water.js';
import { mapKeyItems, WATER_GROUPS } from '../../web/js/scene/legend.js';
import { captionLines } from '../../web/js/scene/caption.js';
import { MODULES } from '../../web/js/export/viewer.js';
import { decodeGrid, bandShares } from '../../web/js/scene/surface-water-math.js';

const sites = new URL('../../data/sites/', import.meta.url);
const bundle = id => JSON.parse(zlib.gunzipSync(fs.readFileSync(new URL(`${id}.bundle.json.gz`, sites))));
const allBundles = () => fs.readdirSync(sites).filter(n => n.endsWith('.bundle.json.gz')).map(f => [f, JSON.parse(zlib.gunzipSync(fs.readFileSync(new URL(f, sites))))]);

// A minimal stand-in for a layer-list <li>.
function fakeLi(text, dataset, inputData) {
  const input = { checked: true, dataset: inputData };
  return { dataset, querySelector: s => (s.startsWith('label.check input') ? input : s === 'label.check' ? { textContent: text } : null) };
}

test('the map key groups the water marks as DATA, MODELLED, ASSUMED, SCHEMATIC, in that order', () => {
  const list = { querySelectorAll: () => [
    fakeLi('Surface-water flood extent (SEPA)', { legend: JSON.stringify([{ colour: '#2171b5', text: 'High likelihood' }, { outline: true, text: 'CC' }]), assumed: 'grid 4 m' }, { water: 'runoff' }),
    fakeLi('Water supply catchments (1)', { arrows: '1', assumed: 'simplified 4 m' }, { water: 'supply' }),
  ] };
  const items = mapKeyItems(list, { context: 'landscape,energy' });
  assert.ok(items.at(-1).mark === 'edgeArrow', 'context rows do not fall under a water heading');
  const heads = items.filter(i => i.head).map(i => i.head);
  assert.deepEqual(heads, ['On the map', ...WATER_GROUPS.map(g => g[1])]);
  const at = h => items.findIndex(i => i.head === h);
  const [d, m, a, s] = WATER_GROUPS.map(g => at(g[1]));
  assert.equal(items[d + 1].mark, 'catchment');
  assert.ok(items.slice(m, a).some(i => i.mark === 'ccOutline'));
  assert.deepEqual(items.slice(a + 1, s).map(i => i.note), ['grid 4 m', 'simplified 4 m']);
  assert.equal(items[s + 1].mark, 'edgeArrow');
  // a site in no catchment and no layers on: no water headings at all
  const none = mapKeyItems({ querySelectorAll: () => [fakeLi('Water supply catchments (none here)', {}, { water: 'supply' })] });
  assert.ok(!none.some(i => i.head?.startsWith('Water')));
});

test('the water caption line is kept apart from the red-line legend', () => {
  const c = captionLines({ name: 'X', exaggeration: 'x2', sources: 'A; B', legend: 'Red line: council.', water: 'Water supply catchment (Scottish Water, DATA): WSC1.' });
  assert.equal(c.legend, 'Red line: council.');
  assert.match(c.water, /^Water supply/);
  assert.ok(!('water' in captionLines({ name: 'X', exaggeration: 'x2', sources: 'A' })));
});

test('cell rectangles cover exactly the cells that pass', () => {
  const w = 5, h = 4, cells = new Uint8Array([
    1, 1, 0, 1, 1,
    1, 1, 0, 1, 0,
    0, 1, 1, 1, 0,
    1, 1, 0, 0, 1]);
  const rects = cellRects(cells, w, h, v => v === 1);
  const cover = new Uint8Array(w * h);
  for (const [x0, y0, x1, y1] of rects) for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) cover[y * w + x]++;
  assert.deepEqual([...cover], [...cells]);
  assert.ok(rects.some(r => r[3] - r[1] === 2), 'repeated runs merge down the rows');
});

test('GeoJSON for Duns: catchments land inside the bbox; SEPA bands keep their shares and provenance', () => {
  const b = bundle('duns'), gj = waterGeoJSON(b.water, b.bbox, { name: 'Duns' });
  const { min_lat, max_lat, min_lon, max_lon } = b.bbox, eps = 2e-6;
  const clip = gj.features.find(f => f.properties.part === 'within model');
  for (const [lon, lat] of clip.geometry.coordinates.flat(2)) {
    assert.ok(lon >= min_lon - eps && lon <= max_lon + eps && lat >= min_lat - eps && lat <= max_lat + eps, `${lon},${lat}`);
  }
  assert.equal(clip.properties.plant, 'WSC000035');
  assert.equal(clip.properties.label, 'DATA');
  assert.equal(clip.properties.data_last_edited, b.water.supply_catchments.source.data_last_edited);
  const whole = gj.features.find(f => f.properties.part === 'whole catchment');
  assert.ok(whole.geometry.coordinates.flat(2).some(([lon]) => lon < min_lon), 'the whole catchment reaches beyond the model');
  // band area from rectangles (in cells) matches the decoder's share
  const g = b.water.surface_water.grid, s = bandShares(decodeGrid(g));
  for (const k of ['low', 'medium', 'high', 'medium_cc']) {
    const f = gj.features.find(x => x.properties.band === k);
    assert.equal(f.properties.label, 'MODELLED');
    assert.equal(f.properties.sepa_layer_id, b.water.surface_water.layers[k].id);
    const toCell = appToLonLat(b.bbox);
    const [x1] = toCell(g.dx_m, 0), [x0] = toCell(0, 0);
    const cellLon = x1 - x0, cellLat = g.dy_m / 111320;
    const cells = f.geometry.coordinates.reduce((n, [r]) => n + Math.round((r[1][0] - r[0][0]) / cellLon) * Math.round((r[2][1] - r[1][1]) / cellLat), 0);
    assert.ok(Math.abs(cells / (g.w * g.h) - s[k]) < 2e-4, `${k}: ${cells / (g.w * g.h)} vs ${s[k]}`);
  }
});

test('the manifest is generated from each bundle: SEPA layer ids, Scottish Water layer and date, licence status', () => {
  let n = 0;
  for (const [f, b] of allBundles()) {
    if (!b.water?.supply_catchments) continue;   // Scottish water sections only
    const m = waterManifest(b.water, { name: f, bbox: b.bbox, shown: { runoff: true }, generated: '2026-12-02' });
    assert.equal(m.schema, 'hyperscale-landscapes/water-manifest@1');
    const ws = m.layers.supply_catchments, sw = m.layers.surface_water;
    assert.equal(ws.layer, b.water.supply_catchments.source.layer);
    assert.equal(ws.data_last_edited, b.water.supply_catchments.source.data_last_edited);
    assert.match(ws.licence_status, /^confirmed by JC/);
    assert.equal(ws.shown, false); assert.equal(sw.shown, true);
    for (const [k, L] of Object.entries(b.water.surface_water.layers)) assert.equal(sw.bands[k].sepa_layer_id, L.id, `${f} ${k}`);
    assert.equal(sw.map_version, b.water.surface_water.map_version);
    assert.deepEqual(sw.not_available.quantities, ['depth', 'velocity', 'velocity_direction']);
    assert.equal(!!ws.schematic, b.water.supply_catchments.catchments.some(c => c.extends_beyond));
    n++;
  }
  assert.ok(n >= 20, `only ${n} bundles had water`);
});

test('offline viewer: the water section is packed and the viewer imports only packed modules', () => {
  const read = p => fs.readFileSync(new URL(`../../web/js/${p}`, import.meta.url), 'utf8');
  assert.match(read('export/viewer.js'), /add\('water'/);
  const main = read('viewer/main.js');
  for (const [, k] of main.matchAll(/from '(hl\/[^']+)'/g)) assert.ok(MODULES[k], `${k} is not packed`);
  assert.match(main, /water: waterData/);
});
