// What an eye-level picture says about itself (eye-level brief, stage 4): one
// set of facts, used by the caption, the A3 sheet, the method note and the
// manifest, so they cannot disagree. No DOM: tested in Node.
//
// A STATE is the view as it is shared (urlstate.js ?eye=): coordinates and
// direction in the region's grid. toView() turns it into what the scene draws.
import { formatHeight, formatLength } from '../region.js';
import { captionLine as dcCaptionLine } from './datacentre-math.js';
import { CURVATURE, LENS, PLANAR, CYL, TILT_MAX, bearingTo, checkLens, gridRef, localToUTC, sunPosition, vfovFromHfov } from './eyelevel-math.js';
import { nearDwelling, siteCentre } from './eyelevel-land.js';

const M_LAT = 111320, clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const COMPASS = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW'];
export const compass = d => COMPASS[Math.round(((d % 360) + 360) % 360 / 22.5) % 16];

export function toLonLat(pack, x, y) {
  const b = pack.bbox; return [b.min_lon + x / (M_LAT * Math.cos((b.min_lat + b.max_lat) / 2 * Math.PI / 180)), b.min_lat + y / M_LAT];
}
// Today at 12:00, by the site's own clock.
export function defaultTime(region, now = new Date()) {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: region === 'US-NY' ? 'America/New_York' : 'Europe/London', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(now).map(q => [q.type, q.value]));
  return `${p.year}-${p.month}-${p.day}T12:00`;
}
// Broadleaved trees are taken to be in leaf from May to October, unless the user chooses otherwise.
export const leafAt = time => { const m = +String(time).slice(5, 7); return m >= 5 && m <= 10 ? 'in' : 'bare'; };
// A block of the stated size in a position this tool chose: what can be seen of it says nothing about the proposal.
export const isPlaced = pack => !!pack.items?.length && pack.items.every(i => i.kind === 'extent');
// A complete, valid state from a partial one (a link, a viewpoint, a click).
export function fullState(s, land, now = new Date()) {
  const pack = land.pack, F = land.frame, [x, y] = F.toApp(s.E, s.N), proj = s.proj === 'cyl' ? 'cyl' : 'planar';
  let h = Number.isFinite(s.h) ? s.h : LENS.default, reason = s.reason || null;
  try { checkLens(h, reason); } catch { h = LENS.default; reason = null; }
  if (h >= LENS.min && h <= LENS.max) reason = null;
  const time = localToUTC(s.t, pack.region) ? s.t : defaultTime(pack.region, now);
  const dir = Number.isFinite(s.dir) ? ((s.dir % 360) + 360) % 360 : Math.round(F.toGridBearing(x, y, bearingTo([x, y], siteCentre(pack))) * 10) / 10 % 360;
  return { E: Math.round(s.E * 10) / 10, N: Math.round(s.N * 10) / 10, h, reason, dir, tilt: clamp(s.tilt || 0, -TILT_MAX, TILT_MAX), proj,
    hfov: proj === 'cyl' ? clamp(Number.isFinite(s.hfov) && s.hfov !== PLANAR.hfov ? s.hfov : CYL.hfov, CYL.min, CYL.max) : PLANAR.hfov,
    surf: s.surf === 'dtm' || !land.hasSurface ? 'dtm' : 'dsm', ...(land.trees ? { veg: s.veg === 'surface' ? 'surface' : 'trees', leaf: ['bare', 'in'].includes(s.leaf) ? s.leaf : leafAt(time) } : {}), avr: s.avr === 0 ? 0 : 1, wire: s.avr !== 0 && !!s.wire,
    t: time, labels: !!s.labels, dc: s.dc !== false, round: !!s.round, name: s.name || null, kind: s.kind || null, id: s.id || null };
}
export function toView(S, land) {
  const F = land.frame, [x, y] = F.toApp(S.E, S.N), [lon, lat] = toLonLat(land.pack, x, y), u = localToUTC(S.t, land.pack.region);
  return { x, y, h: S.h, reason: S.reason, dir: F.toAppBearing(x, y, S.dir), tilt: S.tilt, proj: S.proj, hfov: S.hfov, surf: S.surf, veg: S.veg, leaf: S.leaf, avr: S.avr, wire: S.wire, labels: S.labels, dc: S.dc,
    sun: u && sunPosition(u.year, u.month, u.day, u.hours, lat, lon) };
}

const pct = f => (f <= 0 ? 0 : f >= 1 ? 100 : clamp(Math.round(f * 20) * 5, 5, 95));
const km = m => (m >= 1000 ? `${+(m / 1000).toFixed(1)} km` : `${Math.round(m / 10) * 10} m`);
const day = (s, us) => new Date(`${s}:00Z`).toLocaleDateString(us ? 'en-US' : 'en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });

// All the facts of a view, as text. P: what the scene worked out for the
// viewpoint (eyelevel.js place): cam, sight, toRed, toBuilding, ridges.
// t: the interface strings (eye.*). scale: the enlargement on a sheet, or null.
export function eyeFacts(S, land, P, t, { scale = null, sheetHfov = null } = {}) {
  const pack = land.pack, us = pack.region === 'US-NY', R = pack.region, v = toView(S, land), L = m => formatLength(m, R), Hh = m => formatHeight(m, R);
  const f = {}, items = pack.items || [], drawn = S.dc && items.length > 0, placed = isPlaced(pack);
  f.type = t('eye.type');
  f.avr = t(S.avr === 0 ? 'eye.avr0' : 'eye.avr1');
  if (!drawn) f.avr = t('eye.avr.none');
  f.projection = S.proj === 'cyl' ? t('eye.proj.cyl.name') : t('eye.proj.planar.name');
  f.hfov = `${+(sheetHfov ?? S.hfov).toFixed(1)}°`; f.vfov = `${vfovFromHfov(PLANAR.hfov).toFixed(1)}°`;
  f.tilt = S.tilt ? t('eye.tilt.cap', { d: `${S.tilt > 0 ? '+' : '−'}${Math.abs(S.tilt)}` }) : t('eye.tilt.level');
  f.exaggeration = t('eye.true');
  f.viewpoint = S.name || t(S.kind === 'default' ? 'eye.vp.default' : 'eye.vp.placed');
  f.private = nearDwelling(pack, v.x, v.y);
  f.grid = gridRef(land.frame.epsg, S.E, S.N, { round: S.round }) + (S.round ? ` ${t('eye.rounded')}` : '');
  f.datum = us ? 'NAVD 88' : 'AOD';
  f.ground = `${us ? Hh(P.cam.ground) : `${P.cam.ground.toFixed(1)} m`} ${f.datum}`;
  f.groundSource = P.cam.source.startsWith('scottish-lidar') ? t('eye.src.lidar', { r: land.lidar.res_m }) : P.cam.source.startsWith('copernicus') ? t('eye.src.context') : us ? t('eye.src.3dep', { r: land.lidar.res_m }) : P.cam.source;
  f.lens = `${us ? Hh(S.h) : `${+S.h.toFixed(2)} m`}${S.reason ? ` (${S.reason})` : ''}`;
  f.direction = t('eye.dir.cap', { d: `${Math.round(S.dir) % 360}°`, c: compass(S.dir) });
  f.toRed = P.toRed ? (P.toRed.inside ? t('eye.inside') : L(P.toRed.distance)) : null;
  f.toBuilding = P.toBuilding && !placed ? L(P.toBuilding.distance) : null;
  const sunUp = v.sun && v.sun.altitude > 0;
  f.time = `${day(S.t, us)}, ${S.t.slice(11)} ${t('eye.local')}`;
  f.sun = sunUp ? t('eye.sun', { a: `${Math.round(v.sun.azimuth)}°`, e: `${Math.round(v.sun.altitude)}°` }) : t('eye.sun.down');
  let from = 0; f.bands = land.bands(v.x, v.y, S.surf, v).filter(b => b.to > from + 1).map(b => { const s = `${from < 5 ? '0' : us ? L(from) : km(from)}–${us ? L(b.to) : km(b.to)} ${b.what}`; from = b.to; return s; });
  f.beyond = t('eye.beyond', { x: us ? L(from) : km(from) });
  const lost = P.ridges?.some(r => { const o = Math.abs(((r.az - v.dir + 540) % 360) - 180); return r.edge && o <= v.hfov / 2; });
  f.edgeSeen = !!lost;
  // what could screen the view
  const D = land.D, near = L(land.inModel(v.x, v.y) ? land.bands(v.x, v.y, S.surf, v)[0].to : 0), year = D?.survey_years?.replace('-', '–') || '';
  if (S.surf === 'dtm') f.screening = t('eye.bare.all');
  else if (D) f.screening = `${t('eye.dsm.cap', { y: year })} ${t('eye.bare.beyond', { x: near })}`;
  else { const n = pack.buildings.length, a = pack.buildings.filter(b => b.a).length; f.screening = `${t('eye.osm.cap', { n, a })} ${t('eye.bare.beyond', { x: near })}`; }
  if (S.surf === 'dsm' && D) f.screening += ` ${t('eye.near')}`;
  f.trees = S.surf === 'dsm' && land.surveyDrawn && S.veg !== 'surface' ? `${t('eye.trees.points', { y: year })} ${t('eye.trees.sight')}` : S.surf === 'dsm' && land.trees && S.veg !== 'surface' ? `${t('eye.trees.cap', { y: year })} ${t(S.leaf === 'bare' ? 'eye.trees.bare' : 'eye.trees.in')} ${t('eye.trees.sight')}` : null;
  // the proposal
  f.proposal = !items.length ? t(pack.zones?.length ? 'eye.zones.only' : 'eye.none') : !S.dc ? t('eye.off') : (dcCaptionLine(pack.massing, { items, zones: pack.zones || [], outside: 0 }, { region: R }) || '');
  const basis = S.surf === 'dtm' ? t('eye.basis.dtm') : D ? t('eye.basis.dsm', { y: year }) : t('eye.basis.osm');
  f.noSight = drawn && placed ? t('eye.vis.placed') : null;
  if (drawn && P.sight && !placed) {
    const p = pct(P.sight.fraction), n = P.sight.visible;
    f.visibility = n === 0 ? t('eye.vis.none', { b: basis }) : p === 100 ? t('eye.vis.all', { b: basis }) : t('eye.vis', { p, b: basis });
    if (n && P.sight.highest) f.highest = t('eye.vis.high', { n: P.sight.highest.name, h: Hh(P.sight.highest.above) });
  } else f.visibility = null;
  f.key = t('eye.key');
  f.curvature = t('eye.curve', { r: (CURVATURE.R / 1000).toLocaleString('en-GB'), k: CURVATURE.k });
  f.enlargement = scale ? `${Math.round(scale * 100)}%` : null;
  f.credits = [...new Set([pack.credits?.elevation, D && S.surf === 'dsm' ? D.attribution : null, land.C || land.Hz ? (land.Hz || land.C).attribution : null, pack.credits?.osm].filter(Boolean))].join('; ');
  f.licence = t('eye.licence');
  return f;
}
// Every item TGN 06/19 Appendix 10 asks for, then ours: [label, value].
export function metadataRows(f, t) {
  return [['eye.m.type', f.type], ['eye.m.avr', f.avr], ['eye.m.proj', f.projection], ['eye.m.enl', f.enlargement], ['eye.m.time', `${f.time}. ${f.sun}`], ['eye.m.hfov', f.hfov],
    ['eye.m.dir', `${f.direction}; ${f.tilt}`], ['eye.m.grid', f.grid], ['eye.m.ground', `${f.ground}, ${f.groundSource}`], ['eye.m.dist', f.toRed ?? t('eye.nored')], ['eye.m.bldg', f.toBuilding], ['eye.m.lens', f.lens],
    ['eye.m.scale', f.exaggeration], ['eye.m.terrain', `${f.bands.join('; ')}. ${f.beyond}`], ['eye.m.screen', f.screening], ['eye.m.trees', f.trees], ['eye.m.vis', [f.noSight, f.visibility, f.highest].filter(Boolean).join(' ') || null], ['eye.m.prop', f.proposal], ['eye.m.key', f.key],
    ['eye.m.credit', `${f.credits}. ${f.licence}`]].filter(([, v]) => v).map(([k, v]) => [t(k), v]);
}
// The caption, in the shape scene/caption.js draws.
export function eyeCaption(f, { site, t, small = false, footer = '' }) {
  return { title: `${site}: ${f.viewpoint}`, disclosure: f.exaggeration,
    top: `${f.type} ${f.avr}`,
    legend: [`${f.type} ${f.avr}`, small ? t('eye.small') : null, `${f.projection}, ${t('eye.hfov.cap', { d: f.hfov })}, ${f.tilt}.`,
      t('eye.vp.cap', { n: f.viewpoint, g: f.grid, z: f.ground, h: f.lens, d: f.direction }) + (f.toRed ? ` ${t('eye.red.cap', { d: f.toRed })}` : ''),
      `${f.time}: ${f.sun}`, `${t('eye.terrain.cap')} ${f.bands.join('; ')}. ${f.beyond}`, f.screening, f.trees, f.proposal, f.noSight, f.visibility, f.highest, f.key].filter(Boolean).join(' '),
    sources: `${f.credits}. ${f.licence}`, footer: [footer, t('eye.method.see')].filter(Boolean).join(' · ') };
}

const nf = v => Number(v).toLocaleString('en-GB');
const treeNumbers = T => ({ n: nf(T.count), r: T.crown_radius.median_m, c: nf(T.crown_radius.clamped), m: nf(T.crown_base.measured), a: nf(T.crown_base.assumed), k: nf(T.crown_base.held_to_cap), o: T.raised_not_drawn_ha, x: T.excluded_at_clip });
// The method note (Markdown), one per view.
export function methodNote(S, land, P, t, { version = '', link = '', date = new Date() } = {}) {
  const f = eyeFacts(S, land, P, t), pack = land.pack, D = land.D, m = pack.massing, F = pack.doc?.frame;
  const src = [...new Set((pack.items || []).flatMap(i => [i.source, i.basis]).filter(Boolean))], fit = [...new Set((m?.buildings || []).map(b => b.georeference).filter(Boolean))].join('; ');
  const lines = [`# Method note: ${pack.name}, ${f.viewpoint}`, '', `Made ${date.toISOString().slice(0, 10)} with Hyperscale Landscapes${version ? ` (${version})` : ''}.${link ? ` View: <${link}>` : ''}`, '',
    '## Purpose', '', t('eye.n.purpose'), '', '## The picture', '', ...metadataRows(f, t).map(([k, v]) => `- **${k}:** ${v}`), '',
    '## Terrain and surface', '', ...f.bands.map(b => `- ${b}`), D ? `- ${t('eye.n.dsm', { p: D.programmes.join(', '), y: D.survey_years || t('eye.n.unknown'), c: Math.round(D.coverage * 100), f: D.floor_m })}` : `- ${pack.doc?.elevation?.lidar_dsm_missing || t('eye.n.nodsm')}`,
    ...(f.trees && !land.surveyDrawn ? [`- ${t('eye.n.trees', treeNumbers(pack.doc.trees))}`] : []),
    `- ${t('eye.n.offset', { o: land.C?.offset_m ?? 0 })}`, `- ${f.curvature}`, '',
    '## How the camera was placed', '', t('eye.n.camera', { e: F?.epsg, r: F?.residual_m }), '',
    '## How the proposal was placed', '', f.proposal, ...(src.length ? ['', ...src.map(s => `- ${s}`)] : []), '', fit ? t('eye.n.fit', { f: fit }) : t('eye.n.nofit'), '', t('eye.n.platform'), '',
    '## Line of sight', '', f.visibility ? `${f.visibility}${f.highest ? ` ${f.highest}` : ''} ${t('eye.n.sight', { n: P.sight.total })}` : f.noSight || t('eye.n.nosight'), '',
    '## Limits', '', ...t('eye.n.limits').split('|').map(s => `- ${s}`), '', '## Sources and licence', '', `${f.credits}.`, '', f.licence, ''];
  return lines.join('\n');
}
// The same, for machines.
export function eyeManifest(S, land, P, t, { link = '', date = new Date() } = {}) {
  const f = eyeFacts(S, land, P, t), E = S.round ? Math.floor(S.E / 100) * 100 : S.E, N = S.round ? Math.floor(S.N / 100) * 100 : S.N, { data: _d, ...dsm } = land.D || {}, { data: _h, ...hor } = land.Hz || {};
  return { schema: 'hyperscale-landscapes/eyelevel-view@1', made: date.toISOString(), site: land.pack.site, name: land.pack.name, view: { ...S, E, N, coordinates_rounded_to_m: S.round ? 100 : null, epsg: land.frame.epsg }, link: S.round ? null : link,
    evidence: { terrain: 'DATA', surface_model: land.D ? 'DATA' : null, buildings: !land.D ? 'DATA (OpenStreetMap); heights ASSUMED where not stated' : land.blocks ? 'DATA (OpenStreetMap outlines; heights measured from LiDAR, ASSUMED where no roof was found)' : null, context_and_horizon: 'CONTEXT', proposal: isPlaced(land.pack) ? 'size and height from the planning record; position chosen by this tool' : 'from the planning record: documented or indicative', sun: 'ASSUMED (computed for the stated time)', ridge_lines: 'DATA (drawn from the terrain)', schematic: f.trees ? 'leaves, branches, trunks and crown outlines' : 'none drawn' },
    trees: f.trees && land.surveyDrawn ? { drawn_as: 'LiDAR survey returns', evidence: 'DATA' } : f.trees ? { season: S.leaf === 'bare' ? 'bare branches' : 'in leaf', ...(({ data, low, record, fields, unit_m, ...rest }) => rest)(land.pack.doc.trees) } : null,
    facts: f, visibility: P.sight && !f.noSight ? { points: P.sight.total, visible: P.sight.visible, fraction: P.sight.fraction } : null, curvature: CURVATURE, lidar_dsm: land.D ? dsm : null, horizon: land.Hz ? hor : null, frame_residual_m: land.pack.doc?.frame?.residual_m };
}
