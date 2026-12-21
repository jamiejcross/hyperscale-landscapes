// DEC "Environmental Quality Layers" inside a New York model (bundle section
// `environment`, pipeline providers/dec_environment.py): the groups, the kinds
// of record in each, and their legend, card and Data notes line. Each group is
// one record layer (record-pins-math.js recordLayers), drawn as square pins
// with a letter for the kind, plus lines and tinted outlines where DEC maps a
// stream or an area. Evidence class REGULATORY. Screen only: print files never
// read the section. Pure functions, for tests.

const K = (letter, name) => ({ letter, name });

// Groups in panel order. why: the panel's explanation.
export const ENV_GROUPS = [
  { id: 'env-water', group: 'water', name: 'Water quality', colour: '#2b6cb0', heightMm: 10,
    kinds: { waterbody: K('W', 'Assessed water body'), plan: K('C', 'Clean water plan'), biology: K('B', 'Stream biology sample') },
    why: 'Lakes, rivers and streams that DEC has assessed, coloured by the category DEC gives each one; DEC\'s clean water plans; and stream biology samples. DEC assesses a whole water body: only the part on the model is drawn. "Needs Verification" and "Unassessed" do not mean the water is clean or polluted.' },
  { id: 'env-air', group: 'air', name: 'Air', colour: '#6a3d9a', heightMm: 12,
    kinds: { air_title_v: K('V', 'Air permit, Title V (major facility)'), air_state: K('S', 'Air permit, state facility'),
      air_registration: K('R', 'Air facility registration'), air_study: K('A', 'Community air quality study') },
    why: 'Facilities with a DEC air permit or registration, and community air quality studies. A permit sets limits on what a facility may emit; it does not say what was emitted.' },
  { id: 'env-storage', group: 'storage', name: 'Bulk storage', colour: '#7f1d1d', heightMm: 8,
    kinds: { petroleum: K('P', 'Petroleum bulk storage'), chemical: K('C', 'Chemical bulk storage'), major_oil: K('M', 'Major oil storage') },
    why: 'Sites registered with DEC to store petroleum or chemicals in bulk. Many are past registrations with no tanks now listed: the card gives the number. A registration does not mean a spill or leak.' },
  { id: 'env-waste', group: 'waste', name: 'Waste', colour: '#556b2f', heightMm: 14,
    kinds: { landfill: K('L', 'Active landfill'), old_landfill: K('I', 'Inactive landfill'), transfer: K('T', 'Transfer station'),
      debris: K('D', 'Construction and demolition debris'), recyclables: K('R', 'Recycling facility'), vehicles: K('V', 'Vehicle dismantling'), scrap: K('S', 'Scrap metal processor') },
    why: 'Landfills, active and inactive, and facilities that handle waste under a DEC permit or registration.' },
  { id: 'env-permits', group: 'permits', name: 'Water permits', colour: '#0b7a75', heightMm: 16,
    kinds: { wastewater: K('E', 'Wastewater discharge permit'), stormwater: K('I', 'Industrial stormwater permit'), withdrawal: K('X', 'Water withdrawal report'), dam: K('D', 'Dam') },
    why: 'Facilities that DEC permits to discharge wastewater or industrial stormwater, or that report water withdrawals to DEC, and dams in DEC\'s inventory.' },
  { id: 'env-cleanup', group: 'cleanup', name: 'Cleanup controls', colour: '#c2187a', heightMm: 11,
    kinds: { easement: K('E', 'Environmental easement'), sediment_cap: K('S', 'Sediment cap or cover') },
    why: 'Land under an environmental easement, which limits its use after a cleanup, and areas of river or lake bed that DEC lists as capped, covered or left uncapped. The remediation sites themselves are in Contaminated land remediation.' },
  { id: 'env-public', group: 'public', name: 'Public record', colour: '#4b5563', heightMm: 9,
    kinds: { ej_area: K('J', 'Potential environmental justice area'), hearing: K('H', 'DEC hearing'), consent_order: K('O', 'Order on consent') },
    why: 'Census block groups that DEC lists as potential environmental justice areas, where household income or minority population passes DEC\'s threshold; DEC hearings; and orders on consent, which are agreements between DEC and a respondent. An order\'s pin can be at the respondent\'s office. Records that name an individual are left out.' },
];

// DEC's assessment categories for water bodies. Unknown categories are grey.
export const WATER_COLOURS = { Impaired: '#d7191c', 'Minor Impacts': '#e07b39', 'Needs Verification': '#b8860b', Unassessed: '#777777', 'No Known Impacts': '#2c7bb6' };
export const envColour = (L, r) => (r.colour ? r.colour : r.kind === 'waterbody' ? WATER_COLOURS[r.category] || '#777777' : L.colour);
export const isEnv = L => !!L?.env;

// The record layers for a bundle's environment section, in the form of record-pins-math.js RECORD_LAYERS.
export function envLayers(bundle) {
  const sec = bundle?.environment;
  return ENV_GROUPS.map(({ group, ...G }) => {
    const records = (sec?.records || []).filter(r => r.group === group && G.kinds[r.kind] && r.in_bbox);
    return records.length ? { ...G, name: `${G.name} (NYS DEC)`, short: G.name, env: true, evidence: 'REGULATORY', section: sec, records } : null;
  }).filter(Boolean);
}

// The legend of the groups shown: [{ title, rows: [{ letter, colour, shape, text, n }] }],
// one row per kind (or water body category) with a record on this model.
export function envLegend(layers, shown) {
  return layers.filter(L => isEnv(L) && shown.has(L.id)).map(L => {
    const rows = new Map();
    const order = Object.keys(L.kinds);
    for (const r of [...L.records].sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind))) {
      const k = L.kinds[r.kind], text = r.kind === 'waterbody' ? `${k.name}: ${r.category}` : k.name;
      const drawn = r.lines ? 'line' : r.area ? 'outline' : null;
      const row = rows.get(text) || { letter: k.letter, colour: envColour(L, r), shape: null, text, n: 0 };
      row.n++; row.shape ||= drawn; rows.set(text, row);
    }
    return { id: L.id, title: L.short, rows: [...rows.values()] };
  });
}
const rowText = r => `${r.text} (${r.n}${r.shape ? `; pin and ${r.shape}` : ''})`;
// The legend as items for the key drawn into saved images (scene/legend.js).
export const envKeyItems = legend => legend.flatMap(g => g.rows.map(r => ({ colour: r.colour, text: `${r.letter}: ${rowText(r)}` })));

const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
// Styled in place, so it looks the same in the offline viewer (which has its own stylesheet).
export function envLegendHTML(legend) {
  return '<div class="pol-legend" style="font-size:.85rem">' + legend.map(g => `<h4 style="margin:.6rem 0 .25rem">${esc(g.title)}</h4>` + g.rows.map(r =>
    `<div data-env-legend-row style="display:flex;align-items:center;gap:.45rem;margin:.15rem 0"><span aria-hidden="true" style="flex:none;width:1.15rem;height:1.15rem;display:inline-flex;align-items:center;justify-content:center;background:${r.colour};color:#fff;border:1.5px solid #221d18;font:700 11px/1 Inter,sans-serif">${r.letter}</span><span>${esc(rowText(r))}</span></div>`).join('')).join('') + '</div>';
}

// The Data notes line while any group is shown.
export function envCaption(layers, shown) {
  const on = layers.filter(L => isEnv(L) && shown.has(L.id));
  if (!on.length) return null;
  const s = on[0].section, kinds = new Set(on.flatMap(L => L.records.map(r => r.kind)));
  const titles = [...new Set((s.sources || []).filter(x => kinds.has(x.kind)).map(x => x.layer.replace(/ -(?=\S)/g, ' - ').trim()))];
  return `Environmental quality (REGULATORY): ${on.map(L => `${L.short.toLowerCase()} (${L.records.length})`).join(', ')}. `
    + `Source: New York State Department of Environmental Conservation, DECinfo Locator (${s.portal}), Environmental Quality Layers: ${titles.join('; ')}; retrieved ${s.fetched}. `
    + `Only records inside the model area are shown. ${s.caveat}`;
}

// The card for one record.
export function envCard(L, r) {
  const row = (k, v) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`;
  const link = /^https:\/\//.test(r.link || '') ? `<p><a href="${esc(r.link)}" rel="noopener" target="_blank">DEC record</a></p>` : '';
  return `<div class="pin-card-label">${esc(L.evidence)} · ${esc(L.name)}</div><h4>${esc(r.name || 'Unnamed record')}</h4>`
    + `<dl>${row('Record', L.kinds[r.kind].name)}${(r.fields || []).map(([k, v]) => row(k, v)).join('')}${r.covers_model ? row('Area', 'covers the whole model; the pin is in the middle') : ''}</dl>`
    + `${link}<p class="pin-card-note">${esc(L.section?.caveat || '')}</p>`;
}
