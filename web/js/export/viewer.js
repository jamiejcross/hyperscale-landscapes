// Build the downloadable offline viewer: one HTML file with Three.js, the
// viewer code and the model inlined. Modules are mapped to data: URLs via an
// import map, so the file runs from disk with no server and no internet.
import { gzipSync } from '../../vendor/fflate.js';
import { fontFaceCSS } from '../fonts.js';

export const MODULES = {
  three: 'vendor/three/three.module.min.js',
  'three/addons/OrbitControls.js': 'vendor/three/addons/OrbitControls.js',
  'hl/scene': 'js/scene/scene.js',
  'hl/palettes': 'js/scene/palettes.js',
  'hl/ink': 'js/scene/ink.js',
  'hl/ink-math': 'js/scene/ink-math.js',
  'hl/suntrace': 'js/scene/suntrace.js',
  'hl/overlays': 'js/scene/overlays.js',
  'hl/urlstate': 'js/urlstate.js',
  'hl/studio': 'js/scene/studio.js',
  'hl/caption': 'js/scene/caption.js',
  'hl/spelling': 'js/spelling.js',
  'hl/turntable': 'js/scene/turntable.js',
  'hl/props': 'js/scene/props.js',
  'hl/props-math': 'js/scene/props-math.js',
  'hl/geology': 'js/scene/geology.js',
  'hl/geology-math': 'js/scene/geology-math.js',
  'hl/pits': 'js/scene/pits.js',
  'hl/pits-math': 'js/scene/pits-math.js',
  'hl/water-supply': 'js/scene/water-supply.js',
  'hl/water-supply-math': 'js/scene/water-supply-math.js',
  'hl/surface-water': 'js/scene/surface-water.js',
  'hl/surface-water-math': 'js/scene/surface-water-math.js',
  'hl/pollution-pins': 'js/scene/pollution-pins.js',
  'hl/pollution-pins-math': 'js/scene/pollution-pins-math.js',
  'hl/emissions-drape': 'js/scene/emissions-drape.js',
  'hl/floating-labels': 'js/scene/floating-labels.js',
  'hl/site-layers': 'js/scene/site-layers.js',
  'hl/site-layers-math': 'js/scene/site-layers-math.js',
  'hl/site-layers-ui': 'js/scene/site-layers-ui.js',
  'hl/site-layers-panels': 'js/scene/site-layers-panels.js',
  'hl/record-pins': 'js/scene/record-pins.js',
  'hl/record-pins-math': 'js/scene/record-pins-math.js',
  'hl/env-quality-math': 'js/scene/env-quality-math.js',
  'hl/emissions-drape-math': 'js/scene/emissions-drape-math.js',
  'hl/subsurface-info': 'js/scene/subsurface-info.js',
  'hl/extras': 'js/scene/extras.js',
  'hl/export/walls': 'js/export/walls.js',
  'hl/data/props': 'js/data/props.js',
  'hl/screenterrain': 'js/scene/screenterrain.js',
  'hl/carto': 'js/scene/carto.js',
  'hl/contours': 'js/scene/contours.js',
  'hl/glyphs': 'js/scene/glyphs.js',
  'hl/scalebar': 'js/scene/scalebar.js',
  'hl/legend': 'js/scene/legend.js',
  'hl/apron': 'js/scene/apron.js',
  'hl/apron-math': 'js/scene/apron-math.js',
  'hl/ring': 'js/scene/ring.js',
  'hl/ring-math': 'js/scene/ring-math.js',
  'hl/ring3d': 'js/scene/ring3d.js',
  'hl/ring3d-math': 'js/scene/ring3d-math.js',
  'hl/data/overpass': 'js/data/overpass.js',
  'hl/data/cache': 'js/data/cache.js',
  'hl/config': 'js/config.js',
  'hl/geom/model': 'js/geom/model.js',
  'hl/geom/building-height': 'js/geom/building-height.js',
  'hl/geom/woodland': 'js/geom/woodland.js',
  earcut: 'vendor/earcut.js',
  'hl/datacentre': 'js/scene/datacentre.js',
  'hl/datacentre-math': 'js/scene/datacentre-math.js',
  'hl/nlcd-drape': 'js/scene/nlcd-drape.js',
  'hl/pointcloud': 'js/scene/pointcloud.js',
  'hl/pointcloud-math': 'js/scene/pointcloud-math.js',
  'hl/geo': 'js/geo.js',
  'hl/region': 'js/region.js',
  'hl/eyelevel': 'js/scene/eyelevel.js',
  'hl/eyelevel-ui': 'js/scene/eyelevel-ui.js',
  'hl/eyelevel-land': 'js/scene/eyelevel-land.js',
  'hl/eyelevel-trees': 'js/scene/eyelevel-trees.js',
  'hl/eyelevel-math': 'js/scene/eyelevel-math.js',
  'hl/eyelevel-caption': 'js/scene/eyelevel-caption.js',
  'hl/export/eyelevel-sheet': 'js/export/eyelevel-sheet.js',
  gifenc: 'vendor/gifenc.js',
};
const KEY_OF = Object.fromEntries(Object.entries(MODULES).map(([k, p]) => [p, k]));

function b64(bytes) {
  let s = '';
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(s);
}
const dataURL = text => `data:text/javascript;base64,${b64(new TextEncoder().encode(text))}`;

// Relative imports cannot resolve from a data: URL, so point each at its
// name in the import map (resolved from the importing module's folder).
// A relative import of a file not in MODULES is an error, not a silent gap.
export function rewrite(text, from) {
  const dir = from.split('/').slice(0, -1);
  return text.replace(/(\bfrom\s*|\bimport\s*)(['"])(\.{1,2}\/[^'"]+)\2/g, (all, kw, q, spec) => {
    const parts = [...dir];
    for (const seg of spec.split('/')) { if (seg === '..') parts.pop(); else if (seg !== '.') parts.push(seg); }
    const key = KEY_OF[parts.join('/')];
    if (!key) throw new Error(`offline viewer: ${from} imports ${spec}, which is not packed`);
    return `${kw}${q}${key}${q}`;
  });
}

export async function buildViewer({ model, legend, colours, printColours, caption, sub, drape, drapeKind = null, zExag, slug, alt, seed = null, view = null,
  props = null, subsurface = null, water = null, pollution = null, records = null, sites = null, context = null, detail = null, coastlines = [], text = {}, relief = null, datacentre = null, eyelevel = null, survey = null }) {
  // Pack every non-empty layer into one gzipped buffer.
  const parts = [], layout = {}, ids = [];
  let offset = 0;
  const add = (key, arr, type) => {
    // typed arrays must start on a multiple of their element size: pad to 4 bytes
    if (offset % 4) { const pad = 4 - (offset % 4); parts.push(new Uint8Array(pad)); offset += pad; }
    const bytes = new Uint8Array(arr.buffer, arr.byteOffset, arr.byteLength);
    layout[key] = [offset, bytes.byteLength, type];
    parts.push(bytes); offset += bytes.byteLength;
  };
  for (const [id, m] of Object.entries(model.layers)) {
    if (!m || !m.indices.length) continue;
    ids.push(id);
    add(`${id}_p`, m.positions, 'float32');
    add(`${id}_i`, m.indices, 'uint32');
  }
  // Field style: screen-only meshes and the painted-route vectors.
  const screenIds = [];
  for (const [id, m] of Object.entries(model.screen || {})) {
    if (!m || !m.indices.length) continue;
    screenIds.push(id);
    add(`screen:${id}_p`, m.positions, 'float32');
    add(`screen:${id}_i`, m.indices, 'uint32');
  }
  if (model.vectors) add('vectors', new TextEncoder().encode(JSON.stringify(model.vectors)), 'json');
  // Site extras (screen only): the height grid for placing props and pits,
  // and the bundle's props and subsurface sections as they are.
  // (always packed: the Anthropogenic look's relief, sea and screen terrain need it too)
  if (model.heights) add('heights', model.heights, 'float32');
  if (model.waterFill) add('waterFill', model.waterFill, 'float32');   // painted water's level channels
  if (props) add('props', new TextEncoder().encode(JSON.stringify(props)), 'json');
  if (subsurface) add('subsurface', new TextEncoder().encode(JSON.stringify(subsurface)), 'json');
  // the water layers (screen only): the bundle's water section and the layer rows' names and notes
  if (water) add('water', new TextEncoder().encode(JSON.stringify(water)), 'json');
  // the pollution layers (screen only): the bundle's pollution section, the layer rows and the NAEI class breaks
  if (pollution) add('pollution', new TextEncoder().encode(JSON.stringify(pollution)), 'json');
  // New York record pins (screen only): data/sections.js usRecords
  if (records) add('records', new TextEncoder().encode(JSON.stringify(records)), 'json');
  // the site layers (screen only): their bundle sections and the registry of rows
  if (sites) add('sites', new TextEncoder().encode(JSON.stringify(sites)), 'json');
  // the context apron (screen only): the bundle's context section, with the model bbox it is framed on
  if (context) add('context', new TextEncoder().encode(JSON.stringify(context)), 'json');
  // the detail ring (screen only): the bundle's detail section, and the model's coast
  if (context && detail) add('detail', new TextEncoder().encode(JSON.stringify({ ...detail, coastlines })), 'json');
  // the proposed data centre (screen only): the plan as the web app made it
  if (datacentre) add('datacentre', new TextEncoder().encode(JSON.stringify(datacentre)), 'json');
  // the eye-level view (screen only): eyelevel-land.js eyelevelPack, with the site's curated viewpoints
  if (eyelevel) add('eyelevel', new TextEncoder().encode(JSON.stringify(eyelevel)), 'json');
  // the site's thinned LiDAR returns, for the Point Cloud style (screen only)
  if (survey) add('survey', survey, 'bytes');
  const raw = new Uint8Array(offset);
  let o = 0; for (const p of parts) { raw.set(p, o); o += p.byteLength; }
  const geom = b64(gzipSync(raw, { level: 9 }));

  const D = {
    schema: 'hyperscale-landscapes/viewer@1',
    layers: ids, screen: screenIds, layout, geom,
    grid: Object.fromEntries(['Wmm', 'Hmm', 'mmPerM', 'nx', 'ny', 'dx', 'dy'].map(k => [k, model.grid[k]])), text,
    colours, printColours, legend, caption, sub, zExag, slug, alt, seed, view, relief,
    drape: drape ? (drapeKind === 'landcover' ? drape.toDataURL('image/png') : drape.toDataURL('image/jpeg', 0.85)) : null, drapeKind,
  };

  const [template, ...sources] = await Promise.all([
    fetch('viewer.html').then(r => r.text()),
    ...Object.values(MODULES).map(p => fetch(p).then(r => r.text())),
    fetch('js/viewer/main.js').then(r => r.text()),
  ]);
  const main = sources.pop();
  const fontCSS = await fontFaceCSS();
  const imports = Object.fromEntries(Object.entries(MODULES).map(([k, p], i) => [k, dataURL(rewrite(sources[i], p))]));
  const html = template
    .replace('<!--FONTS-->', () => `<style>${fontCSS}</style>`)
    .replace('<!--IMPORTMAP-->', () => `<script type="importmap">${JSON.stringify({ imports })}</script>`)
    .replace('<!--DATA-->', () => `<script id="terrain-data" type="application/json">${JSON.stringify(D).replace(/</g, '\\u003c')}</script>`)
    .replace('<!--MAIN-->', () => `<script type="module">\n${main}\n</script>`);
  return new Blob([html], { type: 'text/html' });
}
