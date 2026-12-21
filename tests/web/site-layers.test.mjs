import test from 'node:test'; import assert from 'node:assert/strict'; import fs from 'node:fs'; import zlib from 'node:zlib';
import { siteAttribution, siteCaption, siteCard, siteLabels, siteLegend, sitePinLayers, siteRows, siteSections, nearestHTML, km } from '../../web/js/scene/site-layers-math.js';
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
