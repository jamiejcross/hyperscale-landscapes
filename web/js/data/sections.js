// Which of a site bundle's screen sections the app draws (US-NY brief,
// Stage 4). Scotland's water and pollution sections are drawn; a New York
// bundle's hydrography is baked but not yet drawn. Its TRI, NEI and EIA-860
// facilities and DEC records are drawn as record pins
// (scene/record-pins-math.js) and packed as one `records` section.
// The Python build applies the same rule (export/viewer.py screen_sections);
// pipeline/tests/test_build_offline.py checks the two agree on every bundle.

export const scotWater = b => (b?.water?.supply_catchments || b?.water?.surface_water ? b.water : null);
export const scotPollution = b => (b?.pollution?.spri || b?.pollution?.naei ? b.pollution : null);

// A New York bundle's records for the pins, the downloads and the offline
// viewer: what record-pins-math.js reads (region, bbox, the US pollution
// sections, the DEC regulatory section and the DEC environment section), or null.
export function usRecords(b) {
  if (b?.region !== 'US-NY') return null;
  const p = b.pollution || {}, pol = Object.fromEntries(['tri', 'nei', 'eia860'].filter(k => p[k]).map(k => [k, p[k]]));
  if (!Object.keys(pol).length && !b.regulatory && !b.environment) return null;
  return { region: b.region, bbox: b.bbox, pollution: pol, ...(b.regulatory ? { regulatory: b.regulatory } : {}),
    ...(b.environment ? { environment: b.environment } : {}) };
}

// The site layers' sections (scene/site-layers-math.js), or null.
export { siteSections } from '../scene/site-layers-math.js';
import { siteSections as sitesOf } from '../scene/site-layers-math.js';

// The same sections with each drape's picture file put inside, for the offline viewer.
export async function embedImages(sections, load) {
  const out = structuredClone(sections);
  for (const s of Object.values(out || {})) for (const d of Object.values(s.drapes || {})) for (const p of [d?.image, d?.raster]) if (p?.file) p.data = await load(`data/sites/${p.file}`);
  return out;
}
export const fetchDataURL = async url => {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  const blob = await r.blob();
  return new Promise((ok, no) => { const f = new FileReader(); f.onload = () => ok(f.result); f.onerror = no; f.readAsDataURL(blob); });
};

// The sections packed for the offline viewer, in order.
export function screenSections(b) {
  if (!b) return [];
  return [b.props && 'props', b.subsurface && 'subsurface', scotWater(b) && 'water', scotPollution(b) && 'pollution',
    usRecords(b) && 'records', sitesOf(b) && 'sites', b.context && 'context'].filter(Boolean);
}
