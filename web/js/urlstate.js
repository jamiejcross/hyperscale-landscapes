// Shareable view state in the page URL:
//   ?site=<id>&style=guthrie|field|anthropogenic&az=<deg>&el=<deg>&ctx=landscape,energy,detail (any of these), geology, screening or none&labels=1&dc=0&water=supply
// (water: the water layers shown, off by default: supply = Scottish Water supply catchments, runoff = SEPA surface-water extents)
// (layers: the site layers shown, off by default: layers=nature,heritage; ids as in data/layers.json site_layers)
// (naei: the NAEI drape shown, off by default: naei=<pollutant>[~site][~<opacity %>])
// (spri: the SPRI pins shown, off by default: spri=1, or spri=<year>~<medium>~<pollutant>[~nolabels] for another selection)
// (ctx: the context view; geology where the link names none; labels=1: labels shown, off by default; dc=0: the proposed data centre hidden; it is shown by default where the planning record has it)
// (eye: the eye-level view, only while it is on: eye=E,N in the region's grid, h lens height (hr its reason outside
//  1.5–1.65 m), dir degrees from grid north, tilt, proj planar|cyl, hfov, surf dtm|dsm, avr 0|1, wire, t local time)
// (style=mossmorran, from links made before that look was retired, opens as guthrie)
// az and el are the CAMERA's angles as seen from the model's centre: az is
// the compass bearing the camera stands at (clockwise from north, so 135 is
// looking from the south-east), el its height above the horizon, held to
// 0–90° (level with the base edge to straight down). (The sun's angles are not in the URL.)
// Pure functions, plus a throttled writer; no other imports, so Node can
// test this file directly.

export const STYLES = ['guthrie', 'field', 'anthropogenic', 'pointcloud'];
const CONTEXT_ORDER = ['landscape', 'energy', 'detail'];
export const CONTEXT_VIEWS = [...Array.from({ length: 7 }, (_, i) => CONTEXT_ORDER.filter((k, b) => (i + 1) >> b & 1).join(',')), 'geology', 'screening'];
const RETIRED = { mossmorran: 'guthrie' };
// Water layers that can be named in ?water= (comma-separated, written in this order).
export const WATER_LAYERS = ['supply', 'runoff'];
export const EL_MIN = 0, EL_MAX = 90;
const SITE_ID = /^[a-z0-9][a-z0-9-]{0,63}$/;

const num = v => (v === null || v.trim() === '' ? NaN : Number(v));
const round1 = v => Math.round(v * 10) / 10;

// Read the view from a query string. Anything missing or invalid is left out.
export function parseView(search) {
  const p = new URLSearchParams(search), out = {};
  const site = p.get('site');
  if (site && SITE_ID.test(site)) out.site = site;
  const style = RETIRED[p.get('style')] || p.get('style');
  if (STYLES.includes(style)) out.style = style;
  const az = num(p.get('az'));
  if (Number.isFinite(az)) out.az = round1(((az % 360) + 360) % 360);
  const el = num(p.get('el'));
  if (Number.isFinite(el)) out.el = round1(Math.min(EL_MAX, Math.max(EL_MIN, el)));
  // Terrain, Electricity Grid and 3km Detail may be on together (in any order; written in this one)
  const ctx = (p.get('ctx') || '').split(',').sort((a, b) => CONTEXT_ORDER.indexOf(a) - CONTEXT_ORDER.indexOf(b)).join(',');
  if (CONTEXT_VIEWS.includes(ctx)) out.ctx = ctx; else if (ctx === 'none') out.ctx = '';
  if (p.get('labels') === '1') out.labels = true;
  else if (p.get('labels') === '0') out.labels = false;
  if (p.get('dc') === '1') out.dc = true;
  else if (p.get('dc') === '0') out.dc = false;
  if (p.has('water')) out.water = WATER_LAYERS.filter(w => p.get('water').split(',').includes(w)).join(',');
  if (p.has('layers')) out.layers = p.get('layers').split(',').filter(k => SITE_ID.test(k)).slice(0, 20).join(',');
  if (p.has('eye')) { const v = parseEye(p); if (v) out.eye = v; }
  if (p.has('spri')) { const v = parseSpri(p.get('spri')); if (v) out.spri = v; }
  if (p.has('naei')) { const v = parseNaei(p.get('naei')); if (v) out.naei = v; }
  return out;
}

// The query string for a view, keeping any other parameters already there.
// A key set to null or undefined is removed.
export function viewSearch(search, view) {
  const p = new URLSearchParams(search);
  for (const k of ['site', 'style', 'az', 'el', 'ctx', 'labels', 'dc', 'water', 'spri', 'naei', 'layers', 'eye']) {
    if (!(k in view)) continue;
    const v = view[k];
    if (k === 'eye') { for (const q of EYE_KEYS) p.delete(q); for (const [q, w] of Object.entries(eyeParams(v))) p.set(q, w); continue; }
    if (k === 'layers') { if (v) p.set('layers', v); else p.delete('layers'); continue; }
    if (k === 'ctx') { if (v == null) p.delete(k); else p.set(k, v || 'none'); continue; }       // '': every view off
    if (k === 'labels') { if (v === true) p.set(k, '1'); else p.delete(k); continue; }
    if (k === 'water') { const w = WATER_LAYERS.filter(x => String(v || '').split(',').includes(x)).join(','); if (w) p.set(k, w); else p.delete(k); continue; }
    if (k === 'naei') { const w = naeiParam(v); if (w) p.set(k, w); else p.delete(k); continue; }
    if (k === 'spri') { const w = spriParam(v); if (w) p.set(k, w); else p.delete(k); continue; }
    if (k === 'dc') { if (v === false) p.set(k, '0'); else p.delete(k); continue; }   // on by default: only dc=0 is written
    if (v === null || v === undefined || (typeof v === 'number' && !Number.isFinite(v))) { p.delete(k); continue; }
    if (k === 'az') p.set(k, String(Math.round(((v % 360) + 360) % 360)));
    else if (k === 'el') p.set(k, String(Math.round(Math.min(EL_MAX, Math.max(EL_MIN, v)))));
    else p.set(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : '';
}

// Write the view to the address bar at most every `ms` milliseconds (the
// last call always lands). `get` returns the current view object, or null to leave the address alone.
export function urlWriter(get, ms = 300) {
  let timer = null, last = 0;
  const write = () => {
    timer = null; last = Date.now();
    try {
      const v = get(); if (!v) return;      // nothing to write just now
      const s = viewSearch(location.search, v);
      if (s !== location.search) history.replaceState(history.state, '', `${location.pathname}${s}${location.hash}`);
    } catch { /* some file:// pages refuse; the view still works */ }
  };
  return () => {
    if (timer) return;
    timer = setTimeout(write, Math.max(0, ms - (Date.now() - last)));
  };
}

// The eye-level view in the URL. Everything is written, so a link always
// gives the same picture; anything out of range is dropped on reading.
const EYE_KEYS = ['eye', 'h', 'hr', 'dir', 'tilt', 'proj', 'hfov', 'surf', 'veg', 'leaf', 'avr', 'wire', 't'];
export function eyeParams(v) {
  if (!v || !Number.isFinite(v.E) || !Number.isFinite(v.N)) return {};
  const n = (x, d) => String(+Number(x).toFixed(d));
  return { eye: `${n(v.E, 1)},${n(v.N, 1)}`, h: n(v.h, 2), ...(v.reason ? { hr: v.reason.slice(0, 80) } : {}), dir: n(((v.dir % 360) + 360) % 360, 1), tilt: n(v.tilt || 0, 1),
    proj: v.proj === 'cyl' ? 'cyl' : 'planar', hfov: n(v.hfov, 1), surf: v.surf === 'dtm' ? 'dtm' : 'dsm', ...(v.veg === 'surface' ? { veg: 'surface' } : {}), ...(v.leaf ? { leaf: v.leaf } : {}), avr: v.avr === 0 ? '0' : '1', ...(v.wire ? { wire: '1' } : {}), t: v.t };
}
export function parseEye(p) {
  const m = /^(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)$/.exec(p.get('eye') || ''); if (!m) return null;
  const out = { E: +m[1], N: +m[2] }, set = (k, q, lo, hi) => { const v = num(p.get(q)); if (Number.isFinite(v) && v >= lo && v <= hi) out[k] = v; };
  set('h', 'h', 0.1, 200); set('dir', 'dir', 0, 360); set('tilt', 'tilt', -10, 10); set('hfov', 'hfov', 10, 180);
  if (p.get('hr')) out.reason = p.get('hr').slice(0, 80);
  if (['planar', 'cyl'].includes(p.get('proj'))) out.proj = p.get('proj');
  if (['dtm', 'dsm'].includes(p.get('surf'))) out.surf = p.get('surf');
  if (p.get('veg') === 'surface') out.veg = 'surface';
  if (['bare', 'in'].includes(p.get('leaf'))) out.leaf = p.get('leaf');   // left out: the leaves follow the date
  if (['0', '1'].includes(p.get('avr'))) out.avr = +p.get('avr');
  if (p.get('wire') === '1') out.wire = true;
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(p.get('t') || '')) out.t = p.get('t');
  return out;
}

// The SPRI pins in the URL. { on, year, medium, pollutant, labels } <-> '1' or
// 'year~medium~pollutant[~nolabels]' (medium and pollutant 'all' for all);
// null when the pins are off. The year is omitted (empty) for the default.
export function spriParam(v) {
  if (!v || !v.on) return null;
  const parts = [v.year ?? '', v.medium ?? 'all', v.pollutant ?? 'all'];
  if (v.labels === false) parts.push('nolabels');
  const s = parts.join('~');
  return s === '~all~all' ? '1' : s;
}
export function parseSpri(s) {
  if (s == null || s === '0' || s === '') return null;
  if (s === '1') return { on: true };
  const [y, medium = 'all', pollutant = 'all', flag] = String(s).split('~');
  const year = /^\d{4}$/.test(y) ? +y : undefined;
  const out = { on: true, medium: medium.slice(0, 40), pollutant: pollutant.slice(0, 120) };
  if (year) out.year = year;
  if (flag === 'nolabels') out.labels = false;
  return out;
}

// The NAEI drape in the URL. { on, pollutant, mode, opacity } <-> 'nox',
// 'nox~site', 'nox~~60' (opacity in %); null when off. Defaults are left out.
const NAEI_CODE = /^[a-z0-9_]{1,12}$/;
export function naeiParam(v, defaults = { mode: 'sites', opacity: 0.7 }) {
  if (!v || !v.on || !NAEI_CODE.test(v.pollutant || '')) return null;
  const mode = v.mode === 'site' ? 'site' : '', op = v.opacity != null && Math.abs(v.opacity - defaults.opacity) > 0.004 ? String(Math.round(v.opacity * 100)) : '';
  return [v.pollutant, mode, op].join('~').replace(/~+$/, '');
}
export function parseNaei(s) {
  const [pollutant, mode, op] = String(s || '').split('~');
  if (!NAEI_CODE.test(pollutant || '')) return null;
  const out = { on: true, pollutant };
  if (mode === 'site') out.mode = 'site';
  const n = Number(op);
  if (op && Number.isFinite(n) && n >= 10 && n <= 100) out.opacity = n / 100;
  return out;
}
