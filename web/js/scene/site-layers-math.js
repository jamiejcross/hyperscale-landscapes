// The site layers (docs/claude-code-prompt-seven-layers.md): which rows a
// site's bundle gives, and their captions, legends, tables and cards. Pure
// functions, so Node can test them. The rows are listed in data/layers.json
// (`site_layers`); the data is in the bundle's own sections, all of one form
// (pipeline providers/site_layers.py): areas, points, edge, nearest, drapes.
// Screen and artefact only: the print never reads them.
import { compass } from './water-supply-math.js';

// The bundle sections drawn as site layers (data/sections.js packs the same list).
export const SITE_SECTIONS = ['nature', 'heritage', 'community', 'grid', 'connectivity', 'night_lights', 'historic_maps', 'visibility'];
export const siteSections = b => { const out = Object.fromEntries(SITE_SECTIONS.filter(k => b?.[k]).map(k => [k, b[k]])); return Object.keys(out).length ? out : null; };

export const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
export const km = m => (m < 1000 ? `${Math.round(m / 10) * 10} m` : `${+(m / 1000).toFixed(m < 9950 ? 1 : 0)} km`);
export const where = n => (n.m === 0 ? 'on the site' : `${km(n.m)} ${compass(n.bearing)}`);

// The rows a bundle gives: { ...registry entry, sec, types, areas, points, edge, classes }.
export function siteRows(sections, registry) {
  const out = [];
  for (const def of registry || []) {
    const sec = sections?.[def.section];
    if (!sec) continue;
    if (def.kind === 'drape') { const d = sec.drapes?.[def.drape]; if (d) out.push({ ...def, sec, data: d }); continue; }
    const types = (def.types || []).filter(t => t.id in (sec.nearest || {}));
    if (!types.length) continue;
    const ids = new Set(types.map(t => t.id)), mine = xs => (xs || []).filter(x => ids.has(x.type));
    out.push({ ...def, sec, types, areas: mine(sec.areas), points: mine(sec.points), edge: mine(sec.edge) });
  }
  return out;
}
// A drape of measured cells (night lights): the latest year in the bundle, the only one shown (JC, 28 Dec 2026).
export const yearOf = d => (d.grid.years.includes(d.year) ? d.year : d.grid.years.at(-1));
export const classOf = (v, breaks) => breaks.reduce((n, b) => n + (v >= b), 0);
export function cellsOf(d, year = yearOf(d)) {
  const G = d.grid, vals = G.values[G.years.indexOf(year)], out = [];
  vals.forEach((v, i) => { if (v != null) out.push({ x: G.x0_m + (i % G.w) * G.dx_m, y: G.y_top_m - Math.floor(i / G.w) * G.dy_m, w: G.dx_m, h: G.dy_m, c: classOf(v * G.scale, d.breaks) }); });
  return out;                                            // x, y: the cell's north-west corner, app metres
}
// The classes on a W x H metre model that year, with their shares.
export function setYear(d, year, W, H) {
  d.year = year;
  const by = new Map(), over = (a, b, n) => Math.max(0, Math.min(b, n) - Math.max(a, 0));
  for (const k of cellsOf(d, year)) { const s = over(k.x, k.x + k.w, W) * over(k.y - k.h, k.y, H) / (W * H); if (s) by.set(k.c, (by.get(k.c) || 0) + s); }
  d.classes = [...by].filter(([, s]) => s > 0.00005).sort((a, b) => a[0] - b[0]).map(([c, share]) => ({ c, share }));
  return d;
}
// What a layer draws across the detail ring (pipeline providers/ring_layers.py): the class areas of
// a drape and the outlines of a boundary layer, in app metres, model included. Null where it stays on the model.
export const ringClasses = row => row.data?.ring?.classes || null;
export const ringAreas = row => (row.kind === 'drape' ? null : row.types?.some(t => t.id === 'council') && row.sec.ring_areas?.length ? row.sec.ring_areas : null);
export const reachesRing = row => !!(row.data?.grid || row.data?.raster || ringClasses(row) || ringAreas(row));
// A drape's classes on the model and, where it goes on past it, with its surroundings: [{ c, share, share_ring? }].
export function drapeClasses(row) {
  const far = ringClasses(row); if (!far) return row.data.classes;
  const on = new Map(row.data.classes.map(c => [c.c, c.share]));
  return [...new Set([...on.keys(), ...far.map(c => c.c)])].sort((a, b) => a - b).map(c => ({ c, share: on.get(c) || 0, share_ring: far.find(k => k.c === c)?.share ?? 0 }));
}
const typeOf = (row, id) => row.types.find(t => t.id === id);
export const onModel = row => row.types.reduce((n, t) => n + (row.sec.counts?.[t.id]?.on_model || 0), 0);
export const rowCount = row => (row.kind === 'drape' ? (row.data.classes.length || row.data.image ? '' : ' (none here)') : ` (${onModel(row) || 'none'} on the model)`);
export const colourOf = (row, r) => { const t = typeOf(row, r.type); return (r.category && t.category_colours?.[r.category]) || t.colour; };

// Pins for createRecordPins (record-pins.js), one layer per row with points on the model.
export function sitePinLayers(rows) {
  return rows.filter(r => r.kind !== 'drape' && r.points.length).map(row => {
    const kinds = {};
    for (const t of row.types) {
      if (t.categories) for (const [c, name] of Object.entries(t.categories)) kinds[`${t.id}:${c}`] = { letter: c, name };
      kinds[t.id] = { letter: t.letter || '', name: t.name };
    }
    return { id: row.id, name: row.name, short: row.name, evidence: row.label, colour: row.types[0].colour, env: true, heightMm: row.pin_mm || 4, kinds, card: r => siteCard(row, r.src),
      records: row.points.map(p => ({ kind: p.category && kinds[`${p.type}:${p.category}`] ? `${p.type}:${p.category}` : p.type, app: p.app, in_bbox: p.in_bbox, bearing_deg: p.edge_bearing, outside_m: p.outside_m,
        colour: colourOf(row, p), src: p })) };
  });
}

// Beyond the model: the nearest place of each type that has none on the model.
export const nearestEdges = row => row.types.filter(t => !(row.sec.counts?.[t.id]?.on_model)).map(t => row.edge.find(e => e.type === t.id)).filter(Boolean);

// The floating labels: the largest areas of each type on the model, then the
// nearest of each type beyond it (on the slab edge, on its bearing).
export const MAX_LABELS = 5;            // per row, so the labels stay in view
export function siteLabels(row) {
  if (row.kind === 'drape' || row.labels === false) return [];
  const out = [], named = new Set();
  const on = row.areas.filter(a => a.clip?.length).sort((a, b) => b.area_ha - a.area_ha);
  for (const a of on) {
    if (named.has(a.name) || out.length >= MAX_LABELS) continue;
    named.add(a.name);
    const t = typeOf(row, a.type), more = a.continues ? ` · continues ${compass(a.continues.bearing)}` : '';
    out.push({ area: a, title: a.name, note: `${t.short}${['council', 'town', 'village'].includes(a.type) ? '' : ` · ${a.area_ha.toLocaleString('en-GB')} ha`}${more}`, colour: t.colour });
  }
  for (const e of nearestEdges(row)) {
    const t = typeOf(row, e.type);
    if (out.length < MAX_LABELS) out.push({ app: e.app, title: e.name, note: `${t.short} · ${km(e.m)} ${compass(e.bearing)}, beyond the model`, colour: t.colour });
  }
  return out;
}

// With the ring on, the names of the largest areas out there that have no label on the model.
export const MAX_RING_LABELS = 8;
export function ringLabels(row) {
  const named = new Set(siteLabels(row).map(l => l.title));
  return (row.labels === false ? null : ringAreas(row) || [])?.filter(a => !named.has(a.name)).slice(0, MAX_RING_LABELS)
    .map(a => { const t = typeOf(row, a.type); return { area: a, title: a.name, note: t.short, colour: t.colour }; }) || [];
}

// Table: the nearest of each type to the site, with "none within 5 km" where there is none.
export function nearestRows(row) {
  const s = row.sec;
  return row.types.map(t => {
    const n = s.nearest[t.id], within = km(s.searched_m?.[t.id] || s.search_m);
    return { type: t.name, name: n ? n.name : `none within ${within}`, where: n ? where(n) : '', on: s.counts?.[t.id]?.on_model || 0 };
  });
}
export function nearestHTML(row) {
  return `<table class="site-table"><caption>Nearest to the site, measured from ${esc(row.sec.measured_from)}</caption><thead><tr><th scope="col">Type</th><th scope="col">Nearest</th><th scope="col">Distance</th></tr></thead><tbody>`
    + nearestRows(row).map(r => `<tr><td>${esc(r.type)}</td><td>${esc(r.name)}</td><td>${esc(r.where)}</td></tr>`).join('') + '</tbody></table>';
}

// Legend rows: { colour, hatch, letter, text }, only what is drawn: on the model, and with `ring` on the detail ring too.
export function siteLegend(row, { ring = false } = {}) {
  if (row.data?.image) return row.data.image.sheets.map(s => ({ colour: '#cbb994', text: `${s.name} quadrangle, 1:${s.scale.toLocaleString('en-GB')}, ${s.edition}${s.surveyed ? `, surveyed ${s.surveyed}` : ''}` }));
  const cells = ring && row.data?.grid ? [...new Set(cellsOf(row.data).map(k => k.c))].sort((a, b) => a - b).map(c => ({ c })) : null;
  if (row.kind === 'drape') return (cells || (ring && ringClasses(row) ? drapeClasses(row) : row.data.classes)).map(c => { const k = (row.classes || row.data.legend).find(x => x.c === c.c); return { colour: k.colour, text: k.name }; });
  const out = [];
  for (const t of row.types) {
    const n = row.sec.counts?.[t.id]?.on_model || 0;
    const pts = row.points.filter(p => p.type === t.id), areas = row.areas.filter(a => a.type === t.id && a.clip?.length);
    const far = ring ? (ringAreas(row) || []).filter(a => a.type === t.id).length : 0;
    if (areas.length || far) out.push({ colour: t.colour, hatch: t.hatch, text: `${t.name} (${far || areas.length})` });
    if (pts.length && t.categories) for (const [c, name] of Object.entries(t.categories)) { const k = pts.filter(p => p.category === c).length; if (k) out.push({ colour: t.category_colours[c], letter: c, text: `${t.name}, ${name} (${k})` }); }
    else if (pts.length) out.push({ colour: t.colour, letter: t.letter || '', text: `${t.name} (${pts.length})` });
    if (!n && row.edge.some(e => e.type === t.id)) out.push({ colour: t.colour, arrow: true, text: `${t.name}: none on the model; arrow to the nearest` });
  }
  return out;
}
const HATCH_CSS = { diag: 45, back: 135, horizontal: 0, vertical: 90 };
export function swatchCSS(k) {
  const line = d => `repeating-linear-gradient(${d}deg,${k.colour} 0 1px,transparent 1px 4px)`;
  const bg = !k.hatch ? k.colour : k.hatch in HATCH_CSS ? line(HATCH_CSS[k.hatch]) : k.hatch === 'cross' ? `${line(45)},${line(135)}` : k.hatch === 'grid' ? `${line(0)},${line(90)}`
    : k.hatch === 'dots' ? `radial-gradient(circle,${k.colour} 1px,transparent 1.4px) 0 0/4px 4px` : 'transparent';
  return `background:${bg};${k.hatch ? `border:1.5px solid ${k.colour};box-sizing:border-box` : ''}`;
}
export function siteLegendHTML(row, o) {
  return siteLegend(row, o).map(k => `<div class="site-leg"><span class="swatch" aria-hidden="true" style="${swatchCSS(k)}${k.letter ? ';color:#fff;font:700 10px/14px Inter,sans-serif;text-align:center' : ''}">${k.arrow ? '' : k.letter || ''}</span><span>${esc(k.text)}</span></div>`).join('');
}

// People within 1, 2 and 5 km (community): modelled, so rounded and given with its range.
export const people = n => (n < 100 ? Math.round(n / 5) * 5 : n < 1000 ? Math.round(n / 10) * 10 : Math.round(n / 100) * 100).toLocaleString('en-GB');
export const withinText = p => (p?.within ? ` People living nearby (MODELLED, area weighted, ${p.year}): ${p.within.map(w => `about ${people(w.people)} within ${km(w.m)}`).join('; ')}.` : '');

// The Data notes line for one shown row, made from the bundle.
export function rowCaption(row) {
  const s = row.sec, head = `${row.name} (${row.label})`;
  const said = s.statement ? ` ${s.statement}` : '';
  if (row.data?.image) return `${head}: ${row.data.note}`;
  if (row.data?.grid) { const L = s.lights, u = row.data.unit; return `${head}: the map shows ${yearOf(row.data)}. At the site, ${L.last.value} ${u}. ${L.brightest.value < row.data.breaks[0] ? `No square within ${km(L.brightest.within_m)} reaches ${row.data.breaks[0]}` : `Brightest within ${km(L.brightest.within_m)}, ${L.brightest.value} ${where(L.brightest)}`}. ${row.data.note}`; }
  if (row.kind === 'drape') return `${head}: ${drapeClasses(row).length ? `${drapeClasses(row).map(c => `${(row.classes || row.data.legend).find(x => x.c === c.c).name.split(':')[0]}, ${(c.share * 100).toFixed(c.share && c.share < 0.01 ? 1 : 0)}% of the model${c.share_ring == null ? '' : ` (${(c.share_ring * 100).toFixed(c.share_ring < 0.01 ? 1 : 0)}% with its surroundings)`}`).join('; ')}` : 'none on this model'}.${row.data.note ? ` ${row.data.note}` : ''}${said}${withinText(s.population)}`;
  const on = [...new Set([...row.areas.filter(a => a.clip?.length), ...row.points.filter(p => p.in_bbox)].map(a => a.name))];
  const many = on.length > 6;
  const near = row.types.filter(t => !(s.counts?.[t.id]?.on_model)).map(t => { const n = s.nearest[t.id]; return n ? `${t.short} ${where(n)}` : null; }).filter(Boolean);
  const none = row.types.filter(t => !s.nearest[t.id]).map(t => t.short);
  return `${head}: ${on.length ? `on the model, ${many || row.labels === false ? `${onModel(row)} (${row.types.map(t => [t.short, s.counts?.[t.id]?.on_model || 0]).filter(([, n]) => n).map(([a, n]) => `${a} ${n}`).join(', ')})` : on.join('; ')}` : 'none on the model'}.`
    + (near.length ? ` Nearest: ${near.join('; ')}.` : '') + (none.length ? ` None within ${km(s.search_m)}: ${none.join(', ')}.` : '') + said;
}
export function siteCaption(rows, shown) {
  const on = rows.filter(r => shown.has(r.id));
  const notes = [...new Set(on.filter(r => r.kind !== 'drape' && r.sec.caveat).map(r => r.sec.caveat))];
  const said = new Set(), once = on.map(r => {            // a section's own sentence is said once, though two rows share it
    const st = r.sec.statement, t = rowCaption(r);
    if (st && said.has(st)) return t.replace(` ${st}`, '');
    said.add(st); return t;
  });
  return on.length ? [...once, ...notes].join(' ') : null;
}
export function siteAttribution(rows, shown) {
  const out = new Set();
  for (const r of rows) if (shown.has(r.id)) for (const k of r.kind === 'drape' ? [r.drape] : r.types.map(t => t.id)) if (r.sec.attribution?.[k]) out.add(r.sec.attribution[k].replace(/\.$/, ''));
  return [...out];
}

// The card for one pin.
export function siteCard(row, r) {
  const t = typeOf(row, r.type), dd = (k, v) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`;
  return `<div class="pin-card-label">${esc(row.label)} · ${esc(t.name)}</div><h4>${esc(r.name)}</h4><dl>${(r.fields || []).map(([k, v]) => dd(k, v)).join('')}${dd('From the site', where({ m: r.m, bearing: r.bearing ?? 0 }))}</dl>`
    + (/^https:\/\//.test(r.link || '') ? `<p><a href="${esc(r.link)}" rel="noopener" target="_blank">The publisher's record</a></p>` : '');
}
