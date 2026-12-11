// New York record downloads: a CSV, a GeoJSON and a sources-and-methods
// manifest, generated from the record layers (scene/record-pins-math.js
// recordLayers). Nothing is typed in here: names, positions, quantities,
// files, dates, counts and credits all come from the bundle. Each layer keeps
// its own evidence class (REPORTED, INVENTORY, REGULATORY) on every row and
// feature, and layers are never combined. The DEC records were scrubbed of
// private persons' names when they were fetched (providers/dec_*.py).
// Screen-side artefacts only; the print files never read these sections.
import { modelSizeM } from '../scene/record-pins-math.js';
import { isEnv } from '../scene/env-quality-math.js';

const COLUMNS = ['layer', 'evidence', 'record_id', 'name', 'lon', 'lat', 'on_model', 'beyond_edge_m',
  'year', 'item', 'medium_or_status', 'quantity_kg', 'reported_quantity', 'reported_unit', 'basis_or_form', 'notes'];
const cell = v => (v == null ? '' : /[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));

const idOf = (id, r) => ({ tri: r.trifd, nei: r.eis_id, eia860: r.plant_code, remediation: r.program_number, mines: r.mine_id }[id] ?? r.api ?? r.id);
const nameOf = (id, r) => (id === 'wells' || id === 'orphaned' ? null : r.name ?? null);

// One row per quantity (TRI release, NEI emission, EIA-860 generator) and
// one per DEC record.
export function recordsCSV(layers) {
  const out = [COLUMNS.join(',')];
  for (const L of layers) {
    for (const r of L.records) {
      const base = { layer: L.id, evidence: L.evidence, record_id: idOf(L.id, r), name: nameOf(L.id, r),
        lon: r.lonlat?.[0], lat: r.lonlat?.[1], on_model: r.in_bbox ? 'yes' : 'no', beyond_edge_m: r.in_bbox ? 0 : r.outside_m };
      const rows = [];
      if (L.id === 'tri') {
        for (const [year, medium, chemical, form, q, unit, kg] of r.releases || []) {
          rows.push({ year, item: chemical, medium_or_status: medium, quantity_kg: kg, reported_quantity: q, reported_unit: unit, basis_or_form: `Form ${form}` });
        }
      } else if (L.id === 'nei') {
        for (const [, pollutant, , q, unit, kg, basis] of r.emissions || []) {
          rows.push({ year: L.section?.year, item: pollutant, medium_or_status: 'Air', quantity_kg: kg, reported_quantity: q, reported_unit: unit, basis_or_form: basis });
        }
      } else if (L.id === 'eia860') {
        for (const [gen, tech, fuel, mw, status, group, start, end] of r.generators || []) {
          rows.push({ item: `Generator ${gen}: ${tech} (${fuel})`, medium_or_status: `${status} (${group})`, reported_quantity: mw, reported_unit: 'MW nameplate',
            notes: [start && `from ${start}`, end && `to ${end}`].filter(Boolean).join(' ') || null });
        }
      } else if (L.id === 'remediation') {
        rows.push({ item: r.program_name, medium_or_status: r.class ? `class ${r.class}` : null,
          notes: [r.contaminants?.length && `contaminants: ${r.contaminants.join('; ')}`, r.controls?.length && `controls (DEC codes): ${r.controls.join('; ')}`,
            r.boundary && 'DEC remediation site boundary in the GeoJSON'].filter(Boolean).join(' | ') || null });
      } else if (isEnv(L)) {
        rows.push({ item: L.kinds[r.kind].name, medium_or_status: r.category ?? null,
          notes: [...(r.fields || []).map(([k, v]) => `${k}: ${v}`), r.link].filter(Boolean).join(' | ') || null });
      } else if (L.id === 'mines') {
        rows.push({ item: r.commodity, medium_or_status: r.status, reported_quantity: r.acres?.affected, reported_unit: r.acres?.affected != null ? 'acres affected' : null,
          notes: [`permittee: ${r.permittee || r.permittee_note || 'not given'}`, r.underground && 'underground'].filter(Boolean).join(' | ') });
      } else {      // wells, orphaned wells
        rows.push({ item: r.type ? `type ${r.type} (DEC code)` : null, medium_or_status: r.status ? `status ${r.status} (DEC code)` : null,
          reported_quantity: r.depth_ft, reported_unit: r.depth_ft ? 'ft depth' : null,
          notes: [r.formation && `formation: ${r.formation}`, `operator: ${r.operator || r.operator_note || 'not given'}`,
            r.location?.accuracy && `position approximate (${r.location.accuracy})`].filter(Boolean).join(' | ') });
      }
      if (!rows.length) rows.push({});
      for (const x of rows) out.push(COLUMNS.map(c => cell({ ...base, ...x }[c])).join(','));
    }
  }
  return out.join('\n') + '\n';
}

// Points for every record and polygons for DEC remediation site boundaries
// (clipped to the model, converted from the app frame to lon/lat).
export function recordsGeoJSON(layers, bundle, { name = null } = {}) {
  const features = [];
  for (const L of layers) {
    for (const r of L.records) {
      if (!r.lonlat) continue;
      const { app, lonlat, area, lines, ...props } = r;
      features.push({ type: 'Feature', geometry: { type: 'Point', coordinates: lonlat },
        properties: { layer: L.id, layer_name: L.name, evidence: L.evidence, ...props } });
    }
  }
  // DEC environmental quality lines and areas, clipped to the model
  if (bundle?.bbox) {
    const b = bundle.bbox, [W, H] = modelSizeM(b);
    const pts = flat => Array.from({ length: flat.length / 2 }, (_, k) => [+(b.min_lon + flat[2 * k] / W * (b.max_lon - b.min_lon)).toFixed(6), +(b.min_lat + flat[2 * k + 1] / H * (b.max_lat - b.min_lat)).toFixed(6)]);
    for (const L of layers.filter(isEnv)) {
      for (const r of L.records) {
        if (!r.lines && !r.area) continue;
        const { app, lonlat, area, lines, ...props } = r;
        features.push({ type: 'Feature', properties: { layer: L.id, layer_name: L.name, evidence: L.evidence, clipped_to_model: true, ...props },
          geometry: lines ? { type: 'MultiLineString', coordinates: lines.map(pts) }
            : { type: 'MultiPolygon', coordinates: area.map(rings => rings.map(x => { const p = pts(x); return [...p, p[0]]; })) } });
      }
    }
  }
  const bb = bundle?.bbox, rem = layers.find(L => L.id === 'remediation');
  if (bb && rem) {
    const [W, H] = modelSizeM(bb), lon = x => bb.min_lon + x / W * (bb.max_lon - bb.min_lon), lat = y => bb.min_lat + y / H * (bb.max_lat - bb.min_lat);
    for (const bd of rem.section?.boundaries || []) {
      const polys = (bd.clip || []).map(rings => rings.map(ring => {
        const pts = [];
        for (let k = 0; k < ring.length; k += 2) pts.push([+lon(ring[k]).toFixed(6), +lat(ring[k + 1]).toFixed(6)]);
        return [...pts, pts[0]];
      }));
      features.push({ type: 'Feature', geometry: { type: 'MultiPolygon', coordinates: polys },
        properties: { layer: 'remediation_boundary', evidence: 'REGULATORY', kind: bd.kind, program_number: bd.program_number, name: bd.name,
          program: bd.program, clipped_to_model: true, note: 'DEC remediation site boundary: not a planning application boundary' } });
    }
  }
  return { type: 'FeatureCollection', name: name ? `${name}: records near the site` : 'Records near the site', features };
}

const LICENCE = {
  tri: 'US Government work, public domain', nei: 'US Government work, public domain', eia860: 'US Government work, public domain',
  remediation: 'NYS DEC record: verified by JC, 3 Dec 2026 (records of public acts, used with attribution)',
  wells: 'NYS DEC record: verified by JC, 3 Dec 2026 (records of public acts, used with attribution)',
  orphaned: 'NYS DEC record: verified by JC, 3 Dec 2026 (records of public acts, used with attribution)',
  mines: 'NYS DEC record: verified by JC, 3 Dec 2026 (records of public acts, used with attribution)',
};

// The manifest: per layer, where it came from and how it is drawn. shown: Set of layer ids on screen.
export function recordsManifest(layers, { name = null, bbox = null, shown = new Set(), generated = new Date().toISOString().slice(0, 10) } = {}) {
  const out = { schema: 'hyperscale-landscapes/records-manifest@1', site: name, bbox, generated,
    description: 'Records near this New York model: facilities reported to the US EPA (TRI) and EIA, the EPA emissions inventory (NEI), and New York State DEC regulatory records (remediation sites, wells, mines, and the Environmental Quality Layers of the DECinfo Locator map). Each layer keeps its own evidence class and is listed separately.',
    note: 'REPORTED: told to a regulator by the facility. INVENTORY: reported figures combined with EPA estimates, each marked. REGULATORY: a regulator\'s own record. They are never combined.',
    drawing: { pins: 'fixed height per layer (no quantity is drawn as a height); head shape = evidence class (circle REPORTED, diamond INVENTORY, square REGULATORY); colour = source',
      edge: 'records beyond the model, up to the buffer, stand on the slab edge on their bearing from the model centre',
      environmental_quality: 'letter on the head = kind of record; lines and tinted outlines = streams and areas, clipped to the model; only records inside the model',
      boundaries: 'DEC remediation site boundaries: dashed outline, clipped to the model', schematic: 'pin size, stem and head; edge positions' },
    layers: {} };
  for (const L of layers) {
    const s = L.section || {};
    out.layers[L.id] = { title: L.name, label: L.evidence, shown: shown.has(L.id), fetched: s.fetched,
      year: s.year ?? s.latest_year ?? null, years: s.years ?? null,
      files: s.files ?? (s.file ? { main: s.file, ...(s.file_860m ? { m860: s.file_860m } : {}) } : null),
      sources: isEnv(L) ? (s.sources || []).filter(x => L.records.some(r => r.kind === x.kind)) : s.sources ?? s.source ?? null, boundaries_service: s.boundaries_service ?? null,
      buffer_m: s.buffer_m ?? null, records: L.records.length, on_model: L.records.filter(r => r.in_bbox).length,
      counts: s.counts ?? null, not_read: s.not_read ?? null, caveat: s.caveat ?? null,
      licence: LICENCE[L.id] ?? s.licence ?? null, attribution: s.attribution ?? null, labels: s.labels ?? null };
  }
  return out;
}
