// Runtime of the downloadable offline viewer (one self-contained HTML file,
// after JC's Mossmorran viewer). It reads the model from the
// #terrain-data script tag, decodes the gzipped geometry, and uses the same
// scene, studio and caption code as the web app.
import { createScene, landcoverIn, layerSwatch } from 'hl/scene';
import { mountEyeLevel } from 'hl/eyelevel-ui';
import { mountStudio, geologyNote, lookNote } from 'hl/studio';
import { mountExtras, mountScaleRow, groupLayers, whyButton, whyBox, wireWhy, contextViewValue, DEFAULT_CONTEXT_VIEW } from 'hl/extras';
import { parseView, urlWriter } from 'hl/urlstate';
import { PALETTES } from 'hl/palettes';
import { scaleText } from 'hl/caption';
import { setGeologyText } from 'hl/export/walls';
import { supplyCaption } from 'hl/water-supply-math';
import { surfaceCaption } from 'hl/surface-water-math';
import { spriCaption } from 'hl/pollution-pins-math';
import { recordLayers, recordsAttribution, recordsCaption } from 'hl/record-pins-math';
import { emissionsCaption } from 'hl/emissions-drape-math';
import { siteAttribution, siteCaption, siteRows } from 'hl/site-layers-math';

const D = JSON.parse(document.getElementById('terrain-data').textContent);
const $ = id => document.getElementById(id);

// ---- geometry: base64 -> gzip -> typed arrays (layout: name -> [offset, bytes, type])
const bin = Uint8Array.from(atob(D.geom), c => c.charCodeAt(0));
const buf = await new Response(new Blob([bin]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
const T = { float32: Float32Array, uint32: Uint32Array };
const arr = k => { const [o, n, t] = D.layout[k]; const C = T[t]; return new C(buf, o, n / C.BYTES_PER_ELEMENT); };
const layers = {}, screen = {};
for (const id of D.layers) layers[id] = { positions: arr(`${id}_p`), indices: arr(`${id}_i`) };
for (const id of D.screen || []) screen[id] = { positions: arr(`screen:${id}_p`), indices: arr(`screen:${id}_i`) };
const json = k => (D.layout[k] ? JSON.parse(new TextDecoder().decode(new Uint8Array(buf, D.layout[k][0], D.layout[k][1]))) : null);
const vectors = json('vectors');
// site extras (props, geology walls, pits), as in the web app
const heights = D.layout.heights ? arr('heights') : null, waterFill = D.layout.waterFill ? arr('waterFill') : null, propsData = json('props'), subsurface = json('subsurface'), contextData = json('context'), detailData = json('detail');
const waterPack = json('water'), waterData = waterPack?.section || null;
const polPack = json('pollution'), polData = polPack?.section || null;
const eyePack = json('eyelevel');
const recPack = json('records'), recLayers = recordLayers(recPack);   // New York record pins
const sitePack = json('sites'), siteLayerRows = siteRows(sitePack?.sections, sitePack?.registry);

// ---- scene
const scene = createScene($('view'));
const drape = D.drape ? await new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = D.drape; }) : null;
const landcover = drape && toCanvas(drape);
scene.setModel({ layers, colours: D.colours, grid: D.grid, landcover, drapeKind: D.drapeKind, vectors, screen, seed: D.seed ?? D.slug,
  heights, relief: D.relief || null, waterFill });
if (D.layout.survey) scene.setSurvey(() => new Uint8Array(buf, D.layout.survey[0], D.layout.survey[1]), () => refreshCaption());
function toCanvas(img) { const c = document.createElement('canvas'); c.width = img.naturalWidth; c.height = img.naturalHeight; c.getContext('2d').drawImage(img, 0, 0); return c; }

// ---- panel: title, layers, studio, caption
document.title = D.caption.title;
$('title').textContent = D.caption.title;
$('sub').textContent = D.sub;
setGeologyText(D.text);      // the geology legend's closing note (packed with the other strings)
const ul = $('layers');
for (const L of D.legend) {
  const li = document.createElement('li');
  li.innerHTML = `<label class="check"><input type="checkbox" checked data-layer="${L.id}"><span class="swatch" data-swatch="${L.swatch || L.id}" data-screen="${L.colour}" style="background:${L.colour}"></span>${L.name}${whyButton(D.text?.['preview.why'] ?? 'Why this matters')}</label>
    ${whyBox(`<p>${L.why}</p>`)}`;
  ul.append(li);
}
ul.querySelectorAll('input').forEach(i => { i.onchange = () => scene.setVisible(i.dataset.layer, i.checked); });
wireWhy(ul);
const text = (k, vars = {}) => Object.entries(vars).reduce((s, [a, v]) => s.replaceAll(`{${a}}`, v), D.text?.[k] ?? k);

const exag = () => {
  const k = scene.view.heightScale;
  return k === 1 ? D.caption.disclosure : scaleText(D.zExag * k, k);
};
// The water layers' caption line and attributions follow the layer switches, as in the web app.
const waterLine = () => [supplyCaption(waterData?.supply_catchments, scene.supplyOn), surfaceCaption(waterData?.surface_water, scene.runoffOn)].filter(Boolean).join(' ') || null;
// The pollution layers' caption lines (SPRI and NAEI kept apart), as in the web app.
const polLine = () => [spriCaption(polData?.spri, scene.spriSelection, !!scene.spriOn),
  recLayers.length ? recordsCaption(recLayers, scene.recordsShown) : null,
  emissionsCaption(polData?.naei, scene.emissions?.code, !!scene.emisOn, { mode: scene.emissions?.mode, classes: (scene.emissions?.breaks.length ?? 4) + 1 })].filter(Boolean).join(' ') || null;
const sources = () => [D.caption.sources, scene.supplyOn && waterData?.supply_catchments?.attribution, scene.runoffOn && waterData?.surface_water?.attribution,
  scene.spriOn && polData?.spri?.attribution, scene.emisOn && polData?.naei?.attribution,
  ...(recLayers.length ? recordsAttribution(recLayers, scene.recordsShown) : []), ...siteAttribution(siteLayerRows, scene.siteShown)].filter(Boolean).join('; ');
const siteLine = () => siteCaption(siteLayerRows, scene.siteShown);
const caption = () => { const w = waterLine(), p = polLine(), s = siteLine(); return { ...D.caption, sources: sources(), ...(w ? { water: w } : {}), ...(p ? { pollution: p } : {}), ...(s ? { site: s } : {}), disclosure: exag(), top: D.caption.top.replace(D.caption.disclosure, exag()) }; };
const spriView = () => { const s = scene.spriSelection; if (!scene.spriOn) return null; return s ? { on: true, year: s.year === polData?.spri?.latest_year ? undefined : s.year, medium: s.medium, pollutant: s.pollutant, labels: scene.spriLabelsOn } : { on: true }; };
const naeiView = () => (scene.emisOn && scene.emissions ? { on: true, pollutant: scene.emissions.code, mode: scene.emissions.mode, opacity: scene.emissions.opacity } : null);
const waterView = () => [scene.supplyOn && 'supply', scene.runoffOn && 'runoff'].filter(Boolean).join(',');
// Shareable view: ?style=&az=&el= (camera angles), read on load and kept up
// to date as the view changes.
let ctxView = null, eye = null;
const writeUrl = urlWriter(() => { const a = scene.cameraAngles(); return { style: scene.view.look, az: a.az, el: a.el, ctx: ctxView, labels: scene.labelsOn, water: waterView(), spri: spriView(), naei: naeiView(), layers: [...scene.siteShown].join(','), eye: eye?.on ? eye.state : null, dc: scene.datacentreInfo?.() ? !!scene.datacentreOn : undefined }; });
const v0 = parseView(location.search);
// The pollution layers' starting state: the link's, else as the web app had them when the viewer was made.
function pollutionStart() {
  const sp = v0.spri ?? D.view?.spri ?? null, na = v0.naei ?? D.view?.naei ?? null;
  const sel = sp ? Object.fromEntries(Object.entries({ year: sp.year, medium: sp.medium || 'all', pollutant: sp.pollutant || 'all' }).filter(([, v]) => v != null)) : null;
  return { spriOn: !!sp, spriSelection: sel, spriLabels: sp?.labels !== false,
    naeiOn: !!na, naeiView: na ? { pollutant: na.pollutant, mode: na.mode, opacity: na.opacity } : null };
}
function refreshCaption() {
  if (eye?.on && eye.eye.look !== scene.view.look) eye.setLook(scene.view.look);
  const notes = [lookNote(scene), geologyNote(scene)].filter(Boolean).join(' · ');
  const w = [waterLine(), polLine(), siteLine()].filter(Boolean).join(' ');
  $('attr').textContent = sources();
  $('caption').textContent = `${exag()}. ${D.caption.heights ? `${D.caption.heights} ` : ''}${sources()}. ${D.caption.footer}${notes ? ` · ${notes}` : ''}.${w ? ` ${w}` : ''}`; writeUrl();
  document.querySelectorAll('.swatch[data-swatch]').forEach(s => { s.style.background = layerSwatch(s.dataset.swatch, scene.view.look, s.dataset.screen); });
}
const studio = mountStudio($('studio'), scene, {
  caption, filename: () => `${D.slug}-${new Date().toISOString().slice(0, 10)}`,
  printColours: () => D.printColours, alt: () => D.alt, layerList: () => $('layers'),
  fontCSS: () => [...document.querySelectorAll('style')].map(s => s.textContent).filter(t => t.includes('@font-face')).join(''),
  place: () => { const b = contextData?.model_bbox, lon = b && (b.min_lon + b.max_lon) / 2; return b ? { lat: (b.min_lat + b.max_lat) / 2, lon, region: lon < -30 ? 'US-NY' : 'GB-SCT' } : null; },
  onEyeLevel: () => (eye.on ? eye.leave() : eye.enter()),
  onChange: () => refreshCaption(),
});
$('style-slot').append(studio.part('styleSet'));      // Style under the layers, as in the web app
if (heights && (propsData || subsurface || contextData || waterData || polData || siteLayerRows.length)) {
  const water0 = (v0.water ?? D.view?.water ?? '').split(',');
  mountExtras(ul, scene, { props: propsData, subsurface, grid: D.grid, heights, zExag: D.zExag, seed: D.seed ?? D.slug, text, treeSlot: studio.part('modelSet'),
    context: contextData, detail: detailData, osm: { coastlines: detailData?.coastlines || [] }, bbox: contextData?.model_bbox || null, relief: D.relief || null,
    contextView: v0.ctx ?? D.view?.ctx ?? DEFAULT_CONTEXT_VIEW, onContextView: v => { ctxView = v; writeUrl(); },
    labels: v0.labels ?? D.view?.labels ?? false, onLabels: () => writeUrl(),
    water: waterData, waterLayers: waterPack?.layers || null, supplyOn: water0.includes('supply'), runoffOn: water0.includes('runoff'),
    runoffOpacity: D.view?.runoffOpacity ?? null, onWater: () => writeUrl(),
    pollution: polData, pollutionLayers: polPack?.layers || null, naeiBreaks: polPack?.breaks || null, onPollution: () => { writeUrl(); studio.renderLegend(); studio.update(); },
    ...pollutionStart(),
    records: recLayers, bundle: recPack, recordsOn: D.view?.records || [], onRecords: () => { studio.renderLegend(); studio.update(); },
    siteLayers: siteLayerRows, siteOn: (v0.layers ?? D.view?.layers ?? '').split(','), siteOpacity: D.view?.siteOpacity || {}, onSiteLayers: () => writeUrl(),
    onChange: () => { studio.renderLegend(); studio.update(); } });
  ctxView = contextViewValue();
  studio.refreshGeology();
}
mountScaleRow(ul, scene, { text, after: $('style-slot').querySelector('[name=mist]')?.closest('label') });
// The proposed data centre and its application boundary, if the web app packed
// them (screen only): layer rows after Buildings, as in the web app, with the
// note under the layers.
const dcData = json('datacentre');
if (dcData) {
  const esc = v => String(v ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  let at = ul.querySelector('input[data-layer="buildings"]')?.closest('li') || null;
  const row = (name, why, swatchCSS, checked) => {
    const li = document.createElement('li'); li.dataset.dcRow = '';
    li.innerHTML = `<label class="check"><input type="checkbox"${checked ? ' checked' : ''}><span class="swatch" style="${swatchCSS}"></span>${esc(name)}${whyButton(D.text?.['preview.why'] ?? 'Why this matters')}</label>
      ${whyBox(`<p>${esc(why)}</p>`)}`;
    if (at) at.after(li); else ul.append(li);
    at = li; wireWhy(li);
    return li.querySelector('input');
  };
  if (dcData.plan) {
    scene.setDatacentre(dcData.plan, { on: !!(v0.dc ?? dcData.on) });
    const on = row(dcData.text.toggle, dcData.text.toggleWhy || dcData.text.why, 'background:#d9d1bd;border:1.5px solid #2b2115;box-sizing:border-box', scene.datacentreOn);
    on.name = 'dc';
    on.onchange = () => { scene.showDatacentre(on.checked); eye?.setProposal(on.checked); refreshDcCaption(); writeUrl(); };
  }
  if (vectors?.boundary && dcData.text.boundary) {
    scene.showBoundary(dcData.boundaryOn !== false);
    const b = row(dcData.text.boundary, dcData.text.boundaryWhy, 'background:transparent;border:2.5px solid #e8452c;box-sizing:border-box', scene.boundaryOn);
    b.name = 'boundary';
    b.onchange = () => scene.showBoundary(b.checked);
  }
  if (dcData.plan && dcData.text.toggleWhy) ul.insertAdjacentElement('afterend', Object.assign(document.createElement('p'), { className: 'hint', textContent: dcData.text.why }));
}
groupLayers(ul);                 // Land and water, Energy, Transport, ... (as the web app)
function refreshDcCaption() {
  const el = $('dc-caption') || $('caption').insertAdjacentElement('afterend', Object.assign(document.createElement('p'), { id: 'dc-caption', className: 'hint' }));
  el.textContent = dcData?.plan && scene.datacentreOn ? dcData.caption : '';
}
refreshDcCaption();
{
  const v = parseView(location.search);
  if (typeof D.view?.brushwork === 'boolean') studio.setBrushwork(D.view.brushwork);
  if (D.view?.rich === false) { studio.part('rich').checked = false; scene.setRich(false); }
  if (D.view && (D.view.relief === false || D.view.crowns === false)) scene.setCarto({ relief: D.view.relief, crowns: D.view.crowns });
  if (D.view?.mist) Object.assign(scene.view.mist, D.view.mist);        // per look, as packed
  if (v.style || D.view?.look) studio.setLook(v.style || D.view.look);
  { const mist = document.querySelector('#style-slot [name=mist]'); mist.checked = !!scene.view.mist[scene.view.look]; scene.setMist(mist.checked); }
  if (D.view?.contours) { const c = document.querySelector('#style-slot [name=contours]'); c.checked = true; scene.setContours(true); }
  if (v.az != null || v.el != null) { const a = scene.cameraAngles(); scene.setCameraAngles(v.az ?? a.az, v.el ?? a.el); }
  scene.controls.addEventListener('change', writeUrl);
}
$('attr').textContent = sources();

// ---- the eye-level view, where the web app packed its terrain ----
if (eyePack) {
  $('studio').insertAdjacentHTML('beforebegin', '<div id="eye-panel" hidden></div>');
  eye = mountEyeLevel({ container: $('view'), panel: $('eye-panel'), scene, t: text, getPack: async () => eyePack, base: () => (D.drapeKind === 'landcover' ? landcover : null), recolour: landcoverIn, look: () => scene.view.look,
    showProposal: () => !dcData?.plan || scene.datacentreOn, filename: () => D.slug, footer: () => D.caption.footer, methodUrl: null,
    onChange: writeUrl, onToggle: on => { studio.setEyeLevel({ available: true, on }); document.body.classList.toggle('eye-level', on); writeUrl(); } });
  studio.setEyeLevel({ available: true });
  if (v0.eye) await eye.enter(v0.eye);
}

// ---- keys (as in the Mossmorran viewer): H hide panel, C clean view, P save PNG
addEventListener('keydown', e => {
  if (['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return;
  // arrows move (Shift: turn) the camera; the focused canvas handles them itself
  const arrow = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
  if (arrow && !['BUTTON', 'CANVAS'].includes(e.target.tagName) && !e.altKey && !e.ctrlKey && !e.metaKey) { e.preventDefault(); scene.keyNudge(arrow[0], arrow[1], e.shiftKey); return; }
  const k = e.key.toLowerCase();
  if (k === 'h') document.body.classList.toggle('hidden');
  if (k === 'c') document.body.classList.toggle('clean');
  if (k === 'p') studio.grab();
});
$('showui').onclick = () => document.body.classList.remove('hidden');
// Keep the model centred in the space beside the panel (as in the Mossmorran viewer).
function offsetView() {
  const panel = document.body.classList.contains('hidden') || document.body.classList.contains('clean') ? 0 : $('panel').offsetWidth;
  const cam = scene.camera, w = innerWidth, h = innerHeight;
  if (panel && w > 700) cam.setViewOffset(w, h, -panel / 2, 0, w, h); else cam.clearViewOffset();
  cam.updateProjectionMatrix();
}
new MutationObserver(offsetView).observe(document.body, { attributes: true, attributeFilter: ['class'] });
addEventListener('resize', offsetView);
offsetView();
$('loading').remove();
window.__scene = scene; window.__eye = eye;   // for automated checks
window.__ready = true;
