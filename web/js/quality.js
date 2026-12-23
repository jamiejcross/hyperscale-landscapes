// Accuracy and age: one record per layer (docs/gis-quality.md, Stage 4). The same
// rules as pipeline/hyperscale_landscapes/quality.py; both are tested against
// pipeline/tests/fixtures/quality.json. null means "not stated".
const dash = y => y.replace('-', '–');
const years = s => dash(s.captured) + (s.to_verify ? ' (to verify)' : '');
const pct = v => (v > 0 && v < 0.1 ? 'under 0.1%' : `${Math.floor(v * 10 + 0.5) / 10}%`);

export function surveyPhrase(reg, programmes) {
  const y = [...new Set((programmes || []).filter(p => reg?.surveys[p]).map(p => years(reg.surveys[p])))];
  if (!y.length) return '';
  return `LiDAR surveyed ${y.length === 1 ? y[0] : `${y.slice(0, -1).join(', ')} and ${y.at(-1)}`}`;
}

function terrain(reg, ctx) {
  const v = reg.layers.terrain.variants || {}, key = Object.keys(v).find(k => (ctx.terrain || '').startsWith(k));
  const rec = { ...(key ? v[key] : reg.layers.terrain.record) };
  if (key === 'scottish-lidar') {
    const sh = ctx.shares, rows = (sh ? sh.surveys : (ctx.programmes || []).map(p => [p, null])).filter(([p]) => reg.surveys[p]).map(([p, n]) => [reg.surveys[p], n]);
    rec.captured = rows.map(([s, n]) => years(s) + (n == null || (rows.length === 1 && !sh.filled_pct) ? '' : `: ${pct(n)} of the area`)).join('; ') || null;
    const res = [...new Set(rows.map(([s]) => s.source_resolution_m).filter(Boolean))].sort((a, b) => a - b);
    rec.source_resolution_m = res.length === 1 ? res[0] : res.length ? `${res[0]} to ${res.at(-1)}` : null;
    if (sh?.filled_pct) rec.completeness_note = `${rec.completeness_note} ${pct(sh.filled_pct)} has no survey and is filled from ${sh.filled_from || 'Copernicus satellite radar'}. ${sh.filled_note || ''}`.trim();
  }
  return rec;
}

// ctx: region, terrain (source id), programmes, shares, drawn {layer: m}, assumed {layer: share 0-1}
export function qualityRecords(reg, ctx) {
  const out = {};
  for (const [id, layer] of Object.entries(reg.layers)) {
    const rec = id === 'terrain' ? terrain(reg, ctx) : { ...(layer.variants?.[ctx.region] || layer.record) };
    if (ctx.drawn?.[id] != null) rec.drawn_resolution_m = ctx.drawn[id];
    if (ctx.assumed?.[id] != null) rec.assumed_share = ctx.assumed[id];
    out[id] = { name: layer.name, ...rec };
  }
  return out;
}

// What a bundle says about itself.
export function bundleContext(bundle, shares, region) {
  const lidar = bundle?.elevation?.lidar, s = bundle?.props?.structures_summary, h = s?.support_height_sources;
  return { region, terrain: lidar?.source || '', programmes: lidar?.programmes || [], shares: shares || null,
    drawn: { terrain: lidar?.res_m ?? null }, assumed: { power: s?.supports ? Math.round(1000 * (h?.assumed || 0) / s.supports) / 1000 : null } };
}

// The rows of the "Accuracy and age" table: [field, text, link or null].
const m = v => (v == null ? null : `${v} m`);
export function qualityRows(r) {
  return [
    ['Surveyed or mapped', r.captured],
    ['Detail in the source', r.source_scale || m(r.source_resolution_m) || (r.source_unit ? `by ${r.source_unit}` : null)],
    ['Detail as drawn', m(r.drawn_resolution_m)],
    ['Position, accurate to', m(r.positional_accuracy_m), r.positional_accuracy_source],
    ['Height, accurate to', m(r.vertical_accuracy_m), r.vertical_accuracy_source],
    ['Heights measured from', r.vertical_datum, r.vertical_datum_source],
    ['Share with an assumed height', r.assumed_share == null ? null : `${Math.round(100 * r.assumed_share)}%`],
    ['What may be missing', r.completeness_note],
  ].map(([k, v, link]) => [k, v ?? 'not stated', v == null ? null : link || null]);
}
