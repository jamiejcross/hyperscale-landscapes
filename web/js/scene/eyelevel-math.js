// Eye-level views (eye-level brief, stage 1): the geometry, with no three.js
// and no DOM, so Node can test it. Mirrored in Python by
// pipeline/hyperscale_landscapes/eyelevel_math.py; both are tested against
// pipeline/tests/fixtures/eyelevel_cases.json.
//
// Frame: the app's local frame (geo.js makeProjection), metres east and north
// of the model bbox's south-west corner; heights in metres above the terrain
// source's datum. Nothing here is exaggerated: eye-level views are true scale.
import { pointInPolygon } from '../geo.js';

const rad = d => d * Math.PI / 180, deg = r => r * 180 / Math.PI;

// The Landscape Institute's Technical Guidance Note 06/19 (Appendix 10) and
// its reference frame: a 50 mm lens on a full-frame sensor.
export const LENS = { default: 1.6, min: 1.5, max: 1.65 };
export const PLANAR = { hfov: 39.6, aspect: 1.5 };
export const CYL = { hfov: 90, min: 40, max: 180 };
export const TILT_MAX = 10;
// The 100 % frame: 390 x 260 mm on A3, viewed at about 542 mm.
export const SHEET = { widthMm: 390, heightMm: 260, viewMm: 390 / 2 / Math.tan(rad(39.6) / 2) };
// Earth curvature and refraction: h = d^2 (1 - 2k) / 2r, from NatureScot, Visual
// Representation of Wind Farms (v2.2, 2017), Annex D. The LI's TIN 09/19 could not be obtained.
export const CURVATURE = { R: 6367000, k: 0.075, note: 'NatureScot, Visual Representation of Wind Farms (v2.2, 2017), Annex D' };

// The lens height, or an error: outside 1.5-1.65 m a reason must be stated.
export function checkLens(h = LENS.default, reason = null) {
  if (!(Number.isFinite(h) && h > 0 && h <= 200)) throw new Error('Lens height must be a number of metres above ground');
  if ((h < LENS.min || h > LENS.max) && !String(reason || '').trim()) throw new Error(`A lens height outside ${LENS.min}–${LENS.max} m needs a stated reason`);
  return h;
}
export const hfovFromLens = (focalMm, sensorWidthMm = 36) => deg(2 * Math.atan(sensorWidthMm / (2 * focalMm)));
export const vfovFromHfov = (hfov, aspect = PLANAR.aspect) => deg(2 * Math.atan(Math.tan(rad(hfov) / 2) / aspect));
export const curvatureDrop = (d, { R, k } = CURVATURE) => d * d / (2 * R) * (1 - 2 * k);

// The camera at ground + lens height. ground(x, y) -> { z, source } from the
// best terrain at that point, or null off the data.
export function placeCamera({ x, y, h = LENS.default, reason = null }, ground) {
  const lens = checkLens(h, reason), g = ground(x, y);
  if (!g) throw new Error('No terrain at this viewpoint');
  return { x, y, ground: g.z, lens, z: g.z + lens, source: g.source, reason };
}

// Distance to the nearest point of the polygons' edges, and whether the point
// stands inside one. polys: [[outer, ...holes], ...] of [x, y] points.
export function distanceToPolygons(x, y, polys) {
  let best = Infinity, at = null;
  for (const rings of polys || []) for (const r of rings) for (let i = 0; i < r.length; i++) {
    const [ax, ay] = r[i], [bx, by] = r[(i + 1) % r.length], dx = bx - ax, dy = by - ay, n = dx * dx + dy * dy;
    const t = n === 0 ? 0 : Math.min(1, Math.max(0, ((x - ax) * dx + (y - ay) * dy) / n));
    const px = ax + t * dx, py = ay + t * dy, d = Math.hypot(px - x, py - y);
    if (d < best) { best = d; at = [px, py]; }
  }
  return at && { distance: best, at, inside: polys.some(p => pointInPolygon(x, y, p)) };
}
// Compass bearing (degrees clockwise from the frame's north) from a to b.
export const bearingTo = (a, b) => (deg(Math.atan2(b[0] - a[0], b[1] - a[1])) + 360) % 360;

// ---- lines of sight ----
// The marching step at distance d: 1 m near the camera, growing to 60 m.
export const rayStep = d => Math.min(60, Math.max(1, d * 0.006));
// True when nothing in surface(x, y) (a height, or null off the data) rises
// above the straight line from eye to target, with curvature allowed for.
export function lineOfSight(eye, target, surface, { start = 2, stop = 2 } = {}) {
  const dx = target[0] - eye[0], dy = target[1] - eye[1], dist = Math.hypot(dx, dy);
  if (dist <= start + stop) return true;
  const slope = (target[2] - curvatureDrop(dist) - eye[2]) / dist;
  for (let d = start; d < dist - stop; d += rayStep(d)) {
    const s = surface(eye[0] + dx * d / dist, eye[1] + dy * d / dist);
    if (s != null && s - curvatureDrop(d) > eye[2] + slope * d) return false;
  }
  return true;
}
// The share of the points in direct line of sight, and the highest visible
// one. A check of one view, not a zone of theoretical visibility.
export function visibility(eye, points, surface) {
  const seen = points.filter(p => lineOfSight(eye, [p.x, p.y, p.z], surface));
  let highest = null;
  for (const p of seen) if (!highest || p.z > highest.z) highest = p;
  return { total: points.length, visible: seen.length, fraction: points.length ? seen.length / points.length : null, highest };
}
// Points on the proposal's outline (every `step` metres along each wall, at
// five heights from the platform to the roof) and across its top.
// items: { name, polys, level, top } in metres.
export function proposalPoints(items, step = 15) {
  const out = [];
  for (const it of items) {
    const add = (x, y, z) => out.push({ x, y, z, name: it.name, above: z - it.level });
    for (const rings of it.polys) {
      const r = rings[0];
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (let i = 0; i < r.length; i++) {
        const [ax, ay] = r[i], [bx, by] = r[(i + 1) % r.length], n = Math.max(1, Math.ceil(Math.hypot(bx - ax, by - ay) / step));
        x0 = Math.min(x0, ax); y0 = Math.min(y0, ay); x1 = Math.max(x1, ax); y1 = Math.max(y1, ay);
        for (let k = 0; k < n; k++) for (let j = 0; j <= 4; j++) add(ax + (bx - ax) * k / n, ay + (by - ay) * k / n, it.level + (it.top - it.level) * j / 4);
      }
      for (let y = y0 + step; y < y1; y += step * 2) for (let x = x0 + step; x < x1; x += step * 2) if (pointInPolygon(x, y, rings)) add(x, y, it.top);
    }
  }
  return out;
}
// Is a point hidden by the proposal's own solids? The sight line in plan is cut
// by each footprint's edges; between a pair of cuts it is inside the solid and
// hidden if it passes below the roof there.
export function hiddenByItems(eye, p, items, skip = 0.5) {
  const dx = p[0] - eye[0], dy = p[1] - eye[1], dist = Math.hypot(dx, dy);
  for (const it of items) for (const rings of it.polys) {
    const ts = [];
    for (const r of rings) for (let i = 0; i < r.length; i++) {
      const [ax, ay] = r[i], [bx, by] = r[(i + 1) % r.length], ex = bx - ax, ey = by - ay, den = dx * ey - dy * ex;
      if (Math.abs(den) < 1e-12) continue;
      const t = ((ax - eye[0]) * ey - (ay - eye[1]) * ex) / den, u = ((ax - eye[0]) * dy - (ay - eye[1]) * dx) / den;
      if (u >= 0 && u < 1 && t > 0) ts.push(t);
    }
    if (pointInPolygon(eye[0], eye[1], rings)) ts.push(0);
    ts.sort((a, b) => a - b);
    for (let i = 0; i + 1 < ts.length; i += 2) {
      const t0 = ts[i], t1 = Math.min(ts[i + 1], 1 - skip / dist);
      if (t1 - t0 < 1e-6) continue;
      const z0 = eye[2] + (p[2] - eye[2]) * t0, z1 = eye[2] + (p[2] - eye[2]) * t1;
      if (Math.min(z0, z1) < it.top - 0.05) return true;
    }
  }
  return false;
}

// Where the walls of blocks are crossed by lines of sight at evenly spaced
// azimuths: for each azimuth, [distance m, tangent of the wall's top]. A ridge
// point farther off and lower than one of these stands behind that block.
export function blockTops(eye, blocks, n) {
  const out = Array.from({ length: n }, () => []), step = 2 * Math.PI / n;
  for (const { rings, top } of blocks) for (const ring of rings) for (let i = 0; i < ring.length; i++) {
    const [x0, y0] = ring[i], [x1, y1] = ring[(i + 1) % ring.length], ax = x0 - eye[0], ay = y0 - eye[1], bx = x1 - eye[0], by = y1 - eye[1];
    let a = Math.atan2(ax, ay), turn = Math.atan2(bx, by) - a; if (turn > Math.PI) turn -= 2 * Math.PI; if (turn < -Math.PI) turn += 2 * Math.PI;
    if (turn < 0) a += turn;
    for (let k = Math.ceil(a / step); k * step <= a + Math.abs(turn); k++) {
      const sx = Math.sin(k * step), sy = Math.cos(k * step), ex = bx - ax, ey = by - ay, den = sx * ey - sy * ex; if (Math.abs(den) < 1e-9) continue;
      const d = (ax * ey - ay * ex) / den; if (d > 0.5) out[((k % n) + n) % n].push([d, (top - curvatureDrop(d) - eye[2]) / d]);
    }
  }
  return out;
}
export const behindBlock = (tops, [d, t]) => tops.some(([bd, bt]) => bd < d - 3 && t < bt);

// ---- ridge lines ----
// Every azimuth is walked outwards, keeping the highest angle so far. A ridge
// is a point the land beyond drops out of sight behind; the last one is the
// skyline. edge: the farthest terrain there is can be seen at this azimuth, so
// the view runs out of data rather than ending at a hill.
// maxAt(sinAz, cosAz) -> the distance to the edge of the data.
export function ridges(eye, surface, maxAt, { stepDeg = 0.1, from = 0, to = 360, jump = 1.06, minD = 25 } = {}) {
  const out = [];
  for (let k = 0, n = Math.round((to - from) / stepDeg); k < n; k++) {
    const az = from + k * stepDeg, s = Math.sin(rad(az)), c = Math.cos(rad(az)), R = maxAt(s, c), pts = [];
    let top = -Infinity, topD = 0, last = 0;
    for (let d = 3; d <= R; d += rayStep(d)) {
      const z = surface(eye[0] + s * d, eye[1] + c * d);
      if (z == null) continue;
      const tan = (z - curvatureDrop(d) - eye[2]) / d;
      if (tan >= top) {
        if (topD >= minD && d > topD * jump && d - topD > 8) pts.push([topD, top]);
        top = tan; topD = d;
      }
      last = d;
    }
    out.push({ az, pts, sky: [topD, top], edge: topD >= last - rayStep(last) * 1.5 && last > 0 });
  }
  return out;
}

// ---- projection to the picture ----
// view: { x, y, z (eye), dir, tilt, proj 'planar'|'cyl', hfov }, picture W x H px.
// Planar: a true perspective, tilt turning the lens. Cylindrical: the picture
// is a cylinder round the vertical through the eye (TGN panoramas), so tilt
// shifts it up or down and verticals stay vertical.
export function projector(view, W, H) {
  const D = rad(view.dir), T = rad(view.tilt || 0), sD = Math.sin(D), cD = Math.cos(D), sT = Math.sin(T), cT = Math.cos(T);
  const cyl = view.proj === 'cyl', half = rad(view.hfov) / 2, f = cyl ? W / (2 * half) : W / 2 / Math.tan(half);
  return (x, y, z) => {
    const dx = x - view.x, dy = y - view.y, d = Math.hypot(dx, dy), dz = z - curvatureDrop(d) - view.z;
    if (cyl) {
      let a = Math.atan2(dx, dy) - D;
      a -= 2 * Math.PI * Math.round(a / (2 * Math.PI));
      return { x: W / 2 + a * f, y: H / 2 - (dz / Math.max(d, 1e-6) - Math.tan(T)) * f, depth: d, ok: Math.abs(a) <= half + 0.05 };
    }
    const fwd = dx * sD + dy * cD, right = dx * cD - dy * sD, depth = fwd * cT + dz * sT, up = dz * cT - fwd * sT;
    return { x: W / 2 + right / depth * f, y: H / 2 - up / depth * f, depth, ok: depth > 0.1 };
  };
}
// Picture height over width: the TGN frame for a single frame; a panorama
// keeps the same vertical field, so it is the same height on paper.
export function pictureAspect({ proj, hfov }) {
  return proj === 'cyl' ? 2 * Math.tan(rad(vfovFromHfov(PLANAR.hfov)) / 2) / rad(hfov) : 1 / PLANAR.aspect;
}
// The width in mm of the picture at 100 % (the TGN frame's viewing distance).
export const widthAt100 = ({ proj, hfov }) => (proj === 'cyl' ? SHEET.viewMm * rad(hfov) : 2 * SHEET.viewMm * Math.tan(rad(hfov) / 2));

// ---- grids ----
// frame (baked, eyelevel.py): { epsg, x0, y0, s, to_grid: [E coeffs, N coeffs], to_app: [...] },
// each a quadratic in u = (x - x0) / s, v = (y - y0) / s: [1, u, v, u2, uv, v2].
const quad = (c, u, v) => c[0] + c[1] * u + c[2] * v + c[3] * u * u + c[4] * u * v + c[5] * v * v;
export function gridFrame(F) {
  const toGrid = (x, y) => { const u = (x - F.app.x0) / F.app.s, v = (y - F.app.y0) / F.app.s; return [quad(F.to_grid[0], u, v), quad(F.to_grid[1], u, v)]; };
  const toApp = (E, N) => { const u = (E - F.grid.x0) / F.grid.s, v = (N - F.grid.y0) / F.grid.s; return [quad(F.to_app[0], u, v), quad(F.to_app[1], u, v)]; };
  // grid bearing <-> the frame's bearing at a point (the two norths differ by the convergence)
  const conv = (x, y) => { const a = toGrid(x, y), b = toGrid(x, y + 100); return deg(Math.atan2(b[0] - a[0], b[1] - a[1])); };
  return { epsg: F.epsg, toGrid, toApp, convergence: conv,
    toGridBearing: (x, y, b) => ((b + conv(x, y)) % 360 + 360) % 360, toAppBearing: (x, y, b) => ((b - conv(x, y)) % 360 + 360) % 360 };
}
// "NT 21400 92100" (1 m), or to 100 m "NT 214 921"; US: "UTM zone 18N, 370123 E 4718456 N".
export function gridRef(epsg, E, N, { round = false } = {}) {
  if (epsg === 27700) {
    const L = 'ABCDEFGHJKLMNOPQRSTUVWXYZ', a = Math.floor(E / 100000), b = Math.floor(N / 100000);
    const i1 = (19 - b) - (19 - b) % 5 + Math.floor((a + 10) / 5), i2 = (19 - b) * 5 % 25 + a % 5;
    const p = v => String(round ? Math.floor(v % 100000 / 100) : Math.min(99999, Math.round(v % 100000))).padStart(round ? 3 : 5, '0');
    return `${L[i1]}${L[i2]} ${p(E)} ${p(N)}`;
  }
  const r = v => (round ? Math.round(v / 100) * 100 : Math.round(v));
  return `UTM zone ${epsg > 6300 && epsg < 6400 ? epsg - 6329 : epsg % 100}N, ${r(E)} E ${r(N)} N`;
}
// Read "NT 2140 9210", "321400, 692100" or "370123 E 4718456 N". null if unreadable.
export function parseGridRef(text, epsg) {
  const s = String(text || '').trim().toUpperCase();
  const os = /^([A-HJ-Z])([A-HJ-Z])\s*([\d\s]+)$/.exec(s);
  if (os && epsg === 27700) {
    const d = os[3].replace(/\s/g, ''); if (!d || d.length % 2 || d.length > 10) return null;
    const L = 'ABCDEFGHJKLMNOPQRSTUVWXYZ', a = L.indexOf(os[1]), b = L.indexOf(os[2]), n = d.length / 2, k = 10 ** (5 - n);
    return [((a - 2) % 5 * 5 + b % 5) * 1e5 + +d.slice(0, n) * k, (19 - Math.floor(a / 5) * 5 - Math.floor(b / 5)) * 1e5 + +d.slice(n) * k];
  }
  const m = /(-?\d+(?:\.\d+)?)\s*E?\s*[,\s]\s*(-?\d+(?:\.\d+)?)\s*N?\s*$/.exec(s.replace(/^UTM.*?,\s*/, ''));
  return m ? [+m[1], +m[2]] : null;
}

// ---- the sun ----
// Azimuth (degrees from true north) and altitude, NOAA low-precision formulae
// (about 0.1 degree here), for a time of day in UTC (decimal hours).
export function sunPosition(year, month, day, utcHours, lat, lon) {
  const a = Math.floor((14 - month) / 12), y = year + 4800 - a, m = month + 12 * a - 3, fl = Math.floor;
  const jdn = day + fl((153 * m + 2) / 5) + 365 * y + fl(y / 4) - fl(y / 100) + fl(y / 400) - 32045;
  const t = (jdn - 0.5 + utcHours / 24 - 2451545) / 36525;
  const L0 = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360, M = 357.52911 + t * (35999.05029 - 0.0001537 * t);
  const e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t);
  const C = Math.sin(rad(M)) * (1.914602 - t * (0.004817 + 0.000014 * t)) + Math.sin(rad(2 * M)) * (0.019993 - 0.000101 * t) + Math.sin(rad(3 * M)) * 0.000289;
  const om = 125.04 - 1934.136 * t, lam = L0 + C - 0.00569 - 0.00478 * Math.sin(rad(om));
  const eps = 23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60) / 60 + 0.00256 * Math.cos(rad(om));
  const dec = Math.asin(Math.sin(rad(eps)) * Math.sin(rad(lam))), v = Math.tan(rad(eps / 2)) ** 2;
  const eot = 4 * deg(v * Math.sin(2 * rad(L0)) - 2 * e * Math.sin(rad(M)) + 4 * e * v * Math.sin(rad(M)) * Math.cos(2 * rad(L0))
    - 0.5 * v * v * Math.sin(4 * rad(L0)) - 1.25 * e * e * Math.sin(2 * rad(M)));
  const ha = rad((utcHours * 60 + eot + 4 * lon) / 4 - 180), p = rad(lat);
  const alt = Math.asin(Math.sin(p) * Math.sin(dec) + Math.cos(p) * Math.cos(dec) * Math.cos(ha));
  const az = Math.atan2(Math.sin(ha), Math.cos(ha) * Math.sin(p) - Math.tan(dec) * Math.cos(p));
  return { azimuth: (deg(az) + 180) % 360, altitude: deg(alt) };
}
// 'YYYY-MM-DDTHH:MM' as local clock time at the site -> UTC parts (summer time from the browser's tables).
export const TZ = { 'US-NY': 'America/New_York' };
export function localToUTC(text, region) {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(text || ''); if (!m) return null;
  const [Y, Mo, D, h, mi] = m.slice(1).map(Number), wall = Date.UTC(Y, Mo - 1, D, h, mi);
  if (new Date(wall).toISOString().slice(0, 16) !== text) return null;
  const fmt = new Intl.DateTimeFormat('en-GB', { timeZone: TZ[region] || 'Europe/London', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  const shown = ms => { const p = Object.fromEntries(fmt.formatToParts(new Date(ms)).map(q => [q.type, +q.value])); return Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute); };
  let utc = wall; for (let i = 0; i < 2; i++) utc = wall - (shown(utc) - utc);
  const u = new Date(utc);
  return { year: u.getUTCFullYear(), month: u.getUTCMonth() + 1, day: u.getUTCDate(), hours: u.getUTCHours() + u.getUTCMinutes() / 60 };
}

// Where dots fall on a stretch of line d long, when `since` has been drawn
// since the last dot. A stretch thousands of pixels long runs past the lens:
// it gets no dots, and the spacing starts again after it.
export function dotsAlong(d, since, gap) {
  if (!(d < 4000)) return { dots: [], since: 0 };
  const dots = []; let s = Math.max(0, gap - since);
  for (; s <= d; s += gap) dots.push(s);
  return { dots, since: d - (s - gap) };
}
