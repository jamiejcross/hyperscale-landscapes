// New York record pins: the US records baked into a bundle, one layer per
// source, each kept to its own evidence class (US-NY brief, Stage 4):
//
//   pollution.tri       EPA Toxics Release Inventory facilities     REPORTED
//   pollution.nei       EPA National Emissions Inventory facilities INVENTORY
//   pollution.eia860    EIA-860 / 860M power plants                 REPORTED
//   regulatory.remediation          DEC remediation sites           REGULATORY
//   regulatory.minerals.wells       DEC oil, gas and other wells    REGULATORY
//   regulatory.minerals.orphaned_wells  DEC orphaned wells          REGULATORY
//   regulatory.minerals.mines       DEC mined land permits          REGULATORY
//   environment.records  DEC Environmental Quality Layers inside the model
//                        (env-quality-math.js: one layer per group)  REGULATORY
//
// The head's shape says the evidence class (circle: reported by the
// facility; diamond: an inventory; square: a regulator's record) and its
// colour says the source. Pins have a fixed height per layer: no quantity is
// drawn as a height. Records beyond the model (up to 2 km) stand on the slab
// edge on their bearing, as the Scottish SPRI pins do. Screen only: print
// files never read these sections. Pure functions, for tests.
import { distanceLabel, fmtKg } from './pollution-pins-math.js';
import { envCaption, envCard, envLayers, isEnv } from './env-quality-math.js';

export const SHAPES = { REPORTED: 'circle', INVENTORY: 'diamond', REGULATORY: 'square' };

const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const title = s => String(s || '').toLowerCase().replace(/\b([a-z])/g, m => m.toUpperCase());
const when = r => (r.in_bbox ? 'on the model' : `${distanceLabel(r.outside_m ?? 0, r.bearing_deg ?? 0).replace(' →', '')} beyond the model edge (pin at the edge)`);
const row = (k, v) => (v == null || v === '' ? '' : `<dt>${esc(k)}</dt><dd>${v}</dd>`);

// Layer definitions, in panel order. `items(b)` reads the bundle; `heightMm`
// is the pin's fixed height; why: the panel's explanation (draft, for JC review).
export const RECORD_LAYERS = [
  { id: 'tri', name: 'Reported toxic releases (EPA TRI)', evidence: 'REPORTED', colour: '#E69F00', heightMm: 9,
    sec: b => b?.pollution?.tri, items: s => s?.facilities || [],
    why: 'Each pin is a facility that reported releases of listed chemicals to the US EPA Toxics Release Inventory: what the facility says it released to air, water or land, or sent off site, in a year. Only listed industries above employee and chemical thresholds report, so a facility or chemical not shown is not a zero. Screen only.' },
  { id: 'nei', name: 'Air emissions inventory (EPA NEI 2023)', evidence: 'INVENTORY', colour: '#CC79A7', heightMm: 7,
    sec: b => b?.pollution?.nei, items: s => s?.facilities || [],
    why: 'Each pin is a point source in the US National Emissions Inventory: emissions to air reported by state, local and tribal agencies, or estimated by the EPA where none were reported. Each figure says which. An inventory, not a measurement. Screen only.' },
  { id: 'eia860', name: 'Power plants (EIA-860)', evidence: 'REPORTED', colour: '#F0E442', heightMm: 11,
    sec: b => b?.pollution?.eia860, items: s => s?.plants || [],
    why: 'Each pin is a power plant reported to the US Energy Information Administration on Form EIA-860, including plants since retired: its generators, fuels, capacity and dates. Screen only.' },
  { id: 'remediation', name: 'Contaminated land remediation (NYS DEC)', evidence: 'REGULATORY', colour: '#D55E00', heightMm: 8,
    sec: b => b?.regulatory?.remediation, items: s => s?.sites || [],
    why: 'Each pin is a site in a New York State Department of Environmental Conservation remediation programme (State Superfund, Brownfield Cleanup, Environmental Restoration, Voluntary Cleanup or RCRA), with its contaminants and controls. A dashed outline is DEC\'s remediation site boundary, where DEC has drawn one: not a planning application boundary. Screen only.' },
  { id: 'wells', name: 'Oil, gas and other wells (NYS DEC)', evidence: 'REGULATORY', colour: '#0072B2', heightMm: 6,
    sec: b => b?.regulatory?.minerals, items: s => s?.wells || [],
    why: 'Each pin is a well regulated by the DEC Division of Mineral Resources (gas, oil, storage, solution salt, brine, geothermal and others, since 1860), at its surface position, with its status, formation and depth. Screen only.' },
  { id: 'orphaned', name: 'Orphaned wells (NYS DEC)', evidence: 'REGULATORY', colour: '#56B4E9', heightMm: 6, dashed: true,
    sec: b => b?.regulatory?.minerals, items: s => s?.orphaned_wells || [],
    why: 'Each pin is an orphaned or abandoned well that DEC lists as not plugged. DEC gives these positions as approximate, expected to be within about 100 m and not field verified, so the stem is dashed. Do not read distances to buildings from them. Screen only.' },
  { id: 'mines', name: 'Mines (NYS DEC permits)', evidence: 'REGULATORY', colour: '#8B6B3D', heightMm: 7,
    sec: b => b?.regulatory?.minerals, items: s => s?.mines || [],
    why: 'Each pin is a mine with a DEC mined land permit (since 1974): its commodity, status and acreage. Permittees are named only when plainly an organisation. Screen only.' },
];

// The record layers a bundle has something for: [{ ...def, sec, records }].
export function recordLayers(bundle) {
  if (bundle?.region !== 'US-NY') return [];
  const [W, H] = modelSizeM(bundle.bbox);
  return [...RECORD_LAYERS.map(L => {
    const sec = L.sec(bundle);
    // a record without a bearing (EIA-860) takes it from its position: degrees
    // clockwise from north, from the model's centre, as the providers compute it
    const records = L.items(sec).filter(r => Array.isArray(r.app) && r.app.length === 2)
      .map(r => (r.bearing_deg != null ? r : { ...r, bearing_deg: bearingFromCentre(r.app, W, H) }));
    return records.length ? { ...L, section: sec, records } : null;
  }).filter(Boolean), ...envLayers(bundle)];
}

// The model's width and height in metres (the app frame: equirectangular at the mid-latitude, web/js/geo.js).
export function modelSizeM(bb) {
  const mlon = 111320 * Math.cos((bb.min_lat + bb.max_lat) / 2 * Math.PI / 180);
  return [(bb.max_lon - bb.min_lon) * mlon, (bb.max_lat - bb.min_lat) * 111320];
}
export const bearingFromCentre = ([x, y], W, H) => Math.round(((Math.atan2(x - W / 2, y - H / 2) * 180 / Math.PI) + 360) % 360 * 10) / 10;

// DEC remediation site boundaries in the app frame (metres): [{ name, program_number, rings: [[x, y, ...], ...] }].
export function remediationBoundaries(bundle) {
  return (bundle?.regulatory?.remediation?.boundaries || []).map(bd => ({
    name: bd.name, program_number: bd.program_number, rings: (bd.clip || []).flat() }));
}

// The pin's name for a card heading.
export function recordName(id, r) {
  if (id === 'tri' || id === 'nei' || id === 'eia860') return r.name || 'Unnamed facility';
  if (id === 'remediation') return r.name || r.program_number;
  if (id === 'mines') return r.name || `Mine ${r.mine_id}`;
  return `Well ${r.api}`;
}

function triTable(r) {
  const years = [...new Set((r.releases || []).map(x => x[0]))].sort();
  const y = years[years.length - 1];
  const rows = (r.releases || []).filter(x => x[0] === y);
  const quantified = rows.filter(x => x[3] === 'R' && x[6] != null).sort((a, b) => b[6] - a[6]);
  const formA = rows.filter(x => x[3] === 'A').length;
  const top = quantified.slice(0, 8).map(x => `<tr><td>${esc(x[1] || '')}</td><td>${esc(title(x[2]))}</td><td class="num">${esc(fmtKg(x[6]))}</td></tr>`).join('');
  return (y ? `<p class="muted">Reported for ${y}${years.length > 1 ? ` (reports for ${years.join(', ')})` : ''}.</p>` : '')
    + (top ? `<table><thead><tr><th>Medium</th><th>Chemical</th><th>Quantity</th></tr></thead><tbody>${top}</tbody></table>` : '<p>No quantities reported for this year.</p>')
    + (quantified.length > 8 ? `<p class="muted">${quantified.length - 8} more quantified releases.</p>` : '')
    + (formA ? `<p class="muted">${formA} chemical${formA > 1 ? 's' : ''} on Form A: at most 5,000 lb each, no quantity given.</p>` : '');
}

function neiTable(r) {
  const top = (r.emissions || []).filter(x => x[5] != null).sort((a, b) => b[5] - a[5]).slice(0, 8)
    .map(x => `<tr><td>${esc(x[1])}</td><td class="num">${esc(fmtKg(x[5]))}</td><td>${esc(x[6])}</td></tr>`).join('');
  return top ? `<table><thead><tr><th>Pollutant (to air, 2023)</th><th>Quantity</th><th>Basis</th></tr></thead><tbody>${top}</tbody></table>` : '';
}

function eiaTable(r) {
  const g = (r.generators || []).map(x => `<tr><td>${esc(x[1])}</td><td class="num">${esc(x[3])} MW</td><td>${esc(x[5])}</td><td>${esc(x[6] ?? '')}${x[7] ? `–${esc(x[7])}` : ''}</td></tr>`).join('');
  return g ? `<table><thead><tr><th>Generator</th><th>Capacity</th><th>Status</th><th>Years</th></tr></thead><tbody>${g}</tbody></table>` : '';
}

// The card for a pin (HTML). `layer` is one of recordLayers(); `r` its record.
export function recordCard(layer, r) {
  if (layer.card) return layer.card(r);            // a site layer's own card (site-layers-math.js)
  if (isEnv(layer)) return envCard(layer, r);
  const id = layer.id, head = `<div class="pin-card-label">${esc(layer.evidence)} · ${esc(layer.name)}</div><h4>${esc(recordName(id, r))}</h4>`;
  const where = row('Position', `${esc(r.location?.accuracy ? `approximate (${r.location.accuracy})` : 'as recorded')}, ${esc(when(r))}`);
  if (id === 'tri') {
    return `${head}<dl>${row('Parent company', esc(r.parent_company))}${row('Sector', esc(r.sector))}${where}</dl>${triTable(r)}
      <p class="pin-card-note">${esc(layer.section?.caveat || '')}</p>`;
  }
  if (id === 'nei') {
    return `${head}<dl>${row('Source type', esc(r.source_type))}${row('Activity', esc(r.naics_desc))}${where}</dl>${neiTable(r)}
      <p class="pin-card-note">${esc(layer.section?.caveat || '')}</p>`;
  }
  if (id === 'eia860') {
    const cap = Object.entries(r.nameplate_mw || {}).map(([k, v]) => `${v} MW ${k}`).join('; ');
    return `${head}<dl>${row('Sector', esc(r.sector))}${row('Capacity', esc(cap))}${row('Water source', esc(r.water_source))}${row('Record', esc(r.source))}${where}</dl>${eiaTable(r)}
      <p class="pin-card-note">Reported by the plant's operator to the US Energy Information Administration.</p>`;
  }
  if (id === 'remediation') {
    const cls = r.class ? `${esc(r.class)}${r.class_meaning ? ` <span class="muted">(${esc(r.class_meaning)}; meaning as coded here, to check against DEC's glossary)</span>` : ''}` : null;
    const list = (xs, n = 8) => (xs?.length ? esc(xs.slice(0, n).join(', ')) + (xs.length > n ? ` and ${xs.length - n} more` : '') : null);
    return `${head}<dl>${row('Programme', `${esc(r.program_name)} (${esc(r.program_number)})`)}${row('Class', cls)}${row('Contaminants', list(r.contaminants))}${row('Controls (DEC codes)', list(r.controls))}${row('Completed', list(r.projects_completed, 4))}${row('Boundary', r.boundary ? 'drawn on the model (DEC remediation site boundary)' : null)}${where}</dl>
      <p class="pin-card-note">${esc(layer.section?.caveat || 'A regulator\'s record, not a measurement.')}</p>`;
  }
  if (id === 'mines') {
    const a = r.acres || {};
    return `${head}<dl>${row('Permittee', esc(r.permittee || r.permittee_note))}${row('Commodity', esc(r.commodity))}${row('Status', esc(r.status))}${row('Acres affected', a.affected != null ? esc(a.affected) : null)}${row('Underground', r.underground ? 'yes' : null)}${row('First permit', esc(r.first_permit))}${where}</dl>
      <p class="pin-card-note">A DEC mined land permit record.</p>`;
  }
  // wells and orphaned wells
  return `${head}<dl>${row('Operator', esc(r.operator || r.operator_note))}${row('Type (DEC code)', esc(r.type))}${row('Status (DEC code)', esc(r.status))}${row('Formation', esc(r.formation))}${row('Depth', r.depth_ft ? `${esc(r.depth_ft.toLocaleString('en-US'))} ft` : null)}${row('Drilled', esc(r.spudded))}${row('Plugged', esc(r.plugged))}${where}</dl>
    ${r.link ? `<p><a href="${esc(r.link)}" rel="noopener" target="_blank">DEC well record</a></p>` : ''}
    <p class="pin-card-note">${id === 'orphaned' ? 'DEC: an orphaned or abandoned well, not plugged; position approximate (within about 100 m).' : 'A DEC Division of Mineral Resources record.'}</p>`;
}

// Caption lines for the layers shown (kept apart by evidence class).
export function recordsCaption(layers, shown) {
  const on = layers.filter(L => shown.has(L.id) && !isEnv(L)), env = envCaption(layers, shown);
  if (!on.length) return env;
  const parts = on.map(L => `${L.name}: ${SHAPES[L.evidence]}s in ${colourName(L.colour)} (${L.evidence}, ${L.records.length})`);
  const bd = on.some(L => L.id === 'remediation') ? ' Dashed outlines: DEC remediation site boundaries, not application boundaries.' : '';
  return `Pins: ${parts.join('; ')}. Pins at the model edge stand for records up to 2 km beyond it, on their bearing.${bd}${env ? ` ${env}` : ''}`;
}

// Credits for the layers shown, for the caption's sources line.
export const recordsAttribution = (layers, shown) => [...new Set(layers.filter(L => shown.has(L.id)).map(L => L.section?.attribution).filter(Boolean))];

const COLOUR_NAMES = { '#E69F00': 'orange', '#CC79A7': 'pink', '#F0E442': 'yellow', '#D55E00': 'red-orange', '#0072B2': 'blue', '#56B4E9': 'sky blue', '#8B6B3D': 'brown' };
const colourName = c => COLOUR_NAMES[c] || c;
