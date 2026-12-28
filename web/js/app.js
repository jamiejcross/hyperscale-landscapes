// App controller: pick -> size and style -> preview -> download.
import { loadStrings, stringsWith, t } from './i18n.js';
import { americanise, spell } from './spelling.js';
import { setGeologyText, GEOLOGY_TEXT_KEYS } from './export/walls.js';
import { CELL_MM, LIMITS, MAX_COLS } from './config.js';
import { allCoords, bboxOfCoords, bboxSizeKm, makeProjection, polygonsOf, printedRelief } from './geo.js';
import { createPicker } from './picker.js';
import { scotWater as bundleWater, scotPollution as bundlePollution, siteSections, usRecords, embedImages, fetchDataURL } from './data/sections.js';
import { REGIONS, DEFAULT_REGION, region as regionInfo, regionOf, formatDate, formatArea } from './region.js';
import { listSites, loadEyelevel, loadRing3d, lightDevice, loadSite, loadSurveyPoints, listLidar, loadLidar, loadPicture } from './data/sites.js';
import { fetchOSM, parseOSM } from './data/overpass.js';
import { loadElevation, ATTRIBUTION as ELEV_ATTRIBUTION } from './data/elevation.js';
import { readBoundary } from './data/upload.js';
import { decodeHeights } from './geom/building-height.js';
import { decodeWoodland } from './geom/woodland.js';
import { buildModel, printObjects, pauseHeights, concat, nudgeDuplicates } from './geom/model.js';
import { planDatacentre, datacentrePrintMesh } from './geom/datacentre-plan.js';
import { captionLine as dcCaptionLine, datacentreAvailable, redLineSource } from './scene/datacentre-math.js';
import { heightSampler } from './scene/props-math.js';
import { createScene, landcoverCanvas, landcoverIn, layerSwatch, DEFAULT_LOOK } from './scene/scene.js';
import { mountExtras, mountScaleRow, groupLayers, EXTRAS_KEYS, whyButton, whyBox, wireWhy, contextViewValue, DEFAULT_CONTEXT_VIEW } from './scene/extras.js';
import { legendModel, subsurfaceCounts } from './scene/subsurface-info.js';
import { supplyCaption } from './scene/water-supply-math.js';
import { surfaceCaption } from './scene/surface-water-math.js';
import { spriCaption, ALL as SPRI_ALL } from './scene/pollution-pins-math.js';
import { emissionsCaption } from './scene/emissions-drape-math.js';
import { hasNlcd } from './scene/nlcd-drape.js';
import { siteAttribution, siteCaption, siteRows } from './scene/site-layers-math.js';
import { bundleContext, qualityRecords, qualityRows, surveyPhrase } from './quality.js';
import { recordLayers, recordsAttribution, recordsCaption } from './scene/record-pins-math.js';
// The water layers shown, for the URL ('supply', 'runoff', 'supply,runoff' or '').
const waterView = () => [scene.supplyOn && 'supply', scene.runoffOn && 'runoff'].filter(Boolean).join(',');
// The NAEI drape shown, for the URL (urlstate.naeiParam).
const naeiView = () => (scene?.emisOn && scene.emissions ? { on: true, pollutant: scene.emissions.code, mode: scene.emissions.mode, opacity: scene.emissions.opacity } : null);
// The SPRI pins shown, for the URL (urlstate.spriParam); the year only when it is not the latest.
const spriView = () => {
  const sel = scene?.spriSelection, sec = state.bundle?.pollution?.spri;
  if (!scene?.spriOn) return null;
  if (!sel) return { on: true };
  return { on: true, year: sel.year === sec?.latest_year ? undefined : sel.year, medium: sel.medium, pollutant: sel.pollutant, labels: scene.spriLabelsOn };
};import { contourCanvas } from './scene/contours.js';
import { SURFACES, imageryCanvas, bundleImageryCanvas, isPhoto } from './data/imagery.js';
import { mountStudio, geologyNote, lookNote } from './scene/studio.js';
import { PALETTES, EVIDENCE } from './scene/palettes.js';
import { buildViewer } from './export/viewer.js';
import { waterGeoJSON, waterManifest } from './export/water.js';
import { ringManifest } from './export/ring.js';
import { pollutionCSV, pollutionManifest } from './export/pollution.js';
import { recordsCSV, recordsGeoJSON, recordsManifest } from './export/records.js';
import { computeSection, sectionSVG, svgToPNG } from './export/section.js';
import { fontFaceCSS } from './fonts.js';
import { captionLines, scaleText, altText as draftAlt } from './scene/caption.js';
import { write3MF } from './export/threemf.js';
import { writeSTL } from './export/stl.js';
import { parseView, urlWriter } from './urlstate.js';

const $ = id => document.getElementById(id);
const OSM_ATTR = '© OpenStreetMap contributors';
const state = { bbox: null, name: '', site: null, bundle: null, model: null, layers: {}, presets: {}, surface: 'landcover' };
let scene = null, studio = null, eyeMode = null;

// Shareable view URL (?site=&style=&az=&el=). A view in the address bar on
// load is applied once the first model is built.
let pendingView = parseView(location.search);
// Proposed data centre: shown on screen where the planning record has it (dcOn, on by
// default: JC, 26 Nov 2026; dc=0 in the URL turns it off) and added to the print files
// (dcPrint, off by default).
state.dcOn = pendingView.dc ?? true; state.dcPrint = false; state.dcPlan = null; state.massing = null;
state.boundaryOn = true;     // the red line: the "Data Centre Application Boundary" layer row
let eyeOpening = false;      // while the eye-level view loads the address keeps the link's own view
const writeUrl = urlWriter(() => {
  if (eyeOpening) return null;
  const v = { site: state.site ? $('site-select').value || null : null };
  if (scene) {
    const a = scene.cameraAngles();
    Object.assign(v, { style: scene.view.look, az: a.az, el: a.el, ctx: state.ctxView, labels: scene.labelsOn, dc: state.dcPlan ? !!state.dcOn : undefined, water: waterView(), spri: spriView(), naei: naeiView(), layers: siteView(), eye: eyeMode?.on ? eyeMode.state : null });
  }
  return v;
});

await loadStrings();
await americanise();   // US English pages (New York): American spelling
setGeologyText(Object.fromEntries(GEOLOGY_TEXT_KEYS.map(k => [k, t(k)])));   // the geology legend's closing note
{
  const reg = await (await fetch('data/layers.json')).json();
  state.layers = Object.fromEntries(reg.layers.map(l => [l.id, l]));
  state.siteRegistry = reg.site_layers;
}
// Accuracy and age of each layer, and each LiDAR survey's share of the curated sites.
[state.quality, state.surveyShares] = await Promise.all(['quality', 'survey_shares'].map(f => fetch(`data/${f}.json`).then(r => (r.ok ? r.json() : null)).catch(() => null)));
// Class breaks for the NAEI drape across all curated sites (ASSUMED); the drape falls back to this site's own cells without them.
state.naeiBreaks = await fetch('data/naei_breaks.json').then(r => (r.ok ? r.json() : null)).catch(() => null);
state.lidarSites = await listLidar();
for (const id of ['power-and-place', 'residues', 'woodland', 'full', 'classic']) {
  state.presets[id] = await (await fetch(`data/presets/${id}.json`)).json();
  $('preset').append(new Option(state.presets[id].name, id, id === 'power-and-place', id === 'power-and-place'));   // step 4, beside the 3MF
}
// Woodland is always printed in green (JC, 23 Dec 2026): ticking it chooses a set that has a colour for it.
const hasWoodland = id => state.presets[id].objects.some(o => o.layers.includes('woodland'));
$('preset').addEventListener('change', () => { const id = $('preset').value; if (id === 'woodland') $('woodland').checked = true; else if (!hasWoodland(id)) $('woodland').checked = false; studio?.update(); });
$('woodland').addEventListener('change', () => { if ($('woodland').checked && !hasWoodland($('preset').value)) $('preset').value = 'woodland'; else if (!$('woodland').checked && $('preset').value === 'woodland') $('preset').value = 'power-and-place'; studio?.update(); });   // Studio's "Print colours" follows the set

// ---------------- Step 1: choose an area ----------------
const picker = createPicker($('map'), {
  onBBox: b => setBBox(b),
  onSection: line => drawSection(line),
  onBoundary: gj => setBoundary(gj, { drawn: true }),
});

function setBBox(b, { name = '', site = null, bundle = null } = {}) {
  eyeMode?.leave();
  state.bbox = b; state.name = name; state.site = site; state.bundle = bundle;
  state.region = regionOf({ site, bundle, bbox: b });   // units, dates and credits follow the area
  scene?.setUnits(regionInfo(state.region).units);
  state.boundary = null;                    // a new area has no red line until one is supplied
  state.massing = site?.properties?.massing || null;   // a curated site's planning record (proposed data centre)
  const { w, h } = bboxSizeKm(b);
  const area = $('area');
  const tooLarge = w * h > LIMITS.maxAreaKm2 || Math.max(w, h) > LIMITS.maxSideKm;
  area.textContent = tooLarge ? t('pick.toolarge', { w: w.toFixed(1), h: h.toFixed(1) })
    : t('pick.area', { w: w.toFixed(2), h: h.toFixed(2) }) + (Math.max(w, h) > LIMITS.warnSideKm ? ` ${t('pick.large')}` : '');
  area.classList.toggle('error', tooLarge);
  $('build').disabled = tooLarge;
  $('build-hint').hidden = true;            // "Choose a site or an area first" no longer applies
  const f = $('coords').elements;
  f.minLat.value = b.minLat.toFixed(5); f.maxLat.value = b.maxLat.toFixed(5);
  f.minLon.value = b.minLon.toFixed(5); f.maxLon.value = b.maxLon.toFixed(5);
  writeUrl();
  readRelief();
}

// ---------------- Site red line ----------------
// Drawn only from a real boundary, and captioned with where it came from: a
// curated site's sourced boundary, a file the user uploads, or an area the
// user draws. The model area itself is never presented as a site boundary.
function setBoundary(gj, { file = null, drawn = false, site = null } = {}) {
  const geoms = gj.type === 'FeatureCollection' ? gj.features.map(f => f.geometry) : [gj.type === 'Feature' ? gj.geometry : gj];
  const polygons = geoms.filter(g => g && (g.type === 'Polygon' || g.type === 'MultiPolygon')).flatMap(g => polygonsOf(g));
  if (!polygons.length) { state.boundary = null; return; }
  const label = site ? `proposed site boundary, from ${site}`
    : file ? `boundary as supplied in the file ${file}` : 'area drawn by the user in this tool';
  state.boundary = { polygons, label, drawn };
}
const boundaryLegend = () => {
  const red = state.boundary && state.boundaryOn !== false && state.model?.model.vectors?.boundary ? `Red line: ${state.boundary.label}.` : null;
  const dc = dcCaption();
  return [red, dc && `Solid line: documented in the planning record; dashed line: indicative. ${dc}`].filter(Boolean).join(' ') || null;
};
// The water and pollution sections the app draws (data/sections.js).
const scotWater = () => bundleWater(state.bundle);
const scotPollution = () => bundlePollution(state.bundle);
// The water layers' caption lines, while they are shown (generated from the bundle).
const waterLegend = () => {
  const w = state.bundle?.water;
  return [supplyCaption(w?.supply_catchments, scene.supplyOn), surfaceCaption(w?.surface_water, scene.runoffOn)].filter(Boolean).join(' ') || null;
};
// The SPRI pins' starting state: a shared link's, else what is on screen now (a rebuild keeps it).
function spriStart() {
  const v = pendingView ? pendingView.spri : spriView();
  if (!v) return { spriOn: false };
  const sel = { year: v.year, medium: v.medium || SPRI_ALL, pollutant: v.pollutant || SPRI_ALL };
  if (sel.year == null) delete sel.year;
  return { spriOn: true, spriSelection: sel, spriLabels: v.labels !== false };
}
// The NAEI drape's starting state: a shared link's, else what is on screen now.
function naeiStart() {
  const v = pendingView ? pendingView.naei : naeiView();
  return v ? { naeiOn: true, naeiView: { pollutant: v.pollutant, mode: v.mode, opacity: v.opacity } } : { naeiOn: false, naeiView: null };
}
// The pollution layers' caption lines, while shown (generated from the bundle; kept apart).
const pollutionLegend = () => [spriCaption(state.bundle?.pollution?.spri, scene?.spriSelection, !!scene?.spriOn),
  state.records?.length && scene ? recordsCaption(state.records, scene.recordsShown) : null,
  emissionsCaption(state.bundle?.pollution?.naei, scene?.emissions?.code, !!scene?.emisOn, { mode: scene?.emissions?.mode, classes: (scene?.emissions?.breaks.length ?? 4) + 1 })].filter(Boolean).join(' ') || null;
// The site layers' caption line, while shown.
const siteLegendLine = () => (scene ? siteCaption(state.siteRows || [], scene.siteShown) : null);
const siteView = () => [...(scene?.siteShown || [])].join(',');
// The proposed data centre's caption line, while it is shown.
const dcCaption = ({ inPrint = state.dcPrint } = {}) => (state.dcOn && state.dcPlan && state.massing
  ? dcCaptionLine(state.massing, state.dcPlan, { zExag: state.model?.opts.zExag, inPrint: inPrint && state.dcPlan.items.length > 0, region: state.region }) : null);
// Rings in print mm, as flat [x0, y0, …] arrays.
const boundaryRings = (polygons, grid) => polygons.flatMap(rings => rings.map(r => r.flatMap(([lon, lat]) => grid.mm(lon, lat).map(v => +v.toFixed(2)))));

// Curated sites: one dropdown, grouped by council, and a short fact panel.
// The page's region (<html data-region>): each region has its own page.
const PAGE_REGION = document.documentElement.dataset.region || null;
const SITES = await listSites(undefined, PAGE_REGION);
const esc = v => String(v ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
{
  // Grouped by council; with more than one region listed (New York sites
  // appear with ?dev=1), by region first: "Scotland: Fife", "New York: Albany".
  const sel = $('site-select'), groups = {};
  const regionsListed = [...new Set(SITES.map(s => s.region || DEFAULT_REGION))];
  const many = regionsListed.length > 1;
  const order = Object.keys(REGIONS);
  const sorted = many ? [...SITES].sort((a, b) => order.indexOf(a.region || DEFAULT_REGION) - order.indexOf(b.region || DEFAULT_REGION)) : SITES;
  for (const s of sorted) {
    const la = s.local_authority || 'Other';
    (groups[many ? `${regionInfo(s.region).group}: ${la}` : la] ||= []).push(s);
  }
  for (const [la, list] of Object.entries(groups)) {
    const og = document.createElement('optgroup'); og.label = la;
    for (const s of list) og.append(new Option(s.status ? `${s.name} (${s.status})` : s.name, s.id));
    sel.append(og);
  }
  sel.onchange = () => { const s = SITES.find(x => x.id === sel.value); if (s) chooseSite(s); };
  // The place search and the map's start view follow a region; offered only
  // when more than one region is listed.
  const rs = $('region-select');
  state.searchRegion = PAGE_REGION || DEFAULT_REGION;
  if (PAGE_REGION && PAGE_REGION !== DEFAULT_REGION) picker.startAt(PAGE_REGION);
  // New York sites are dev_only until the release gate passes: say so rather than show an empty list.
  if (!SITES.length) {
    sel.disabled = true; sel.options[0].textContent = 'No sites listed yet';
    sel.closest('fieldset')?.querySelectorAll('p.hint').forEach(h => { h.hidden = true; });   // the list's own notes describe sites not shown
    const p = document.createElement('p'); p.className = 'hint';
    p.textContent = t('pick.sites.soon');
    sel.after(p);
  }
  if (many) {   // the legend names Scotland; with New York listed too (dev), name both
    const lg = document.querySelector('legend[data-i18n="pick.sites"]');
    if (lg) { lg.removeAttribute('data-i18n'); lg.textContent = `Hyperscale data centre sites: ${regionsListed.map(r => regionInfo(r).group).join(' and ')}`; }
  }
  if (many && rs) {
    for (const r of regionsListed) rs.append(new Option(regionInfo(r).group, r));
    rs.closest('.row').hidden = false;
    rs.onchange = () => { state.searchRegion = rs.value; picker.startAt(rs.value); };
  }
}

// A site's stated area: hectares (Scotland), or as the record stated it with
// hectares in brackets (New York: "76 acres (30.8 ha)").
const PIN_ERROR_M = 550;
function siteArea(p) {
  const conv = p.unit_conversions?.stated_site_area_ha?.match(/^converted from (.+)$/);
  if (p.region !== 'US-NY') return `${p.stated_site_area_ha} ha`;
  return conv ? `${esc(conv[1])} (${p.stated_site_area_ha} ha)` : formatArea(p.stated_site_area_ha, p.region);
}

async function chooseSite(entry) {
  $('site-select').value = entry.id;
  document.querySelector('.own-area')?.removeAttribute('open');   // a listed site: fold away the other ways to choose
  const { site, bundle } = await loadSite(entry);
  const p = site.properties, bb = p.model_bbox;
  if ($('region-select') && p.region) { $('region-select').value = p.region; state.searchRegion = p.region; }
  picker.showBBox({ minLat: bb.min_lat, maxLat: bb.max_lat, minLon: bb.min_lon, maxLon: bb.max_lon });
  setBBox(state.bbox, { name: p.name, site, bundle });
  // A sourced boundary: the site record's own geometry, else the council's
  // application boundary from the planning record (massing.red_line).
  const rl = p.massing?.red_line;
  if (site.geometry) setBoundary(site, { site: (p.sources || [])[0]?.title || 'the site record' });
  else if (rl?.geometry) setBoundary(rl.geometry, { site: redLineSource(rl, p) });
  // A Scottish record with only a map pin: of nine pins checked against a red line, the farthest was 540 m from it (tools/check_frames.py).
  const approx = p.frame?.basis === 'pin' && !site.geometry && !rl?.geometry;
  if (p.location) picker.showPin(p.location, p.name, approx ? PIN_ERROR_M : 0);
  const row = (k, v) => v == null || v === '' ? '' : `<dt>${k}</dt><dd>${v}</dd>`;
  const by = p.reported_by ? ` (reported by ${esc(p.reported_by)})` : '';
  const links = (p.sources || []).filter(x => !/^APRS map of proposed/.test(x.title)).map(x => `<a href="${esc(x.url)}" rel="noopener" target="_blank">${esc(x.title)}</a>`).join('<br>');
  $('site-facts').hidden = false;
  $('site-facts').innerHTML = `<strong>${esc(p.name)}</strong><dl>
    ${row('Developer', p.developer ? esc(p.developer) + by : null)}
    ${row('Capacity', p.stated_capacity_mw != null ? `${p.stated_capacity_mw} MW${p.stated_capacity_source ? ` (${esc(p.stated_capacity_source)})` : by}` : null)}
    ${row('Grid connection', p.grid_connection_mw != null ? `${p.grid_connection_mw} MW${by}` : null)}
    ${row('Site area', p.stated_site_area_ha != null ? `${siteArea(p)}${by}` : null)}
    ${row('Planning stage', p.status ? esc(p.status) : 'not stated')}
    ${row('Planning records', p.region === 'US-NY' ? null : (p.planning_refs || []).map(r => `<a href="${esc(r.url)}" rel="noopener" target="_blank">${esc(r.ref)}</a>${r.title ? `: ${esc(r.title)}` : ''}`).join('<br>'))}
    ${row(p.region === 'US-NY' ? 'Municipality' : 'Council', esc(p.local_authority))}
  </dl><p>${esc(p.notes)}</p><p class="hint">${esc(p.verification || '')} The marker shows the reported location.${approx ? ` ${t('pick.approx', { m: PIN_ERROR_M })}` : ''} Model area: ${esc(p.model_bbox_note || 'a box around the site')}</p><p>${links}</p>${landNoteHtml(bundle)}`;
}

// The site note on Indigenous land (New York; indigenous.public_view): JC's
// text, short version first, the full note behind a disclosure.
function siteNote(bundle = state.bundle) { return bundle?.indigenous?.site_note || null; }
function landNoteHtml(bundle) {
  const n = siteNote(bundle);
  if (!n) return '';
  const paras = n.text.split(/\n\n+/).map(x => `<p>${esc(x)}</p>`).join('');
  return `<div class="land-note" data-verbatim><p>${esc(n.short || '')}</p><details><summary>Read the full site note</summary>${paras}`
    + `<p class="hint">Site note by ${esc(n.by === 'JC' ? 'Jamie Cross' : n.by)}, ${esc(n.date)}.</p></details></div>`;
}

$('search').onsubmit = async e => {
  e.preventDefault();
  const ul = $('results'); ul.textContent = '';
  try {
    for (const r of await picker.search($('q').value, state.searchRegion)) {
      const li = document.createElement('li'), b = document.createElement('button');
      b.type = 'button'; b.textContent = r.name;
      b.onclick = () => { picker.goTo(r.lat, r.lon); state.name = r.name.split(',')[0]; };
      li.append(b); ul.append(li);
    }
    if (!ul.children.length) ul.textContent = 'No places found.';
  } catch (err) { ul.textContent = err.message; }
};

$('draw-box').onclick = () => { picker.setMode('box'); $('draw-finish').hidden = true; };
$('draw-poly').onclick = () => { picker.setMode('polygon'); $('draw-finish').hidden = false; };
$('draw-finish').onclick = () => { if (picker.finishPolygon()) $('draw-finish').hidden = true; };

$('upload').onchange = async e => {
  const f = e.target.files[0]; if (!f) return;
  try {
    const gj = await readBoundary(f);
    picker.showBBox(bboxOfCoords(allCoords(gj), 300));
    state.name = f.name.replace(/\.(geo)?json|\.kmz?$/i, '');
    setBoundary(gj, { file: f.name });
  } catch (err) { $('area').textContent = err.message; }
};
$('coords').onsubmit = e => {
  e.preventDefault();
  const f = e.target.elements;
  picker.showBBox({ minLat: +f.minLat.value, maxLat: +f.maxLat.value, minLon: +f.minLon.value, maxLon: +f.maxLon.value });
};

// ---------------- Step 2: size and style ----------------
// Below this printed relief (lowest to highest ground) the note suggests a larger
// print or a stated exaggeration. Proposed in the GIS brief; for JC to confirm.
const LOW_RELIEF_MM = 2;
const exagNote = () => {
  const o = $('options').elements, x = +o.zExag.value, r = state.reliefM;
  $('exag-note').textContent = x === 1 ? t('size.exag.true') : t('size.exag.note', { x });
  if (!state.bbox) { $('relief-note').textContent = ''; return; }
  if (r == null) { $('relief-note').textContent = t('size.relief.unknown'); return; }
  const mm = printedRelief(r, makeProjection(state.bbox), +o.printSize.value, x);
  $('relief-note').textContent = t('size.relief', { mm: mm.toFixed(1), m: r.toFixed(0) }) + (mm < LOW_RELIEF_MM ? ` ${t('size.relief.low')}` : '');
};
$('options').elements.zExag.onchange = $('options').elements.printSize.onchange = exagNote; exagNote();
// The ground's range: read from a listed site's own terrain grid when it is chosen;
// for any other area, known once the model is built.
async function readRelief() {
  const { bbox, bundle } = state;
  state.reliefM = null;
  if (bundle?.elevation?.lidar) {
    const { w, h } = bundle.elevation.lidar, elev = await loadElevation(bbox, bundle);
    let min = Infinity, max = -Infinity;
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
      const e = Math.max(0, elev.sample(bbox.minLon + (i + 0.5) / w * (bbox.maxLon - bbox.minLon), bbox.minLat + (j + 0.5) / h * (bbox.maxLat - bbox.minLat)));   // the sea counts as 0 m, as in the model
      min = Math.min(min, e); max = Math.max(max, e);
    }
    if (state.bbox !== bbox) return;         // another area was chosen meanwhile
    state.reliefM = max - min;
  }
  exagNote();
}

$('options').onsubmit = async e => {
  e.preventDefault();
  const o = e.target.elements, status = $('build-status');
  status.classList.remove('error');
  $('build').disabled = true;
  try {
    const opts = {
      printSize: +o.printSize.value, zExag: +o.zExag.value, buildingExag: 1, base: 5,
      roads: 'major-residential', pegs: true, cellMm: CELL_MM, maxCols: MAX_COLS,
    };
    status.textContent = t('build.loading.elevation');
    const elev = await loadElevation(state.bbox, state.bundle);
    status.textContent = t('build.loading.features');
    const raw = state.bundle?.osm || await fetchOSM(state.bbox, s => { status.textContent = featureStatus(s); });
    const osm = parseOSM(raw, { context: state.bundle?.osm ? modelOutlines(state.bundle.context?.osm) : null, heights: decodeHeights(state.bundle?.building_heights) });
    status.textContent = t('build.loading.geometry');
    await new Promise(r => setTimeout(r, 30));
    const sources = { elevation: elev.attribution, features: OSM_ATTR };
    opts.labels = [
      [state.name || 'Terrain model', 6.0],
      [scaleText(opts.zExag, opts.buildingExag), 3.6],
      [`${elev.short}; ${OSM_ATTR}`, 3.6],
      [`Made ${formatDate(new Date(), state.region, 'engraving')} with Hyperscale Landscapes`, 3.6],
    ];
    if (state.region !== DEFAULT_REGION) opts.region = state.region;   // the print's scale bar units
    const model = buildModel({ bbox: state.bbox, elev, osm, opts });
    if (state.boundary) model.vectors.boundary = boundaryRings(state.boundary.polygons, model.grid);   // screen only
    state.model = { model, osm, opts, sources, elev, form: Object.fromEntries(new FormData(e.target)) };
    state.reliefM = model.report.elevation.maxM - model.report.elevation.minM; exagNote();
    state.section = null; picker.showSection(null); $('section-figure').textContent = '';
    showPreview();
    const objs = printObjects(model, state.presets[o.preset.value]).filter(x => x.mesh.indices.length);
    status.textContent = t('build.done', { objects: objs.length, buildings: model.report.counts.buildings + model.report.counts.receptors });
  } catch (err) {
    console.error(err);
    status.classList.add('error');
    status.textContent = t('build.error', { message: err.message });
  } finally { $('build').disabled = false; }
};

// The outlines that complete water cut by the model's box: with a detail ring the
// context is wider, and the ones the print has always used are kept apart.
const modelOutlines = osm => (osm?.outlines ? { elements: osm.outlines } : osm);
// The elevation credit follows the source actually used (LiDAR or Terrarium).
const elevAttr = () => [state.model?.elev?.attribution || ELEV_ATTRIBUTION, surveyPhrase(state.quality, state.bundle?.elevation?.lidar?.programmes)].filter(Boolean).join('; ');

// ---------------- Step 3: preview ----------------
// Layer swatches follow the style (the field look has its own colours).
const paintSwatches = () => document.querySelectorAll('#layer-list .swatch[data-swatch]')
  .forEach(s => { s.style.background = layerSwatch(s.dataset.swatch, scene.view.look, s.dataset.screen); });
function showPreview() {
  const { model, osm, opts, form } = state.model;
  eyeMode?.leave(); state.eyePack = null;
  $('preview').hidden = false; $('export').hidden = false; showRaise(); showWoodland();
  if (!scene) {
    scene = createScene($('view'));
    scene.setUnits(regionInfo(state.region).units);
    studio = mountStudio($('studio'), scene, {
      caption: () => (scene.lidarMode ? captionLines({ name: state.name, exaggeration: exaggerationText(), sources: sourcesText(), site: lidarLine() }) : captionLines({ name: state.name, exaggeration: exaggerationText(), sources: sourcesText(), legend: boundaryLegend(), water: waterLegend(), pollution: pollutionLegend(), site: siteLegendLine(), land: siteNote()?.short, heights: heightsLine() })),
      onlyKey: () => (scene.lidarMode ? [{ head: 'On the map' }, ...(lidarLegend() ? [{ note: `${t('screening.legend')} (MODELLED):` }, ...lidarLegend().legend.map(c => ({ swatch: c.colour, text: c.name }))] : [{ note: lidarLine() }])] : null),
      filename: () => `${slug()}-${new Date().toISOString().slice(0, 10)}`,
      printColours: printColourMap, fontCSS: fontFaceCSS, layerList: () => $('layer-list'),
      alt: () => draftAlt({ name: state.name, report: state.model.model.report, exaggeration: exaggerationText(), surface: scene.lidarMode ? 'LiDAR' : SURFACES[state.surface].label.toLowerCase() }),
      onChange: () => { refreshCaption(); writeUrl(); paintSwatches(); if (eyeMode?.on && eyeMode.eye.look !== scene.view.look) eyeMode.setLook(scene.view.look); },
      place: () => (state.bbox ? { lat: (state.bbox.minLat + state.bbox.maxLat) / 2, lon: (state.bbox.minLon + state.bbox.maxLon) / 2, region: state.region } : null),
      onEyeLevel: () => (eyeMode?.on ? eyeMode.leave() : enterEyeLevel()),
      onGeology: on => { $('geology-legend').hidden = $('export-geology').hidden = $('geology-downloads').hidden = !on; showLegends(); showDataDownloads(); },
    });
    scene.controls.addEventListener('change', writeUrl);
    // Background sits under Surface; the image and animation controls go to
    // the download section (step 4). The studio keeps them wired.
    const bg = studio.part('bg'); bg.id = 'bg';
    const bgHead = document.createElement('h3'); bgHead.innerHTML = '<label for="bg">Background</label>';
    $('surface-note').after(bgHead, bg); studio.part('bgSet').remove();
    $('export-media').append(studio.part('grabSet'), studio.part('animSet'));
    // Geology legend: its own section under the layers;
    // the legend and cross-section exports: step 4.
    $('style-slot').append(studio.part('styleSet'));          // Style: in the layers panel, below Background
    $('geology-slot').append(studio.part('geoPanel'));
    $('export-legend').append(studio.part('keyExport'));
    $('export-geology').append(studio.part('geoExport'));
    // the geology sources JSON goes with the other data files (step 4, Data)
    const geoJson = studio.part('geoExport').querySelector('[name=geoManifest]');
    geoJson.textContent = 'Geology sources and data notes (JSON)';
    $('geology-downloads').append(geoJson);
    groupLayers($('layer-list'));            // Land and water, Energy, Transport, ...
  }
  // Every new model starts on the land-cover surface in the Guthrie look.
  state.surface = 'landcover'; $('surface').value = 'landcover'; $('surface-note').textContent = '';
  // Surfaces baked into a bundle (NAIP) are offered only when this one has them.
  for (const o of $('surface').options) if (SURFACES[o.value]?.fromBundle) o.hidden = o.disabled = !state.bundle?.imagery?.[SURFACES[o.value].fromBundle];
  studio.setLook(DEFAULT_LOOK);
  const colours = Object.fromEntries(Object.values(state.layers).map(l => [l.id, l.colour_screen]));
  colours.railDisused = state.layers.rail.colour_screen_disused;
  state.drape = landcoverCanvas(model.grid, osm.features, { nlcd: nlcdGround() });
  scene.setModel({ layers: model.layers, colours, grid: model.grid, landcover: state.drape, drapeKind: 'landcover', vectors: model.vectors, screen: model.screen, seed: siteSeed(),
    heights: model.heights, relief: reliefOf(model, opts), waterFill: model.waterFill });
  mountLidar(model, opts);
  const pts = state.bundle?.survey_points ? state.bundle : null; scene.setSurvey(pts && (() => loadSurveyPoints(pts)), () => refreshCaption());
  const ul = $('layer-list'); ul.textContent = '';
  const shown = ['terrain', 'water', 'buildings', 'roads', 'rail', ...electricityRows(model), 'residues', 'receptors'];
  for (const id of shown) {
    const L = screenLayer(id), sw = L.swatch || id;
    const li = document.createElement('li');
    li.innerHTML = `<label class="check"><input type="checkbox" checked data-layer="${id}"><span class="swatch" data-swatch="${sw}" data-screen="${L.colour_screen}" style="background:${layerSwatch(sw, scene.view.look, L.colour_screen)}"></span>${L.name}${whyButton(t('preview.why'))}</label>
      ${whyBox(`<p>${L.why}</p>`)}`;
    ul.append(li);
  }
  ul.querySelectorAll('input').forEach(i => { i.onchange = () => scene.setVisible(i.dataset.layer, i.checked); });
  showAccuracy(shown);
  wireWhy(ul);
  // Site extras from the bundle: 3D props, geology walls, pits (screen only; shared with the offline viewer).
  mountExtras(ul, scene, { props: state.bundle?.props, subsurface: state.bundle?.subsurface, grid: model.grid, heights: model.heights,
    zExag: opts.zExag, seed: siteSeed(), text: t, treeSlot: studio.part('modelSet'), onChange: () => { refreshCaption(); studio.renderLegend(); },
    context: state.bundle?.context || null, detail: state.bundle?.detail || null, ring3d: state.bundle?.ring3d ? { ...state.bundle.ring3d, every: !!state.bundle.ring3d.full && !lightDevice(), load: (b => () => loadRing3d(b))(state.bundle) } : null, osm, bbox: state.bundle?.bbox || null, relief: reliefOf(model, opts),
    screening: lidarEntry()?.screen ? { show: on => showScreening(on) } : null,
    contextSlot: $('context-slot'), contextView: pendingView?.ctx ?? state.ctxView ?? DEFAULT_CONTEXT_VIEW, onContextView: v => { state.ctxView = v; writeUrl(); },
    labels: pendingView?.labels ?? scene.labelsOn, onLabels: () => writeUrl(),
    water: scotWater(), waterLayers: state.layers.water?.sublayers || null,
    supplyOn: (pendingView?.water ?? waterView()).split(',').includes('supply'),
    runoffOn: (pendingView?.water ?? waterView()).split(',').includes('runoff'), runoffOpacity: scene.runoffOpacity, onWater: () => writeUrl(),
    pollution: scotPollution(), pollutionLayers: state.layers.pollution?.sublayers || null,
    ...spriStart(), ...naeiStart(), naeiBreaks: state.naeiBreaks, onPollution: () => writeUrl(),
    legendSlot: $('pollution-legend-slot'), onLegend: on => { $('pollution-legend').hidden = !on; showLegends(); },
    records: state.records = recordLayers(state.bundle), bundle: state.bundle, recordsOn: [...(scene.recordsShown || [])], onRecords: () => refreshCaption(),
    siteLayers: state.siteRows = siteRows(siteSections(state.bundle), state.siteRegistry), siteOn: (pendingView ? pendingView.layers ?? '' : siteView()).split(','), siteOpacity: { ...(scene.siteOpacity || {}) }, onSiteLayers: () => { refreshCaption(); writeUrl(); },
    siteLegendSlots: { 'night-lights': $('lights-legend-slot') }, onSiteLegend: (id, on) => { if (on && $('lights-legend').hidden) $('legends-panel').open = true; $('lights-legend').hidden = !on; showLegends(); },
    envLegendSlot: $('environment-legend-slot'), onEnvLegend: on => { if (on && $('environment-legend').hidden) $('legends-panel').open = true; $('environment-legend').hidden = !on; showLegends(); } });
  state.ctxView = scene.geology?.walls ? contextViewValue() : contextViewValue() || null;       // an area with no geology does not switch it off for the next site
  mountScaleRow(ul, scene, { text: t, after: $('style-slot').querySelector('[name=mist]')?.closest('label') });
  showWaterDownloads();
  showPollutionDownloads();
  mountDatacentre(model, opts);
  studio.refreshGeology();
  const counts = model.report.counts;
  studio.update();
  studio.setEyeLevel({ available: hasEyeLevel() });
  let eye = null;
  if (pendingView) {           // a view from a shared link, applied once
    const { style, az, el } = pendingView; eye = pendingView.eye || null; pendingView = null;
    if (style) studio.setLook(style);
    if (az != null || el != null) { const a = scene.cameraAngles(); scene.setCameraAngles(az ?? a.az, el ?? a.el); }
  }
  if (eye && hasEyeLevel()) enterEyeLevel(eye); else writeUrl();
  scene.renderer.domElement.setAttribute('aria-label', altText(model, osm));
  refreshCaption();
  $('pauses').textContent = 'Single-colour printers: pause to change filament at ' +
    pauseHeights(model, opts.base).map(p => `${p.zMm} mm (${p.changeTo})`).join(', ') + '.';
  $('preview').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
}

// ---------------- Eye-level view (docs/claude-code-prompt-eye-level.md) ----------------
// Its code and terrain load the first time it is opened. The pack is plain
// JSON, so the offline viewer carries the same one.
// It stands on the LiDAR ground, so a site without LiDAR (Killean) has no such view.
const hasEyeLevel = () => !!(state.bundle?.eyelevel && state.bundle.elevation?.lidar);
const PLACES = /^(city|town|village|hamlet|suburb|neighbourhood|locality|isolated_dwelling|farm)$/;
async function eyePack() {
  if (state.eyePack || !hasEyeLevel()) return state.eyePack || null;
  const m = state.model, [{ eyelevelPack }, { contextFeatures }, doc] = await Promise.all([import('./scene/eyelevel-land.js'), import('./scene/apron-math.js'), loadEyelevel(state.bundle)]);
  const P = m.model.grid.proj, C = contextFeatures(state.bundle.context?.osm?.elements || [], (lon, lat) => P.toXY(lon, lat), P.widthM, P.heightM);
  if (state.model !== m) return null;          // another model was built while this loaded
  state.eyePack = eyelevelPack({ model: m.model, osm: m.osm, bundle: state.bundle, doc, plan: state.dcPlan, site: state.site, siteId: siteSeed(), name: state.name, region: state.region,
    ctxVectors: C.vectors, places: C.names.filter(n => PLACES.test(n.kind)), redLabel: state.boundary?.label || null, massing: state.massing,
    credits: { elevation: elevAttr(), osm: `Map data ${OSM_ATTR}` } });
  return state.eyePack;
}
async function enterEyeLevel(start = null) {
  eyeOpening = true;
  try { await openEyeLevel(start); } finally { eyeOpening = false; writeUrl(); }
}
async function openEyeLevel(start) {
  await new Promise(r => setTimeout(r, 60));   // let the model's first drawing finish: Chrome can drop a request made during a long task
  if (!eyeMode) {
    // a browser remembers a module that failed to load, so a second try needs another address
    const mod = await import('./scene/eyelevel-ui.js').catch(() => import('./scene/eyelevel-ui.js?retry')).catch(err => {
      const p = $('eye-panel'), m = document.createElement('p'); console.error(err); m.className = 'status error'; m.setAttribute('role', 'alert'); m.textContent = t('eye.error', { message: t('eye.reload') }); p.hidden = false; p.replaceChildren(m); });
    if (!mod) return;
    const { mountEyeLevel } = mod;
    eyeMode ||= mountEyeLevel({ container: $('view'), panel: $('eye-panel'), scene, t, getPack: eyePack, base: () => state.drape, recolour: landcoverIn, look: () => scene.view.look,
      showProposal: () => state.dcOn, filename: () => slug(), footer: () => captionLines({ name: state.name, exaggeration: '', sources: '' }).footer, methodUrl: 'method.html',
      onChange: () => writeUrl(), onToggle: on => { studio.setEyeLevel({ available: true, on }); $('preview').classList.toggle('eye-level', on); writeUrl(); } });
  }
  await eyeMode.enter(start);
}

// Proposed data centre (brief v2): two rows in the Model fieldset. The first
// shows it on screen; the second adds its buildings to the 3MF and STL. Both
// are off by default; the print files are unchanged unless the second is on.
function mountDatacentre(model, opts) {
  const ul = $('layer-list'), note = $('dc-note'), slot = $('dc-print-slot');
  ul.querySelectorAll('[data-dc-row]').forEach(li => li.remove());
  slot.textContent = ''; note.hidden = true; note.textContent = '';
  state.dcPlan = null;
  // rows go after Buildings, in this order
  let at = ul.querySelector('input[data-layer="buildings"]')?.closest('li') || null;
  const row = (name, why, swatchCSS, { checked, disabled = false, title = '' }) => {
    const li = document.createElement('li'); li.dataset.dcRow = '';
    li.innerHTML = `<label class="check"${title ? ` title="${esc(title)}"` : ''}><input type="checkbox"${checked ? ' checked' : ''}${disabled ? ' disabled' : ''}><span class="swatch" style="${swatchCSS}"></span>${esc(name)}${whyButton(t('preview.why'))}</label>
      ${whyBox(`<p>${esc(why)}</p>`)}`;
    if (at) at.after(li); else ul.append(li);
    at = li; wireWhy(li);
    return li.querySelector('input');
  };
  // the proposed buildings (and height zones), off by default
  let plan = null, drawn = false, reason = '';
  if (state.massing) {
    const av = datacentreAvailable(state.massing);
    plan = av.ok ? planDatacentre(state.massing, model.grid, heightSampler(model.grid, model.heights), { buildingExag: opts.buildingExag }) : null;
    drawn = !!plan && (plan.items.length + plan.zones.length) > 0;
    reason = !av.ok ? av.reason : !drawn ? t('dc.outside') : '';
    state.dcPlan = drawn ? plan : null;
    scene.setDatacentre(state.dcPlan, { on: state.dcOn && drawn });
    const on = row(t('dc.toggle'), reason || t('dc.toggle.why'), 'background:#d9d1bd;border:1.5px solid #2b2115;box-sizing:border-box',
      { checked: state.dcOn && drawn, disabled: !drawn, title: reason });
    on.name = 'dc';
    on.onchange = () => { state.dcOn = on.checked; scene.showDatacentre(on.checked); eyeMode?.setProposal(on.checked); refreshCaption(); studio.renderLegend(); writeUrl(); };
    note.textContent = t('dc.why'); note.hidden = false;
  } else scene.setDatacentre(null);
  // the application boundary (the red line), on by default
  if (state.boundary && model.vectors?.boundary) {
    const b = row(t('dc.boundary'), t('dc.boundary.why'), 'background:transparent;border:2.5px solid #e8452c;box-sizing:border-box', { checked: state.boundaryOn !== false });
    scene.showBoundary(state.boundaryOn !== false);
    b.name = 'boundary';
    b.onchange = () => { state.boundaryOn = b.checked; scene.showBoundary(b.checked); refreshCaption(); studio.renderLegend(); };
  }
  // section 4, 3D printing: add the buildings to the print files (off by default)
  if (state.massing) {
    const printable = drawn && plan.items.length > 0;
    slot.innerHTML = `<label class="check"${printable ? '' : ` title="${esc(reason || t('dc.print.none'))}"`}><input type="checkbox" name="dcPrint"${printable ? '' : ' disabled'}${state.dcPrint && printable ? ' checked' : ''}> ${t('dc.print')}</label>
      ${printable ? '' : `<p class="hint">${esc(reason || t('dc.print.none'))}</p>`}`;
    const pr = slot.querySelector('[name=dcPrint]');
    pr.onchange = () => { state.dcPrint = pr.checked; refreshCaption(); };
  }
}

// A layer as the screen names it. The print's Power layer is four rows on
// screen (JC 26 Nov 2026; substations apart, JC 2 Dec 2026): Electricity
// Generation, Storage, Substations and Transmission, each in the power colour;
// layers.json keeps "Power" for the print files.
const ELECTRICITY = ['generation', 'storage', 'substations', 'transmission'];
function screenLayer(id) {
  if (ELECTRICITY.includes(id)) {
    const P = state.layers.power;
    return { ...P, id, swatch: 'power', name: t(`layer.${id}`), why: `${t(`layer.${id}.why`)} ${t('layer.power.print')}` };
  }
  return state.layers[id];
}
// The electricity rows a model has: a group with features in the model, or
// (generation, transmission) with turbines or pylons among the site's 3D props.
function electricityRows(model) {
  const n = model.report.powerGroups || {}, P = state.bundle?.props;
  return ELECTRICITY.filter(g => n[g] > 0 || (g === 'generation' && P?.turbines?.length) || (g === 'transmission' && P?.supports?.length));
}

// What the Anthropogenic relief needs to turn the height grid back into metres.
const reliefOf = (model, opts) => ({ base: opts.base, zExag: opts.zExag, minM: model.report.elevation.minM });

// The disclosed exaggeration is always what is on screen: the model's own
// factor times the studio's "extra height" (which also scales buildings).
function exaggerationText() {
  const k = scene?.view.heightScale ?? 1, { zExag, buildingExag } = state.model.opts;
  return scaleText(zExag * k, buildingExag * k);
}
// How the buildings' heights are known, for every caption and print file.
// "Accuracy and age": a record for each layer this area has, on or off.
function showAccuracy(modelLayers) {
  const b = state.bundle, box = $('accuracy'), H = state.model.model.report.buildingHeights?.sources || {}, n = Object.values(H).reduce((a, v) => a + v, 0);
  $('accuracy-panel').hidden = !state.quality;
  if (!state.quality) return;
  const id = state.site?.properties?.id || b?.site, ctx = bundleContext(b, state.surveyShares?.sites[id], state.region);
  ctx.assumed.buildings = n ? ((H.storeys || 0) + (H.assumed || 0)) / n : null;
  const R = qualityRecords(state.quality, ctx), site = siteRows(siteSections(b), state.siteRegistry).map(r => r.id);
  const ids = [...modelLayers.map(k => (ELECTRICITY.includes(k) ? 'power' : k)), 'landcover', ...(state.boundary ? ['red_line'] : []), ...(b?.props?.trees?.count ? ['trees'] : []), ...(b?.woodland ? ['woodland'] : []),
    ...(b?.subsurface?.walls ? ['geology', 'boreholes'] : []), ...(b?.context ? ['surroundings'] : []), ...(b?.water?.supply_catchments ? ['supply_catchments'] : []), ...(b?.water?.surface_water ? ['surface_water'] : []),
    ...(b?.pollution?.spri ? ['spri'] : []), ...(b?.pollution?.naei ? ['naei'] : []), ...(state.records?.length ? ['environment'] : []), ...site];
  box.textContent = '';
  for (const k of new Set(ids)) {
    const r = R[k]; if (!r) continue;
    const d = document.createElement('details'), sum = document.createElement('summary'), dl = document.createElement('dl');
    sum.textContent = spell(r.name); d.append(sum, dl); d.dataset.layer = k;
    for (const [term, text, link] of qualityRows(r)) {
      const dt = document.createElement('dt'), dd = document.createElement('dd');
      dt.textContent = term; dd.textContent = spell(text);
      if (link) { const a = document.createElement('a'); a.href = link; a.textContent = 'source'; a.rel = 'noopener'; dd.append(' (', a, ')'); }
      dl.append(dt, dd);
    }
    box.append(d);
  }
}
const heightsLine = () => state.model?.model.report.buildingHeights?.text || '';
function sourcesText(withWater = true) {
  const sat = surfaceAttribution(), w = state.bundle?.water;
  // screen only (print files use their own fixed sources): the water layers, while shown
  // (the offline viewer adds these itself, as its layers are switched)
  const water = withWater ? [scene?.supplyOn && w?.supply_catchments?.attribution, scene?.runoffOn && w?.surface_water?.attribution, scene?.spriOn && state.bundle?.pollution?.spri?.attribution, scene?.emisOn && state.bundle?.pollution?.naei?.attribution,
    ...(state.records?.length && scene ? recordsAttribution(state.records, scene.recordsShown) : []), ...(scene ? siteAttribution(state.siteRows || [], scene.siteShown) : [])] : [];
  if (withWater && scene?.lidarMode) return scene.lidar.doc.attribution;
  return [elevAttr(), `Map data ${OSM_ATTR}`, sat, ...water].filter(Boolean).join('; ');
}
function printColourMap() {
  const preset = state.presets[$('options').elements.preset.value];
  const map = {};
  for (const o of preset.objects) for (const l of o.layers) map[l] = o.colour;
  return map;
}
const lidarLine = () => (!scene?.lidarMode ? null : lidarLegend() ? t('screening.caption', { note: lidarLegend().note }) : t('lidar.caption', { years: lidarEntry().survey_years.replace('-', ' to ') }));
function refreshCaption() {
  if (!state.model) return;
  if (scene?.lidarMode) { $('caption').textContent = `${captionText(state.model.opts, state.model.form, { heights: '' })} ${lidarLine()}`; return; }
  const counts = state.model.model.report.counts;
  $('caption').textContent = captionText(state.model.opts, state.model.form) + ` Counts: ${counts.buildings} buildings, ${counts.receptors} schools, care or community buildings, ${counts.roads} roads.`
    + (scene && lookNote(scene) ? ` ${lookNote(scene)}.` : '')
    + (scene && geologyNote(scene) ? ` ${geologyNote(scene)}. ${geologyCounts()}` : '')
    + (dcCaption() ? ` ${dcCaption()}` : '')
    + (scene && waterLegend() ? ` ${waterLegend()}` : '')
    + (scene && pollutionLegend() ? ` ${pollutionLegend()}` : '')
    + (siteLegendLine() ? ` ${siteLegendLine()}` : '')
    + (state.dcPrint && state.dcPlan?.items.length ? ` ${t('dc.print.note')}` : '');
}

// Counts for the on-page caption when the geology or pits are shown (from the bundle).
function geologyCounts() {
  const g = scene.geology, G = g?.instance; if (!g?.sub) return '';
  const c = subsurfaceCounts(g.sub, legendModel(g.sub, { Wm: G?.Wm, Hm: G?.Hm }));
  const n = Object.values(c.wall_samples).reduce((a, b) => a + b, 0);
  return `BGS records: ${n} geology samples along the walls (every ${c.sample_step_m} m); ${c.pits.coal} coal-mine, ${c.pits.unknown} unknown-type and ${c.pits.quarry} quarry points (BritPits); ${c.boreholes_on_walls} of ${c.boreholes_in_bundle} boreholes drawn on the walls; ${c.mine_plans} mine plan${c.mine_plans === 1 ? '' : 's'} matched.`;
}
function captionText(opts, form, { print = false, heights = heightsLine() } = {}) {
  // Print files state the model's own exaggeration; the studio's extra height is view-only.
  const exag = print ? scaleText(opts.zExag, opts.buildingExag) : exaggerationText();
  const src = print ? [elevAttr(), `Map data ${OSM_ATTR}`].join('; ') : sourcesText();
  let s = `${state.name || 'Terrain model'}. ${exag}. ${heights ? `${heights}. ` : ''}${src}. Generated ${new Date().toISOString().slice(0, 10)}.`;
  return s;
}

function altText(model, osm) {
  const f = model.report.features;
  const n = (layer, pred = () => true) => Object.entries(f[layer] || {}).filter(([k]) => pred(k)).reduce((s, [, v]) => s + v, 0);
  return `3D model of ${state.name || 'the chosen area'}. ${exaggerationText()}. ` +
    `${model.report.counts.buildings + model.report.counts.receptors} buildings, ` +
    `${n('power', k => k.startsWith('substation'))} substations, ${n('power', k => k.startsWith('line'))} high-voltage lines, ` +
    `${n('residues')} industrial residue features, ${n('rail', k => /disused/.test(k))} disused railways.`;
}

// ---------------- Surface: land cover, contours or satellite ----------------
// A New York bundle's NLCD land cover, the ground of the land-cover drape (MODELLED).
const nlcdGround = () => (hasNlcd(state.bundle?.landcover) ? { landcover: state.bundle.landcover, bbox: state.bundle.bbox } : null);
// The drape's credit: the table's, or for a baked photograph the bundle's.
function surfaceAttribution() {
  const S = SURFACES[state.surface];
  if (state.surface === 'landcover' && nlcdGround()) return state.bundle.landcover.attribution;
  return S?.fromBundle ? state.bundle?.imagery?.[S.fromBundle]?.attribution || null : S?.attribution;
}
for (const [id, s] of Object.entries(SURFACES)) $('surface').append(new Option(s.label, id, id === state.surface, id === state.surface));
// The LiDAR surface on its own, and the Visual screening view (JC, 24 Dec 2026): scene.showLidar, with the site's
// files fetched the first time either is shown. Everything else is hidden, not switched off.
const lidarEntry = () => (state.bundle && state.site ? state.lidarSites?.[state.bundle.site] || null : null);
let screeningOn = false;
const lidarReach = () => { const e = lidarEntry(); return t(e.circle ? 'screening.circle' : 'screening.box', { km: Math.round(e.reach_km) }); };
function mountLidar(model, opts) {
  const entry = lidarEntry(), relief = reliefOf(model, opts); screeningOn = false;
  for (const o of $('surface').options) if (SURFACES[o.value]?.lidar) o.hidden = o.disabled = !entry;
  scene.setLidar(entry && (async () => {
    const [{ createLidarSurface }, doc] = await Promise.all([import('./scene/lidar-surface.js'), loadLidar(entry)]);
    return createLidarSurface({ doc, image: loadPicture, grid: model.grid, relief, maxTexture: scene.renderer.capabilities.maxTextureSize, light: matchMedia('(pointer: coarse)').matches && Math.min(screen.width, screen.height) < 600 });
  }), { circle: !!entry?.circle && entry.screen });
}
async function syncLidar() {
  const key = document.querySelector('[data-screening-key]'), note = $('surface-note'), S = state.surface === 'lidar', mode = screeningOn ? 'screening' : S ? 'lidar' : null;
  const say = (text, error = false) => { if (screeningOn && key) { key.hidden = false; key.innerHTML = `<p class="hint${error ? ' error' : ''}" role="status">${esc(text)}</p>`; } else if (S) note.textContent = text; };
  if (key && !screeningOn) { key.hidden = true; key.textContent = ''; }
  if (mode && !scene.lidar) say(t('screening.loading'));
  try { if (!await scene.showLidar(mode)) return; }
  catch (err) { console.error(err); say(t('screening.error', { message: err.message }), true); return; }
  const doc = scene.lidar?.doc;
  if (S) note.textContent = t('lidar.note', { years: lidarEntry().survey_years.replace('-', ' to '), reach: lidarReach() });
  if (screeningOn && key) {
    key.hidden = false;
    key.innerHTML = `<p class="hint">${esc(t('screening.why', { reach: lidarReach() }))}</p><p><strong>${esc(t('screening.legend'))}</strong></p>${doc.screen.screened.legend.map(c =>
      `<div class="sw-row"><span class="swatch" style="background:${c.colour}"></span>${esc(c.name)}</div>`).join('')}<p class="hint">${esc(doc.screen.screened.note)}</p>`;
  }
  refreshCaption(); studio.renderLegend();
}
const drapedSurface = () => (state.surface === 'lidar' ? state.surfaceBefore || 'landcover' : state.surface);
function showScreening(on) { if (on === screeningOn && !on) return; screeningOn = on; syncLidar(); }
// While the LiDAR surface is on its own, captions and legends name it and nothing else.
const lidarLegend = () => (scene?.lidarMode === 'screening' ? scene.lidar.doc.screen.screened : null);
async function applySurface(id) {
  const { model, osm, opts, form } = state.model;
  const note = $('surface-note'), was = state.surface;
  state.surface = id;
  if (id === 'lidar') { state.surfaceBefore = was === 'lidar' ? state.surfaceBefore : was; note.textContent = ''; return syncLidar(); }
  if (was === 'lidar') syncLidar();
  const roads = state.layers.roads.colour_screen;
  // Dark roads disappear into a photograph; draw them light over satellite.
  scene.setScreenColours({ roads: isPhoto(id) ? '#f2f2f2' : roads });
  try {
    if (id === 'landcover') {
      scene.setDrape(state.drape = landcoverCanvas(model.grid, osm.features, { nlcd: nlcdGround() }), 'landcover');
      note.textContent = '';
    } else if (id === 'contours') {
      const c = contourCanvas(model.grid, state.model.elev);
      scene.setDrape(state.drape = c.canvas, 'contours');
      note.textContent = `Contours every ${c.interval} m; heavier line every ${c.indexInterval} m. Drawn from the elevation data used for the model.`;
    } else {
      const S = SURFACES[id];
      note.textContent = S.fromBundle ? 'Drawing the aerial photograph…' : 'Loading satellite imagery from EOX…';
      const img = S.fromBundle
        ? await bundleImageryCanvas(state.bundle?.imagery?.[S.fromBundle], state.bundle?.bbox, state.bbox, model.grid)
        : await imageryCanvas(id, state.bbox, model.grid);
      if (state.surface !== id || state.model?.model !== model) return;   // the choice changed while loading
      scene.setDrape(state.drape = img, id);
      note.textContent = SURFACES[id].note;
    }
  } catch (err) {
    note.textContent = `${id === 'contours' ? 'Contours' : 'Satellite imagery'} could not be ${id === 'contours' ? 'drawn' : 'loaded'} (${err.message}). Showing land cover instead.`;
    state.surface = 'landcover'; $('surface').value = 'landcover';
    scene.setScreenColours({ roads });
    scene.setDrape(state.drape = landcoverCanvas(model.grid, osm.features, { nlcd: nlcdGround() }), 'landcover');
  }
  refreshCaption();
}
$('surface').onchange = e => applySurface(e.target.value);


// ---------------- Step 4: download ----------------
// Seed for the Guthrie brushwork: the curated site's id, else the area name.
function siteSeed() { return (state.site && $('site-select').value) || slug(); }
function slug() { return (state.name || 'terrain').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'terrain'; }
function save(blob, name) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name;
  document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

// Print files are at true height unless this is ticked: then buildings lower than one
// 0.2 mm layer are raised to it, and the base label, caption and file say so. On screen nothing changes.
const LAYER_MM = 0.2;
const layerMetres = () => Math.ceil(LAYER_MM / state.model.model.grid.mmPerM * 10) / 10;
function showRaise() {
  const m = layerMetres(), n = state.model.model.report.buildingHeights.heights.filter(h => h * state.model.opts.buildingExag < m).length;
  $('raise-low-label').textContent = t('print.raise', { m }); $('raise-low').disabled = !n; if (!n) $('raise-low').checked = false;
  $('raise-low-hint').textContent = n ? t('print.raise.hint', { m, n: n.toLocaleString('en-GB') }) : t('print.raise.none');
}
// Woodland is offered only where the site's bundle has a canopy; areas drawn by the user have none.
function showWoodland() {
  const w = state.bundle?.woodland; $('woodland-row').hidden = !w; if (!w) $('woodland').checked = false;
  $('preset').querySelector('[value=woodland]').hidden = !w; if (!w && $('preset').value === 'woodland') $('preset').value = 'power-and-place';
  if (w) $('woodland-hint').textContent = [w.pct_modelled < 100 ? t('print.woodland.hint', { years: w.years.map(y => y.replace('-', '–')).join(', ') }) : '', w.pct_modelled ? t('print.woodland.modelled', { pct: w.pct_modelled }) : ''].filter(Boolean).join(' ');
}
function printModel() {
  const { model, opts, elev, osm } = state.model, raise = $('raise-low').checked, wood = $('woodland').checked && state.bundle?.woodland;
  if (!raise && !wood) return model;
  const m = layerMetres(), labels = raise && opts.labels ? [opts.labels[0], opts.labels[1], [t('print.raise.label', { m }), 3.6], ...opts.labels.slice(2)] : opts.labels;
  return buildModel({ bbox: state.bbox, elev, osm, opts: { ...opts, ...(raise ? { buildingMinM: m } : {}), woodland: decodeWoodland(wood), labels } });
}
// What a print file says about its woodland, and whose data it is.
const woodlandLine = (model, opts) => (model.report.woodland ? ` ${model.report.woodland.text}${opts.zExag === 1 ? '' : `. ${t('print.woodland.scale')}`}. ${state.bundle.woodland.attribution}` : '');
$('dl-3mf').onclick = async () => {
  const { opts, form } = state.model;
  const btn = $('dl-3mf'); btn.disabled = true;
  try {
    const model = printModel();
    const preset = state.presets[$('options').elements.preset.value];
    const parts = printObjects(model, preset).map(o => ({ ...o }));
    // Proposed data-centre buildings, only when asked for (otherwise the file is unchanged).
    const dcMesh = state.dcPrint && state.dcPlan?.items.length ? datacentrePrintMesh(state.dcPlan) : null;
    if (dcMesh) {
      const host = parts.find(o => o.layers.includes('buildings')) || parts.at(-1);
      host.mesh = nudgeDuplicates(concat([host.mesh, dcMesh]));
    }
    const blob = await write3MF({
      title: state.name || 'Terrain model', parts,
      metadata: {
        Designer: 'Hyperscale Landscapes (browser)',
        Description: captionText(opts, form, { print: true, heights: model.report.buildingHeights.text }) + woodlandLine(model, opts) + (dcMesh ? ` ${t('dc.print.note')} ${dcCaptionLine(state.massing, state.dcPlan, { zExag: opts.zExag, inPrint: true, region: state.region })}` : ''),
        Copyright: `${elevAttr()}; Map data ${OSM_ATTR}`,
        LicenseTerms: 'Map data ODbL 1.0',
        CreationDate: new Date().toISOString().slice(0, 10),
      },
    });
    save(blob, `${slug()}-${preset.id}.3mf`);
  } finally { btn.disabled = false; }
};
$('dl-stl').onclick = () => {
  const model = printModel();
  const ids = ['terrain', 'water', 'buildings', 'receptors', 'roads', 'rail', 'railDisused', 'power', 'residues', 'woodland'];
  const meshes = ids.map(i => model.layers[i]);
  if (state.dcPrint && state.dcPlan?.items.length) meshes.push(datacentrePrintMesh(state.dcPlan));   // only when asked for
  save(writeSTL(meshes, `Hyperscale Landscapes: ${state.name}`.slice(0, 79)), `${slug()}.stl`);
};
$('dl-viewer').onclick = async () => {
  const { model, opts, form } = state.model;
  const btn = $('dl-viewer'), info = $('viewer-info');
  btn.disabled = true; info.textContent = 'Packing the viewer…';
  try {
    const colours = Object.fromEntries(Object.values(state.layers).map(l => [l.id, l.colour_screen]));
    colours.railDisused = state.layers.rail.colour_screen_disused;
    const hasProps = !!(state.bundle?.props?.turbines?.length || state.bundle?.props?.supports?.length);
    const shown = ['terrain', 'water', 'buildings', 'roads', 'rail', ...electricityRows(model), 'residues', 'receptors']
      .filter(id => ELECTRICITY.includes(id) || model.layers[id]?.indices.length);
    const legend = shown.map(id => { const L = screenLayer(id); return { id, swatch: L.swatch, name: L.name, colour: L.colour_screen, why: L.why }; });
    const { w, h } = bboxSizeKm(state.bbox);
    const caption = captionLines({ name: state.name, exaggeration: scaleText(opts.zExag, opts.buildingExag), sources: sourcesText(false), legend: boundaryLegend(), land: siteNote()?.short, heights: heightsLine() });
    const blob = await buildViewer({
      model, legend, colours, printColours: printColourMap(), caption, zExag: opts.zExag, slug: slug(),
      seed: siteSeed(), view: { look: scene.view.look, rich: scene.view.rich, brushwork: scene.view.brushwork, relief: scene.view.relief, crowns: scene.view.crowns, mist: { ...scene.view.mist }, contours: scene.view.contours, ctx: state.ctxView, labels: scene.labelsOn,
        water: waterView(), runoffOpacity: scene.runoffOpacity, spri: spriView(), naei: naeiView(), records: [...scene.recordsShown], layers: siteView(), siteOpacity: { ...(scene.siteOpacity || {}) } },
      relief: reliefOf(model, opts),
      props: state.bundle?.props || null, subsurface: state.bundle?.subsurface || null,
      water: scotWater() ? { section: state.bundle.water, layers: state.layers.water?.sublayers || null } : null,
      pollution: scotPollution() ? { section: state.bundle.pollution, layers: state.layers.pollution?.sublayers || null, breaks: state.naeiBreaks } : null,
      records: usRecords(state.bundle), sites: siteSections(state.bundle) ? { sections: await embedImages(siteSections(state.bundle), fetchDataURL), registry: state.siteRegistry.map(r => ({ ...r, name: spell(r.name), why: spell(r.why) })) } : null,
      context: state.bundle?.context ? { ...state.bundle.context, model_bbox: state.bundle.bbox } : null,
      detail: state.bundle?.detail || null, coastlines: state.model.osm.coastlines || [],
      datacentre: state.dcPlan || model.vectors?.boundary ? { plan: state.dcPlan, on: !!state.dcOn, boundaryOn: state.boundaryOn !== false,
        caption: state.dcPlan ? dcCaptionLine(state.massing, state.dcPlan, { zExag: opts.zExag, region: state.region }) : '',
        text: { toggle: t('dc.toggle'), toggleWhy: t('dc.toggle.why'), why: t('dc.why'), boundary: t('dc.boundary'), boundaryWhy: t('dc.boundary.why') } } : null,
      survey: state.bundle?.survey_points ? await loadSurveyPoints(state.bundle) : null,
      eyelevel: await eyePack(), text: { ...Object.fromEntries([...EXTRAS_KEYS, ...GEOLOGY_TEXT_KEYS].map(k => [k, t(k)])), ...(hasEyeLevel() ? Object.fromEntries(Object.entries(stringsWith('eye.')).map(([k, v]) => [k, spell(v)])) : {}) },
      sub: `${state.bbox.minLat.toFixed(3)}–${state.bbox.maxLat.toFixed(3)}°N, ${Math.abs(state.bbox.maxLon).toFixed(3)}–${Math.abs(state.bbox.minLon).toFixed(3)}°W · ${regionInfo(state.region).units === 'us' ? `${(w / 1.609344).toFixed(1)} × ${(h / 1.609344).toFixed(1)} mi (${w.toFixed(1)} × ${h.toFixed(1)} km)` : `${w.toFixed(1)} × ${h.toFixed(1)} km`} · from the ${opts.printSize} mm print model`,
      drape: state.drape, drapeKind: drapedSurface(),      // the offline viewer has no LiDAR surface: it gets the one chosen before
      alt: draftAlt({ name: state.name, report: model.report, exaggeration: scaleText(opts.zExag, opts.buildingExag), surface: SURFACES[drapedSurface()].label.toLowerCase() }),
    });
    save(blob, `${slug()}-viewer.html`);
    const mb = blob.size / 1e6;
    info.textContent = `${mb.toFixed(1)} MB${mb > 8 ? ' (large for email: choose a smaller area or a smaller print size)' : ' (fine to email)'}.`;
  } catch (err) { console.error(err); info.textContent = `Could not build the viewer: ${err.message}`; }
  finally { btn.disabled = false; }
};
// Water layers: GeoJSON and a provenance manifest, generated from the bundle (screen-side artefacts).
const waterShown = () => ({ supply: !!scene?.supplyOn, runoff: !!scene?.runoffOn });
$('dl-water-geojson').onclick = () => {
  const gj = waterGeoJSON(state.bundle.water, state.bundle.bbox || state.bbox, { name: state.name });
  save(new Blob([JSON.stringify(gj)], { type: 'application/geo+json' }), `${slug()}-water.geojson`);
};
$('dl-water-manifest').onclick = () => {
  const m = waterManifest(state.bundle.water, { name: state.name, bbox: state.bundle.bbox || state.bbox, shown: waterShown() });
  save(new Blob([JSON.stringify(m, null, 2)], { type: 'application/json' }), `${slug()}-water-manifest.json`);
};
// Pollution layers: a provenance manifest and a CSV of SPRI releases and NAEI cells, generated from the bundle.
$('dl-pollution-csv').onclick = () => save(new Blob([pollutionCSV(state.bundle.pollution)], { type: 'text/csv' }), `${slug()}-pollution.csv`);
$('dl-pollution-manifest').onclick = () => {
  const e = scene.emissions;
  const m = pollutionManifest(state.bundle.pollution, { name: state.name, bbox: state.bundle.bbox || state.bbox, shown: { spri: !!scene.spriOn, naei: !!scene.emisOn },
    spriSelection: scene.spriSelection, naeiView: e ? { code: e.code, mode: e.mode, opacity: e.opacity } : null, shared: state.naeiBreaks });
  save(new Blob([JSON.stringify(m, null, 2)], { type: 'application/json' }), `${slug()}-pollution-manifest.json`);
};
function showPollutionDownloads() {
  $('pollution-downloads').hidden = !scotPollution();
  $('records-downloads').hidden = !state.records?.length;
  $('ring-downloads').hidden = !state.bundle?.detail;
  showDataDownloads();
}
// Detail ring: a provenance manifest, generated from the bundle.
$('dl-ring-manifest').onclick = () => save(new Blob([JSON.stringify(ringManifest(state.bundle.detail, { name: state.name, bbox: state.bundle.bbox, context: state.bundle.context, shown: scene.detailOn && !!scene.contextInfo?.()?.detail }), null, 2)], { type: 'application/json' }), `${slug()}-detail-ring-manifest.json`);
// New York records (TRI, NEI, EIA-860, DEC): a CSV, a GeoJSON and a manifest, generated from the bundle.
$('dl-records-csv').onclick = () => save(new Blob([recordsCSV(state.records)], { type: 'text/csv' }), `${slug()}-records.csv`);
$('dl-records-geojson').onclick = () => save(new Blob([JSON.stringify(recordsGeoJSON(state.records, state.bundle, { name: state.name }))], { type: 'application/geo+json' }), `${slug()}-records.geojson`);
$('dl-records-manifest').onclick = () => save(new Blob([JSON.stringify(recordsManifest(state.records, { name: state.name, bbox: state.bundle.bbox, shown: scene.recordsShown }), null, 2)], { type: 'application/json' }), `${slug()}-records-manifest.json`);
function showWaterDownloads() {
  $('water-downloads').hidden = !(state.bundle?.water?.supply_catchments || state.bundle?.water?.surface_water);
  showDataDownloads();
}
// Step 4, Data: the JSON, GeoJSON and CSV files, shown when the site has any.
function showDataDownloads() {
  const any = ['water-downloads', 'pollution-downloads', 'records-downloads', 'ring-downloads', 'geology-downloads'].some(id => !$(id).hidden);
  $('data-h').hidden = $('data-downloads').hidden = $('data-hint').hidden = !any;
}
// Legends (step 3): geology, night lights, pollution and environmental quality; the panel shows when any has something.
function showLegends() {
  $('legends-panel').hidden = $('geology-legend').hidden && $('lights-legend').hidden && $('pollution-legend').hidden && $('environment-legend').hidden;
}
// ---------------- Cross-section ----------------
$('section-draw').onclick = () => {
  if (!state.model) return;
  picker.setMode('section'); $('draw-finish').hidden = false;
  $('section-status').textContent = 'Click points along the line on the map, then press "Finish" under the drawing tools.';
  $('map').scrollIntoView({ behavior: 'smooth', block: 'center' });
};
function sectionCaption(vex) {
  return captionLines({ name: state.name,
    exaggeration: vex === 1 ? 'Profile at true vertical scale (not exaggerated)' : `Profile height exaggerated ×${vex}`,
    sources: [elevAttr(), `Map data ${OSM_ATTR}`].join('; ') });
}
function drawSection(line) {
  $('draw-finish').hidden = true;
  const { model, osm, opts, elev } = state.model;
  const sec = computeSection({ line, bbox: state.bbox, elev, osm });
  state.section = sec;
  renderSection();
  $('section-panel').open = true;
  $('section-panel').scrollIntoView({ behavior: 'smooth' });
  const n = sec.items;
  $('section-status').textContent = `${(sec.length / 1000).toFixed(2)} km; crosses ${n.buildings.length} buildings, ${n.points.length} roads, railways, watercourses or power lines.`;
}
async function renderSection() {
  if (!state.section) return;
  const fontCSS = await fontFaceCSS();
  const vex = +$('section-vex').value;
  state.sectionSVG = sectionSVG(state.section, { vex, caption: sectionCaption(vex), fontCSS });
  $('section-figure').innerHTML = state.sectionSVG;
  $('section-svg').disabled = $('section-png').disabled = false;
}
$('section-vex').onchange = renderSection;
$('section-svg').onclick = () => save(new Blob([state.sectionSVG], { type: 'image/svg+xml' }), `${slug()}-section.svg`);
$('section-png').onclick = async () => save(await svgToPNG(state.sectionSVG, 2), `${slug()}-section.png`);

// A shared link naming a curated site opens it and builds the model.
if (pendingView.site) {
  const entry = SITES.find(s => s.id === pendingView.site);
  if (entry) { await chooseSite(entry); $('options').requestSubmit(); }
}

window.__app = state;   // for debugging and automated checks
Object.defineProperty(window, "__studio", { get: () => studio });
Object.defineProperty(window, "__eye", { get: () => eyeMode });
Object.defineProperty(window, "__scene", { get: () => scene });
window.__picker = picker;

// "Fetching map features… 42% (host)", or the MB received when the server
// sends no length (common for Overpass), or "waiting" while the query runs.
function featureStatus({ host, phase, received, fraction }) {
  const base = t('build.loading.features');
  if (phase === 'waiting') return `${base} ${t('build.loading.waiting', { host })}`;
  if (fraction != null) return `${base} ${Math.floor(fraction * 100)}% (${host})`;
  return `${base} ${t('build.loading.received', { mb: (received / 1048576).toFixed(1) })} (${host})`;
}
