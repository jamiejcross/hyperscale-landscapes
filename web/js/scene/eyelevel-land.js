// The land an eye-level view stands on (eye-level brief, stage 2), in metres
// and never exaggerated: no three.js and no DOM, so Node can test it.
//
// A "pack" (eyelevelPack) is everything an eye-level view needs for one site,
// as plain JSON, so the web app and the offline viewer use the same code:
// the bundle's terrain, the eye-level companion file (pipeline eyelevel.py),
// roads, water and buildings, the proposal as already planned for the model,
// and the curated viewpoints. Coordinates are the app's local frame.
import { groundUnder, bboxOf } from './datacentre-math.js';
import { distanceToPolygons, gridFrame } from './eyelevel-math.js';
import { pointInPolygon } from '../geo.js';
import { heightOf } from '../geom/building-height.js';
import { decodeBits, decodeTrees } from './eyelevel-trees.js';

export const NEAR_CLEAR_M = 4;      // surface-model cells this close to the lens are drawn as bare ground
const DWELLING_NO = /^(industrial|commercial|retail|warehouse|office|school|kindergarten|college|university|hospital|clinic|church|chapel|mosque|temple|cathedral|civic|public|government|train_station|transportation|barn|farm_auxiliary|garage|garages|shed|greenhouse|service|substation|transformer_tower|hangar|stadium|sports_hall|sports_centre|storage_tank|silo|digester|ruins|roof|carport|supermarket|kiosk|hotel|community_centre|fire_station|data_center|power|manufacture|static_caravan_site|bunker|bridge|water_tower)$/;

const r1 = v => Math.round(v * 10) / 10;

// Decode an int16-dm-rowdelta grid to metres.
export function decodeGrid(G) {
  const bin = Uint8Array.from(atob(G.data), c => c.charCodeAt(0)), d = new Int16Array(bin.buffer, 0, G.w * G.h), z = new Float32Array(G.w * G.h);
  for (let r = 0, i = 0; r < G.h; r++) { let acc = 0; for (let c = 0; c < G.w; c++, i++) { acc += d[i]; z[i] = acc / 10; } }
  return z;
}
// Bilinear sampling at fractional (column, row), clamped to the grid.
const bilinear = (z, w, h) => (fx, fy) => {
  const c = Math.min(w - 1, Math.max(0, Math.floor(fx))), r = Math.min(h - 1, Math.max(0, Math.floor(fy)));
  const c1 = Math.min(w - 1, c + 1), r1_ = Math.min(h - 1, r + 1), tx = Math.min(1, Math.max(0, fx - c)), ty = Math.min(1, Math.max(0, fy - r));
  return (1 - ty) * ((1 - tx) * z[r * w + c] + tx * z[r * w + c1]) + ty * ((1 - tx) * z[r1_ * w + c] + tx * z[r1_ * w + c1]);
};
// A cell-registered grid spanning the model (row 0 north) -> (x, y) => metres.
const cellSampler = (z, G, W, H) => { const s = bilinear(z, G.w, G.h); return (x, y) => s(x / W * G.w - 0.5, (H - y) / H * G.h - 0.5); };
// A vertex-registered grid with its own origin.
const vertexSampler = (z, G) => { const s = bilinear(z, G.w, G.h); return (x, y) => s((x - G.x0_m) / G.dx_m, (G.y_top_m - y) / G.dy_m); };
const extentOf = G => ({ x0: G.x0_m, x1: G.x0_m + (G.w - 1) * G.dx_m, y1: G.y_top_m, y0: G.y_top_m - (G.h - 1) * G.dy_m });

export function createLand(pack) {
  const { W, H, lidar, context, doc } = pack, us = pack.region === 'US-NY';
  const zL = decodeGrid(lidar), dtm = cellSampler(zL, lidar, W, H);
  const C = context?.elevation || null, zC = C && decodeGrid(C), ctx = C && vertexSampler(zC, C), ce = C && extentOf(C);
  const Hz = doc?.context?.horizon || null, zH = Hz && decodeGrid(Hz), hor = Hz && vertexSampler(zH, Hz), he = Hz && extentOf(Hz);
  const inBox = (x, y, e) => x >= e.x0 && x <= e.x1 && y >= e.y0 && y <= e.y1;
  const inModel = (x, y) => x >= 0 && y >= 0 && x <= W && y <= H;
  const outer = he || ce || { x0: 0, y0: 0, x1: W, y1: H };

  // ---- what stands on the ground: height above it, on a 2 m grid ----
  // Scotland: the LiDAR surface model. New York: OSM buildings at their heights.
  // kind: 0 ground, 1 trees and hedges, 2 building.
  const D = doc?.elevation?.lidar_dsm || null;
  const A = D ? { w: D.w, h: D.h } : { w: Math.round(W / 2), h: Math.round(H / 2) };
  const above = D ? decodeGrid(D) : new Float32Array(A.w * A.h), kind = new Uint8Array(A.w * A.h), masked = new Uint8Array(A.w * A.h);
  const cells = (rings, fn, pad = 0) => {          // every cell whose centre is in the polygon
    const [x0, y0, x1, y1] = bboxOf([rings]), dx = W / A.w, dy = H / A.h;
    for (let r = Math.max(0, Math.floor((H - y1 - pad) / dy)); r <= Math.min(A.h - 1, Math.ceil((H - y0 + pad) / dy)); r++)
      for (let c = Math.max(0, Math.floor((x0 - pad) / dx)); c <= Math.min(A.w - 1, Math.ceil((x1 + pad) / dx)); c++) {
        const x = (c + 0.5) * dx, y = H - (r + 0.5) * dy;
        if (pointInPolygon(x, y, rings)) fn(r * A.w + c, x, y);
      }
  };
  // Every building is drawn as the model's block: its roof at the same height above
  // the highest ground under it. In Scotland sight lines still meet the LiDAR surface,
  // and until a site's heights have been measured its buildings are drawn from that surface too.
  const blocks = !D || !!pack.measured;
  for (const b of pack.buildings || []) {
    let hi = -Infinity; for (const [x, y] of b.rings[0]) hi = Math.max(hi, dtm(Math.min(W, Math.max(0, x)), Math.min(H, Math.max(0, y))));
    b.top = hi + b.h;
    if (D) cells(b.rings, i => { kind[i] = 2; });
    else {
      cells(b.rings, (i, x, y) => { above[i] = Math.max(above[i], b.top - dtm(x, y)); kind[i] = 2; });
    }
  }
  if (D) for (let i = 0; i < above.length; i++) if (above[i] > 0 && !kind[i]) kind[i] = 1;
  // A cell touching a building's footprint is its wall, not a hedge (footprints and the survey differ by a metre or two).
  if (D) { const was = kind.slice(); for (let r = 1; r < A.h - 1; r++) for (let c = 1; c < A.w - 1; c++) { const i = r * A.w + c; if (was[i] === 1 && (was[i - 1] === 2 || was[i + 1] === 2 || was[i - A.w] === 2 || was[i + A.w] === 2)) kind[i] = 2; } }
  // Inside a proposed footprint, what stands there today is left out while the proposal is shown.
  for (const it of pack.items || []) for (const rings of it.polys) cells(rings, i => { masked[i] = 1; });
  // ...and a building whose middle is inside one is not drawn with it.
  for (const b of pack.buildings || []) { const r = b.rings[0], c = r.reduce((a, p) => [a[0] + p[0] / r.length, a[1] + p[1] / r.length], [0, 0]); b.under = (pack.items || []).some(it => it.polys.some(p => pointInPolygon(c[0], c[1], p))); }
  // What the land's own surface is raised by when drawn: trees and hedges; the buildings are solids.
  const drawn = above.map((v, i) => (blocks && kind[i] === 2 ? 0 : v));
  const shown = new Float32Array(above); for (let i = 0; i < shown.length; i++) if (masked[i]) shown[i] = 0;
  const aboveAll = cellSampler(above, A, W, H), aboveShown = cellSampler(shown, A, W, H);

  const bare = (x, y) => (inModel(x, y) ? dtm(x, y) : ce && inBox(x, y, ce) ? ctx(x, y) : he && inBox(x, y, he) ? hor(x, y) : null);
  // The surface a sight line meets. surf: 'dtm' bare ground, 'dsm' with trees and
  // buildings; proposal: leave out what stands inside the proposed footprints.
  function surface(surf, { proposal = true, eye = null } = {}) {
    if (surf !== 'dsm') return bare;
    const up = proposal ? aboveShown : aboveAll;
    return (x, y) => {
      if (!inModel(x, y)) return bare(x, y);
      const g = dtm(x, y);
      return eye && Math.hypot(x - eye[0], y - eye[1]) < NEAR_CLEAR_M ? g : g + up(x, y);
    };
  }
  // Whether a point is on or beside a building drawn as a solid (its own edges show its top, so no ridge line does).
  const onBlock = (x, y) => {
    if (!blocks || !inModel(x, y)) return false;
    const c = Math.floor(x / W * A.w), r = Math.floor((H - y) / H * A.h);
    for (let j = -1; j <= 1; j++) for (let i = -1; i <= 1; i++) if (kind[(r + j) * A.w + c + i] === 2 && c + i >= 0 && c + i < A.w) return true;
    return false;
  };
  // The trees to draw one by one, where the companion file has them (drawing only: sight lines keep to the surface above).
  const trees = D && doc.trees?.low?.w === A.w ? decodeTrees(doc.trees) : null, low = trees && decodeBits(doc.trees.low);
  // Whether a point is on or beside a tree or hedge of the survey surface.
  const onGrowth = (x, y) => {
    if (!inModel(x, y)) return false;
    const c = Math.floor(x / W * A.w), r = Math.floor((H - y) / H * A.h);
    for (let j = -1; j <= 1; j++) for (let i = -1; i <= 1; i++) { const q = (r + j) * A.w + c + i; if (c + i >= 0 && c + i < A.w && kind[q] === 1 && above[q] > 0.6) return true; }
    return false;
  };
  // Can someone here see out along a bearing: nothing within 60 m stands more than about 4 degrees above eye level.
  function open(x, y, dir, h = 1.6) {
    const s = surface('dsm', { eye: [x, y] }), z = dtm(x, y) + h;
    for (const o of [-12, -6, 0, 6, 12]) { const a = (dir + o) * Math.PI / 180; for (let d = 4; d <= 60; d += 2) { const q = s(x + Math.sin(a) * d, y + Math.cos(a) * d); if (q != null && (q - z) / d > 0.07) return false; } }
    return true;
  }
  // The best terrain at a point, and which it is.
  function ground(x, y) {
    if (inModel(x, y)) return { z: dtm(x, y), source: lidar.source, band: 'model', res: lidar.res_m };
    if (ce && inBox(x, y, ce)) return { z: ctx(x, y), source: C.source, band: 'context', res: C.source_res_m || C.res_m };
    return null;                                    // too coarse to stand on beyond the context
  }
  // Distance from a point to the edge of the last terrain, along a bearing.
  const maxAt = eye => (s, c) => Math.min(s > 1e-9 ? (outer.x1 - eye[0]) / s : s < -1e-9 ? (outer.x0 - eye[0]) / s : Infinity,
    c > 1e-9 ? (outer.y1 - eye[1]) / c : c < -1e-9 ? (outer.y0 - eye[1]) / c : Infinity) - 1;
  // Nearest distance to the edge of a box from inside it.
  const inset = (x, y, e) => Math.min(x - e.x0, e.x1 - x, y - e.y0, e.y1 - y);

  // Terrain sources by distance band from a viewpoint: each band ends at the
  // nearest edge of that terrain within the picture (or, with no view given,
  // in any direction), so within it the statement always holds.
  function bands(x, y, surf, view = null) {
    const reach = e => {
      if (!view) return inset(x, y, e);
      let m = Infinity; const n = Math.max(2, Math.ceil(view.hfov / 2));
      for (let i = 0; i <= n; i++) { const a = (view.dir + view.hfov * (i / n - 0.5)) * Math.PI / 180, s = Math.sin(a), c = Math.cos(a); m = Math.min(m, s > 1e-9 ? (e.x1 - x) / s : s < -1e-9 ? (e.x0 - x) / s : Infinity, c > 1e-9 ? (e.y1 - y) / c : c < -1e-9 ? (e.y0 - y) / c : Infinity); }
      return m;
    };
    const out = [], M = { x0: 0, y0: 0, x1: W, y1: H };
    const survey = us ? 'USGS 3DEP' : 'LiDAR';
    const years = D?.survey_years ? ` (${D.survey_years.replace('-', '–')})` : '';
    if (inModel(x, y)) {
      const what = surf === 'dsm' && D ? `LiDAR DSM ${D.res_m} m${years} on ${lidar.res_m} m DTM` : surf === 'dsm' ? `${survey} DTM ${lidar.res_m} m with OpenStreetMap buildings` : `${survey} DTM ${lidar.res_m} m${us ? '' : years}`;
      out.push({ to: reach(M), what });
    }
    if (ce) out.push({ to: reach(ce), what: 'Copernicus 30 m on a 20 m grid' });
    if (he) out.push({ to: reach(he), what: `Copernicus 30 m on a ${Math.round(Hz.dx_m)} m grid` });
    return out;
  }
  return { pack, W, H, us, dtm, surface, onBlock, open, ground, bare, maxAt, bands, inModel, lidar, C, Hz, D, ce, he, zC, zH, A, above, drawn, kind, masked, trees, low, onGrowth,
    extent: outer, edgeKm: (x, y) => inset(x, y, outer) / 1000, frame: doc?.frame ? gridFrame(doc.frame) : null,
    dsm: !!D, blocks, hasSurface: !!D || (pack.buildings || []).length > 0 };
}

// ---- the pack ----
// Outlines traced from a scanned drawing have a stepped edge, which would draw
// as dozens of false corners from eye level. Rings of more than 40 points are
// simplified, no point moving more than SMOOTH_M (said in the method note).
export const SMOOTH_M = 2;
export function smooth(ring, tol = SMOOTH_M) {
  if (ring.length <= 40) return ring;
  const off = (p, a, b) => { const dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy, t = l ? Math.min(1, Math.max(0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l)) : 0; return Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy); };
  const run = pts => { let m = 0, at = 0; for (let i = 1; i < pts.length - 1; i++) { const d = off(pts[i], pts[0], pts.at(-1)); if (d > m) { m = d; at = i; } } return m > tol ? [...run(pts.slice(0, at + 1)).slice(0, -1), ...run(pts.slice(at))] : [pts[0], pts.at(-1)]; };
  // start from two true corners: the point farthest from the first, and the one farthest from that
  const far = p => ring.reduce((b, q, i) => (Math.hypot(q[0] - p[0], q[1] - p[1]) > Math.hypot(ring[b][0] - p[0], ring[b][1] - p[1]) ? i : b), 0);
  const i = far(ring[0]), a = [...ring.slice(i), ...ring.slice(0, i)], j = a.reduce((b, q, n) => (Math.hypot(q[0] - a[0][0], q[1] - a[0][1]) > Math.hypot(a[b][0] - a[0][0], a[b][1] - a[0][1]) ? n : b), 0);
  const out = [...run(a.slice(0, j + 1)).slice(0, -1), ...run([...a.slice(j), a[0]]).slice(0, -1)];
  return out.length >= 3 ? out : ring;
}
const mm2m = (p, k) => p.map(v => r1(v / k));
const pairs = p => { const o = []; for (let i = 0; i < p.length; i += 2) o.push([p[i], p[i + 1]]); return o; };
const NAMES = { school: 'School', kindergarten: 'Nursery', college: 'College', university: 'University', hospital: 'Hospital', clinic: 'Clinic', doctors: 'Doctors',
  nursing_home: 'Care home', social_facility: 'Social care', community_centre: 'Community centre', place_of_worship: 'Place of worship', church: 'Church', library: 'Library', prison: 'Prison' };

// Nearest point on any of the roads (flat arrays of metres) to (x, y), within maxM.
export function nearestRoadPoint(roads, x, y, maxM = 250) {
  let best = maxM, at = null;
  for (const r of roads) for (let i = 2; i < r.p.length; i += 2) {
    const ax = r.p[i - 2], ay = r.p[i - 1], dx = r.p[i] - ax, dy = r.p[i + 1] - ay, n = dx * dx + dy * dy;
    const t = n ? Math.min(1, Math.max(0, ((x - ax) * dx + (y - ay) * dy) / n)) : 0, d = Math.hypot(ax + t * dx - x, ay + t * dy - y);
    if (d < best) { best = d; at = [r1(ax + t * dx), r1(ay + t * dy)]; }
  }
  return at && { at, distance: best };
}
// Standing at a building that could be someone's home: inside it or within 10 m.
// OSM often says only building=yes, so that counts as possibly a dwelling.
export function nearDwelling(pack, x, y, within = 10) {
  for (const b of pack.buildings || []) {
    if (!b.d) continue;
    const [x0, y0, x1, y1] = bboxOf([b.rings]);
    if (x < x0 - within || x > x1 + within || y < y0 - within || y > y1 + within) continue;
    const q = distanceToPolygons(x, y, [b.rings]);
    if (q.inside || q.distance <= within) return true;
  }
  return false;
}

// model: buildModel's result; osm: parseOSM's; plan: the data-centre plan drawn on
// the model (print mm); ctxVectors, places: from apron-math contextFeatures in metres.
export function eyelevelPack({ model, osm, bundle, doc, plan = null, site = null, siteId = null, name = '', region, ctxVectors = null, places = [], redLabel = null, massing = null, credits = {}, texts = {} }) {
  const grid = model.grid, k = grid.mmPerM, V = model.vectors || {}, W = grid.proj.widthM, H = grid.proj.heightM, xy = ([lon, lat]) => grid.proj.toXY(lon, lat).map(r1);
  const lines = (list, extra = f => ({ k: f.k })) => (list || []).map(f => ({ ...extra(f), p: mm2m(f.p, k) }));
  const pack = { v: 1, name, site: siteId, region, bbox: bundle.bbox, W, H,
    lidar: bundle.elevation.lidar, context: bundle.context ? { elevation: bundle.context.elevation } : null, doc,
    vectors: { roads: lines(V.roads), rail: lines(V.rail), railDisused: lines(V.railDisused), waterways: lines(V.waterways), lakes: (V.lakes || []).map(l => ({ rings: l.rings.map(r => mm2m(r, k)) })) },
    ctxVectors, places, credits, texts, redLabel };
  pack.buildings = []; pack.measured = false;
  for (const b of osm.buildings) {
    const polys = b.geometry.type === 'Polygon' ? [b.geometry.coordinates] : b.geometry.coordinates;
    const { h, source } = heightOf(b), assumed = source === 'assumed'; if (source === 'lidar') pack.measured = true;
    for (const rings of polys) {
      const R = rings.map(r => r.map(xy)); if (R[0].length < 3 || !R[0].some(([x, y]) => x > 0 && y > 0 && x < W && y < H)) continue;
      pack.buildings.push({ rings: R, h, ...(assumed ? { a: 1 } : {}), ...(!b.receptor && !DWELLING_NO.test(b.tags.building || 'yes') ? { d: 1 } : {}) });
    }
  }
  pack.red = (V.boundary || []).map(r => pairs(mm2m(r, k))).filter(r => r.length > 2);
  // the proposal: the same footprints as on the model, stood on the unexaggerated ground
  const zL = decodeGrid(bundle.elevation.lidar), dtm = cellSampler(zL, bundle.elevation.lidar, W, H);
  const metres = polys => polys.map(rings => rings.map(r => smooth(r.map(([x, y]) => [r1(x / k), r1(y / k)]))));
  pack.items = (plan?.items || []).map(it => { const polys = metres(it.polys), g = groundUnder(polys, dtm, 5);
    return { name: it.name, kind: it.kind, evidence: it.evidence, style: it.style, heightM: it.heightM, ...(it.heightFt != null ? { heightFt: it.heightFt } : {}), polys, level: r1(g.level), low: r1(g.low), high: r1(g.high), top: r1(g.level + it.heightM), source: it.source, basis: it.basis }; });
  pack.zones = (plan?.zones || []).map(z => ({ name: z.name, evidence: z.evidence, style: z.style, heightM: z.heightM, polys: metres(z.polys) }));
  pack.massing = massing;
  // receptors, moved to the nearest road
  pack.receptors = [];
  const seen = new Set();
  for (const f of osm.features) {
    if (f.layer !== 'receptors') continue;
    const g = f.geometry, pts = g.type === 'Point' ? [g.coordinates] : g.type === 'Polygon' ? g.coordinates[0] : g.type === 'MultiPolygon' ? g.coordinates[0][0] : null;
    if (!pts) continue;
    const c = pts.map(xy).reduce((a, p) => [a[0] + p[0] / pts.length, a[1] + p[1] / pts.length], [0, 0]);
    if (c[0] < 0 || c[1] < 0 || c[0] > W || c[1] > H) continue;
    const kindName = NAMES[f.kind] || f.kind.replace(/_/g, ' ').replace(/^./, s => s.toUpperCase()), label = f.tags?.name || kindName, q = nearestRoadPoint(pack.vectors.roads, ...c);
    if (!q || seen.has(label)) continue;           // no road within 250 m: no public point to stand at
    seen.add(label);
    pack.receptors.push({ name: label, kind: kindName, at: q.at, moved: Math.round(q.distance) });
  }
  pack.receptors.sort((a, b) => a.name.localeCompare(b.name));
  pack.viewpoints = site?.properties?.viewpoints || [];
  return pack;
}
// Where a view looks by default: the middle of the red line, else of the proposal, else of the model.
export function siteCentre(pack) {
  const polys = pack.red?.length ? pack.red.map(r => [r]) : pack.items?.length ? pack.items.flatMap(i => i.polys) : null;
  if (!polys) return [pack.W / 2, pack.H / 2];
  let a = 0, cx = 0, cy = 0;
  for (const [r] of polys) for (let i = 0; i < r.length; i++) {
    const [x0, y0] = r[i], [x1, y1] = r[(i + 1) % r.length], f = x0 * y1 - x1 * y0; a += f; cx += (x0 + x1) * f; cy += (y0 + y1) * f;
  }
  if (Math.abs(a) < 1e-6) { const [x0, y0, x1, y1] = bboxOf(polys); return [(x0 + x1) / 2, (y0 + y1) / 2]; }
  return [cx / (3 * a), cy / (3 * a)];
}
