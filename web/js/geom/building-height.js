// How tall each building is, and how that is known. No three.js and no DOM.
//
// The same rule as choose() and heights_text() in
// pipeline/hyperscale_landscapes/providers/building_heights.py; both are tested
// on pipeline/tests/fixtures/building_heights.json. In order: the height in
// OpenStreetMap; the height measured by LiDAR (DATA), from the site bundle;
// storeys x 3 m (ASSUMED); 6 m (ASSUMED). Measurements stay apart from the
// OpenStreetMap tags.
export const STOREY_M = 3, ASSUMED_M = 6;
const NOT_USED = new Set(['no roof found', 'under a power line']);

const number = v => { const m = /^\s*(\d+(?:\.\d+)?)/.exec(v ?? ''); return m && +m[1] > 0 ? +m[1] : null; };

// tags: the building's OpenStreetMap tags; measured: { p90, med, check } or null.
export function chooseHeight(tags, measured, stat = 'p90') {
  const h = number(tags?.height);
  if (h != null) return { h, source: 'osm' };
  if (measured?.[stat] != null && !NOT_USED.has(measured.check)) return { h: measured[stat], source: 'lidar' };
  const n = number(tags?.['building:levels']);
  return n != null ? { h: n * STOREY_M, source: 'storeys' } : { h: ASSUMED_M, source: 'assumed' };
}
export const heightOf = (b, stat) => chooseHeight(b.tags, b.measured, stat);

// The bundle's building_heights section -> Map of OpenStreetMap id to measurement.
export function decodeHeights(section) {
  const out = new Map(); if (!section?.rows) return out;
  for (const [id, [p90, med, cells, prog, check]] of Object.entries(section.rows))
    out.set(id, { p90: p90 / 10, med: med / 10, cells, years: section.programmes[prog]?.years ?? null, check: section.checks[check] || null,
      parts: section.parts?.[id]?.map(([h, ring]) => ({ p90: h / 10, ring })) ?? null });
  return out;
}

// What an output says about its building heights. counts: buildings by source.
export function heightsText(counts, years = [], raisedM = 0) {
  const n = k => counts?.[k] || 0, f = v => v.toLocaleString('en-GB'), est = n('storeys') + n('assumed'), parts = [];
  if (!Object.values(counts || {}).some(Boolean)) return '';
  if (n('lidar')) { const when = years.filter(Boolean).map(y => y.replace('-', '–')).sort().join(', '); parts.push(`${f(n('lidar'))} measured by LiDAR${when ? ` (${when})` : ''}`); }
  if (n('osm')) parts.push(`${f(n('osm'))} recorded in OpenStreetMap`);
  if (est) parts.push(`${f(est)} estimated`);
  return `Building heights: ${parts.join(', ')}${n('lidar') ? '' : ' (none measured)'}${raisedM ? `; buildings under ${raisedM} m raised to ${raisedM} m so they print` : ''}`;
}
