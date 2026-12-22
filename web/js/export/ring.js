// Detail ring download: a provenance manifest generated from the bundle's
// detail section (screen-side artefact; the ring is never in the print).
import { RING_SOFTEN } from '../scene/ring-math.js';

// shown: whether the ring is on screen.
export function ringManifest(detail, { name = null, bbox = null, context = null, shown = false, generated = new Date().toISOString().slice(0, 10) } = {}) {
  const E = detail.elevation, F = detail.elevation_far, O = detail.osm, C = context?.elevation;
  const grid = e => ({ cell_m: e.res_m, columns: e.w, rows: e.h });
  return {
    schema: 'hyperscale-landscapes/ring-manifest@1', site: name, bbox, generated, shown: !!shown, label: detail.label,
    description: 'The detail ring: survey terrain and the full OpenStreetMap query in a band round the model area. Shown on screen only and never part of the 3D print files.',
    width_m: detail.pad_m, width_requested_m: detail.pad_requested_m, outer_bbox: detail.bbox,
    thinning_to_fit: detail.thinning, bytes_gzipped: detail.bytes_gzipped,
    elevation: { source: E.source, programmes: E.programmes, gap_fraction: E.gap_fraction, gap_fill_source: E.gap_fill_source, gap_area: E.gap_area,
      near: grid(E), ...(F ? { far: grid(F) } : {}), attribution: E.attribution },
    features: { source: 'OpenStreetMap', query: O.query, map_data_as_of: O.osm_base, fetched_features: O.fetched_features, kept: O.kept, dropped_inside_model: O.dropped_inside,
      dropped_cultural: O.dropped_cultural, attribution: O.attribution },
    ...(C ? { surrounding_terrain: { source: C.source, offset_m: C.offset_m, offset_to_ring_m: C.offset_ring_m, attribution: C.attribution } } : {}),
    drawn: { softening: RING_SOFTEN, note: 'Land colours are greyed and blended towards the background, more so with distance from the model. The model itself is not changed.' },
  };
}
