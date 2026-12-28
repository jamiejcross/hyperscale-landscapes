import test from 'node:test'; import assert from 'node:assert/strict'; import fs from 'node:fs'; import zlib from 'node:zlib';
import { cellsOf, classOf, drapeClasses, reachesRing, ringAreas, ringLabels, setYear, siteAttribution, siteCaption, siteCard, siteLabels, siteLegend, sitePinLayers, siteRows, siteSections, nearestHTML, km } from '../../web/js/scene/site-layers-math.js';
import { parseView, viewSearch } from '../../web/js/urlstate.js';
import { PANELS } from '../../web/js/scene/site-layers-panels.js';
import { embedImages } from '../../web/js/data/sections.js';
const reg = JSON.parse(fs.readFileSync('data/layers.json', 'utf8')).site_layers;
const bundle = id => JSON.parse(zlib.gunzipSync(fs.readFileSync(`data/sites/${id}.bundle.json.gz`)));
const rowsOf = id => siteRows(siteSections(bundle(id)), reg);

test('older bundles have no site layers and give no rows', () => {
  assert.equal(siteSections({ schema: 'hyperscale-landscapes/site-bundle@8', osm: {}, elevation: {} }), null);
  assert.deepEqual(siteRows(null, reg), []);
});
test('a Scottish and a New York bundle give their own rows only', () => {
  const uk = rowsOf('cockenzie').map(r => r.id), ny = rowsOf('cayuga-lansing').map(r => r.id);
  for (const id of ['nature', 'awi', 'peat', 'heritage']) assert.ok(uk.includes(id) && !ny.includes(id), id);
  for (const id of ['nature-ny', 'wetlands-ny', 'heritage-ny']) assert.ok(ny.includes(id) && !uk.includes(id), id);
});
test('captions say what is absent as well as what is there', () => {
  const rows = rowsOf('cockenzie'), c = siteCaption(rows, new Set(['nature']));
  assert.match(c, /Firth of Forth SSSI/); assert.match(c, /None within 5 km: SAC/);
  assert.equal(siteCaption(rows, new Set()), null);
  assert.match(nearestHTML(rows.find(r => r.id === 'heritage')), /none within 5 km/);
  assert.ok(siteAttribution(rows, new Set(['heritage'])).some(a => /Historic Environment Scotland/.test(a)));
});
test('listed building pins carry their category letter, and cards escape text', () => {
  const row = rowsOf('cockenzie').find(r => r.id === 'heritage'), L = sitePinLayers([row])[0];
  assert.deepEqual([...new Set(L.records.map(r => L.kinds[r.kind].letter))].sort(), ['A', 'B', 'C']);
  assert.ok(siteLegend(row).some(k => k.letter === 'A'));
  assert.doesNotMatch(siteCard(row, { ...row.points[0], name: '<img src=x>' }), /<img/);
});
test('labels are few, and those beyond the model give a distance and bearing', () => {
  for (const id of ['ravenscraig', 'cockenzie']) for (const row of rowsOf(id)) {
    const ls = siteLabels(row); assert.ok(ls.length <= 5);
    for (const l of ls.filter(x => x.app)) assert.match(l.note, /\d (m|km) [NSEW]{1,3}, beyond the model/);
  }
});
test('distances and the layers= link', () => {
  assert.deepEqual([km(420), km(5000), km(2745), km(11800)], ['420 m', '5 km', '2.7 km', '12 km']);
  assert.equal(parseView('?layers=nature,heritage').layers, 'nature,heritage');
  assert.equal(parseView('?layers=<b>').layers, '');
  assert.equal(decodeURIComponent(viewSearch('?site=a', { layers: 'nature,awi' })), '?site=a&layers=nature,awi');
  assert.equal(viewSearch('?site=a&layers=nature', { layers: '' }), '?site=a');
});
test('the queue panel keeps demand and generation apart, and gives no headroom figure', () => {
  const html = PANELS.grid(rowsOf('cayuga-lansing').find(r => r.id === 'grid'));
  assert.match(html, /<td>Demand<\/td><td>3<\/td><td>300 MW/); assert.match(html, /<td>Generation and storage<\/td><td>3<\/td><td>317 MW/);
  assert.doesNotMatch(html, /617/); assert.match(html, /In the queue for this site itself/); assert.match(html, /headroom\) is not shown/);
  assert.match(PANELS.grid(rowsOf('ravenscraig').find(r => r.id === 'grid')), /<td>Demand<\/td><td colspan="3">not listed in these registers/);
  assert.match(PANELS.facilities(rowsOf('killean-cowal').find(r => r.id === 'facilities')), /No data centre is mapped within 25 km/);
});
test('the historic map row names its sheets, and its picture is packed for the offline viewer', async () => {
  const b = bundle('tonawanda-coke'), row = rowsOf('tonawanda-coke').find(r => r.id === 'historic-usgs');
  assert.match(siteLegend(row)[0].text, /Buffalo quadrangle, 1:62,500, 1894, surveyed 1893/); assert.match(siteCaption([row], new Set([row.id])), /surveyed 1893/);
  const asked = [], out = await embedImages(siteSections(b), async u => { asked.push(u); return 'data:x'; });
  assert.deepEqual(asked, ['data/sites/tonawanda-coke.historic.usgs.jpg']); assert.equal(out.historic_maps.drapes.usgs.image.data, 'data:x');
  assert.equal(b.historic_maps.drapes.usgs.image.data, undefined);
});
test('Visibility is one row with both maps, over the model and the detail ring, with its pictures packed for the offline viewer', async () => {
  const b = bundle('larbert'), rows = rowsOf('larbert').filter(r => r.section === 'visibility'), row = rows[0], R = row.data.raster;
  assert.deepEqual(rows.map(r => [r.id, r.name]), [['visibility-screened', 'Visibility'], ['visibility-bare', 'Visibility: bare ground only']]);
  assert.ok(R.app[0] < -2900 && R.app[1] < -2900 && R.app[2] > 2900 && R.app[3] > 2900);
  assert.match(siteCaption(rows, new Set([row.id])), /% of the model \(\d+(\.\d)?% with its surroundings\)/); assert.ok(siteLegend(row).some(k => /not assessed/.test(k.text)));
  const asked = []; await embedImages(siteSections(b), async u => { asked.push(u); return 'data:x'; });
  assert.deepEqual(asked.sort(), ['data/sites/larbert.visibility.bare.png', 'data/sites/larbert.visibility.screened.png']);
});
test('night lights: square cells, one set of values a year, classes and shares for the year shown', () => {
  const note = 'light spreads', d = { unit: 'nW', breaks: [0.5, 1, 2], note, grid: { w: 2, h: 2, x0_m: -50, y_top_m: 100, dx_m: 100, dy_m: 50, years: [2012, 2025], scale: 0.1, values: [[0, 7, null, 30], [7, 7, 7, 7]] } };
  assert.deepEqual([classOf(0, d.breaks), classOf(0.5, d.breaks), classOf(9, d.breaks)], [0, 1, 3]);
  assert.deepEqual(cellsOf(d, 2012).map(k => [k.x, k.y, k.c]), [[-50, 100, 0], [50, 100, 1], [50, 50, 3]]);      // (a missing value is not drawn)
  assert.deepEqual(setYear(d, 2012, 100, 100).classes, [{ c: 0, share: 0.25 }, { c: 1, share: 0.25 }, { c: 3, share: 0.25 }]);
  assert.deepEqual(setYear(d, 2025, 100, 100).classes, [{ c: 1, share: 1 }]); assert.equal(d.year, 2025);
  const lights = { cells: 1, first: { year: 2012, value: 0 }, last: { year: 2025, value: 0.7 }, change_pct: null, brightest: { value: 3, m: 1200, bearing: 90, within_m: 5000 } };
  const row = siteRows({ night_lights: { drapes: { lights: d }, lights, nearest: {}, attribution: { lights: 'NASA' } } }, reg)[0];
  assert.equal(row.id, 'night-lights'); assert.equal(siteLegend(row).length, 1);
  assert.match(siteCaption([row], new Set([row.id])), /the map shows 2025\. At the site, 0\.7 nW\. Brightest within 5 km, 3 1\.2 km E\. light spreads/);
  const html = PANELS.lights(row); assert.match(html, /in 2025 \(DATA\): 0\.7 nW, in the square that holds the site/); assert.doesNotMatch(html, /2012/);
  assert.deepEqual(siteAttribution([row], new Set([row.id])), ['NASA']);
});
test('night lights in the bundles: every site has them, and a dark one says so', () => {
  const duns = rowsOf('duns').find(r => r.id === 'night-lights');
  assert.match(siteCaption([duns], new Set([duns.id])), /No square within 5 km reaches 0\.5/); assert.match(PANELS.lights(duns), /No square within 5 km reached 0\.5 in 2025/);
  for (const id of ['duns', 'kenwood-albany']) assert.deepEqual(rowsOf(id).find(r => r.id === 'night-lights').data.grid.years, [2025]);      // one year, so no year to choose
});
test('deprivation, community councils, broadband and night lights go on across 3km Detail', () => {
  const rows = rowsOf('south-gyle'), by = id => rows.find(r => r.id === id);
  for (const id of ['simd', 'gigabit', 'councils', 'night-lights']) assert.ok(reachesRing(by(id)), id);
  for (const id of ['nature', 'heritage']) assert.ok(!reachesRing(by(id)), id);
  for (const id of ['simd', 'gigabit']) {
    const all = drapeClasses(by(id));
    assert.ok(Math.abs(all.reduce((s, c) => s + c.share_ring, 0) - 1) < 0.06, id);         // (a few areas have no figure)
    assert.equal(siteLegend(by(id), { ring: true }).length, all.length); assert.equal(siteLegend(by(id)).length, by(id).data.classes.length);
  }
  const cc = by('councils'), far = ringLabels(cc), near = siteLabels(cc).map(l => l.title);
  assert.ok(far.length && far.length <= 8 && far.every(l => !near.includes(l.title) && /Community Council$/.test(l.title)));
  assert.match(siteLegend(cc, { ring: true })[0].text, new RegExp(`\\(${ringAreas(cc).length}\\)`));
  assert.ok(siteLegend(by('night-lights'), { ring: true }).length >= siteLegend(by('night-lights')).length);
  assert.equal(rowsOf('killean-cowal').filter(r => ['simd', 'councils'].includes(r.id)).some(reachesRing), false);      // no ring there
});
