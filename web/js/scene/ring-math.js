// The detail ring (screen only; docs/claude-code-prompt-detail-ring-wide.md,
// stage 2): pure functions, no Three.js and no DOM, so Node tests can run them.
//
// The ring is CONTEXT: the model's own kind of data (survey LiDAR, the full
// map query) round the model, never printed. Frames: app metres (x east, y
// north of the bbox's SW corner) and model mm.
import { polygonsOf } from '../geo.js';
import { decodeContextGrid, smoothstep } from './apron-math.js';
import { POWER_AREAS, ROAD_PROFILES, powerGroup } from '../geom/model.js';

// ---- the bundle's coded features, Overpass-shaped again (detail.py decode_elements) ----
export function decodeElements(coded) {
  const pts = g => {
    const out = []; let a = 0, b = 0;
    for (let i = 0; i < g.length;) {
      if (g[i] === null) { out.push(null); i++; continue; }
      a += g[i]; b += g[i + 1]; i += 2; out.push({ lat: a / 1e6, lon: b / 1e6 });
    }
    return out;
  };
  return coded.map(e => e.t === 'n' ? { type: 'node', id: e.id, tags: e.tags, ...pts(e.g)[0] }
    : e.t === 'w' ? { type: 'way', id: e.id, tags: e.tags, geometry: pts(e.g) }
      : { type: 'relation', id: e.id, tags: e.tags, members: e.m.map(([role, g]) => ({ type: 'way', role, geometry: pts(g) })) });
}

// ---- heights ----
// detail: the bundle section; modelM(x, y): the model's own height in metres,
// for the cells the ring leaves to the model. Returns sample(xM, yM) in metres:
// bilinear between cell centres, the 4 m grid where it reaches, else the 8 m one.
export function ringSampler(detail, modelM) {
  const grid = (E, inside) => {
    const z = decodeContextGrid(E), { w, h, dx_m: dx, dy_m: dy, x0_m: x0, y_top_m: y1, hole: H } = E;
    for (let r = H.row0; r < H.row1; r++) for (let c = H.col0; c < H.col1; c++) {
      // only the cells next to the hole's edge are ever read
      if (r > H.row0 + 1 && r < H.row1 - 2 && c > H.col0 + 1 && c < H.col1 - 2) continue;
      z[r * w + c] = inside(x0 + (c + 0.5) * dx, y1 - (r + 0.5) * dy);
    }
    const box = [x0 + dx / 2, y1 - (h - 0.5) * dy, x0 + (w - 0.5) * dx, y1 - dy / 2];
    return { box, at: (x, y) => {
      const fc = Math.min(w - 1.0001, Math.max(0, (x - x0) / dx - 0.5)), fr = Math.min(h - 1.0001, Math.max(0, (y1 - y) / dy - 0.5));
      const c = fc | 0, r = fr | 0, a = fc - c, b = fr - r, q = r * w + c;
      return (1 - b) * ((1 - a) * z[q] + a * z[q + 1]) + b * ((1 - a) * z[q + w] + a * z[q + w + 1]);
    } };
  };
  const near = grid(detail.elevation, modelM), far = detail.elevation_far && grid(detail.elevation_far, near.at), [x0, y0, x1, y1] = near.box;
  return far ? (x, y) => (x >= x0 && x <= x1 && y >= y0 && y <= y1 ? near.at(x, y) : far.at(x, y)) : near.at;
}

// The ring's outer edge in app metres.
export function ringRect(detail) {
  const E = detail.elevation_far || detail.elevation;
  return { x0: E.x0_m, y0: E.y_top_m - E.h * E.dy_m, x1: E.x0_m + E.w * E.dx_m, y1: E.y_top_m };
}
export const grow = (r, m) => ({ x0: r.x0 - m, y0: r.y0 - m, x1: r.x1 + m, y1: r.y1 + m });
export const within = (a, b) => ({ x0: Math.max(a.x0, b.x0), y0: Math.max(a.y0, b.y0), x1: Math.min(a.x1, b.x1), y1: Math.min(a.y1, b.y1) });
export const scaleRect = (r, k) => ({ x0: r.x0 * k, y0: r.y0 * k, x1: r.x1 * k, y1: r.y1 * k });

// ---- the mesh ----
// Grid lines from o0 to o1 about `step` apart, with lines at the hole's edges i0 and i1.
function lines(o0, o1, i0, i1, step) {
  const cut = (a, b, least) => { const n = Math.max(least, Math.round((b - a) / step)); return Array.from({ length: n }, (_, k) => a + (b - a) * k / n); };
  const left = cut(o0, i0, 2), mid = cut(i0, i1, 1), right = cut(i1, o1, 2);
  return { v: [...left, ...mid, ...right, o1], a: left.length, b: left.length + mid.length };
}

// A band of terrain between two rectangles. inner: { xs, ys, z(x, y) }, the
// vertices of whatever it joins (the model's edge, or the last band's), used
// as they are, so the two share every edge vertex: no step, crack or
// T-junction. z(x, y): height; step: the grid spacing. All in model mm.
// Returns { positions, normals, indices, edge } with edge as the next band's inner.
export function bandMesh({ outer, inner, z, step }) {
  const X = lines(outer.x0, outer.x1, inner.xs[0], inner.xs[inner.xs.length - 1], step), Y = lines(outer.y0, outer.y1, inner.ys[0], inner.ys[inner.ys.length - 1], step);
  const nx = X.v.length, ny = Y.v.length, pos = [], idx = [], gv = new Int32Array(nx * ny).fill(-1);
  const push = (x, y, h) => { pos.push(x, y, h); return pos.length / 3 - 1; };
  const g = (i, j) => { const q = j * nx + i; if (gv[q] < 0) gv[q] = push(X.v[i], Y.v[j], z(X.v[i], Y.v[j])); return gv[q]; };
  const tri = (a, b, c) => {
    const cr = (pos[3 * b] - pos[3 * a]) * (pos[3 * c + 1] - pos[3 * a + 1]) - (pos[3 * b + 1] - pos[3 * a + 1]) * (pos[3 * c] - pos[3 * a]);
    if (cr >= 0) idx.push(a, b, c); else idx.push(a, c, b);
  };
  const c0 = X.a - 1, c1 = X.b + 1, r0 = Y.a - 1, r1 = Y.b + 1;
  for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
    if (i >= c0 && i < c1 && j >= r0 && j < r1) continue;
    const a = g(i, j), b = g(i + 1, j), c = g(i + 1, j + 1), d = g(i, j + 1);
    idx.push(a, b, c, a, c, d);
  }
  // the strip from the grid to the inner edge, side by side
  const iv = new Map(), innerIds = [];
  const ivert = (x, y) => { const k = `${x.toFixed(4)},${y.toFixed(4)}`; if (!iv.has(k)) { const i = push(x, y, inner.z(x, y)); iv.set(k, i); innerIds.push(i); } return iv.get(k); };
  const along = L => { const d = [0]; for (let i = 1; i < L.length; i++) d.push(d[i - 1] + Math.hypot(pos[3 * L[i]] - pos[3 * L[i - 1]], pos[3 * L[i] + 1] - pos[3 * L[i - 1] + 1])); return d.map(v => v / d[d.length - 1]); };
  const side = (P, Q) => {
    const tp = along(P), tq = along(Q); let i = 0, j = 0;
    while (i < P.length - 1 || j < Q.length - 1) {
      if (j === Q.length - 1 || (i < P.length - 1 && tp[i + 1] <= tq[j + 1])) { tri(P[i], P[i + 1], Q[j]); i++; } else { tri(P[i], Q[j + 1], Q[j]); j++; }
    }
  };
  const run = (a, b, f) => Array.from({ length: b - a + 1 }, (_, k) => f(a + k)), x0 = inner.xs[0], x1 = inner.xs[inner.xs.length - 1], y0 = inner.ys[0], y1 = inner.ys[inner.ys.length - 1];
  side(run(c0, c1, i => g(i, r0)), inner.xs.map(x => ivert(x, y0)));
  side(run(c0, c1, i => g(i, r1)), inner.xs.map(x => ivert(x, y1)));
  side(run(r0, r1, j => g(c0, j)), inner.ys.map(y => ivert(x0, y)));
  side(run(r0, r1, j => g(c1, j)), inner.ys.map(y => ivert(x1, y)));
  // normals from the heights themselves, so light runs on across bands
  const n = pos.length / 3, nor = new Float32Array(3 * n), e = step / 2;
  for (let i = 0; i < n; i++) {
    const x = pos[3 * i], y = pos[3 * i + 1], a = (z(x - e, y) - z(x + e, y)) / step, b = (z(x, y - e) - z(x, y + e)) / step, l = Math.hypot(a, b, 1);
    nor[3 * i] = a / l; nor[3 * i + 1] = b / l; nor[3 * i + 2] = 1 / l;
  }
  return { positions: new Float32Array(pos), normals: nor, indices: new Uint32Array(idx), inner: innerIds, edge: { xs: X.v, ys: Y.v, z } };
}

// ---- the drape's tiles ----
// Four strips round the hole, each cut so that no side passes maxPx.
export function stripTiles(outer, hole, pxPerMm, maxPx) {
  const out = [];
  for (const r of [{ ...outer, y1: hole.y0 }, { ...outer, y0: hole.y1 }, { x0: outer.x0, x1: hole.x0, y0: hole.y0, y1: hole.y1 }, { x0: hole.x1, x1: outer.x1, y0: hole.y0, y1: hole.y1 }]) {
    const w = r.x1 - r.x0, h = r.y1 - r.y0;
    if (w <= 1e-6 || h <= 1e-6) continue;
    const nx = Math.ceil(w * pxPerMm / maxPx), ny = Math.ceil(h * pxPerMm / maxPx);
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) out.push({ x0: r.x0 + w * i / nx, x1: r.x0 + w * (i + 1) / nx, y0: r.y0 + h * j / ny, y1: r.y0 + h * (j + 1) / ny, pxPerMm });
  }
  return out;
}
// Bytes on the GPU for tiles at 4 bytes a pixel with mipmaps.
export const tileBytes = tiles => Math.round(tiles.reduce((s, t) => s + (t.x1 - t.x0) * (t.y1 - t.y0) * t.pxPerMm ** 2, 0) * 4 * 4 / 3);
export const RING_TEXTURE_MAX = 256e6;
// The model's own resolution to `nearMm` from its edge and half beyond; where
// that would pass the memory limit, the far tiles give way first (to a
// quarter), then both together.
export function tilePlan({ model, ring, nearMm, pxPerMm, maxPx, limit = RING_TEXTURE_MAX }) {
  const near = within(grow(model, nearMm), ring), wide = near.x0 > ring.x0 + 1e-6;
  const make = (a, b) => [...stripTiles(near, model, a, maxPx).map(t => ({ ...t, near: true })), ...(wide ? stripTiles(ring, near, b, maxPx) : [])];
  let a = pxPerMm, b = pxPerMm / 2, tiles = make(a, b);
  if (tileBytes(tiles) > limit) {
    const n = tileBytes(tiles.filter(t => t.near)), f = tileBytes(tiles) - n;
    b *= Math.max(0.5, Math.sqrt(Math.max(0, limit - n) / f)); tiles = make(a, b);
    if (tileBytes(tiles) > limit) { const k = Math.sqrt(limit / tileBytes(tiles)) * 0.999; a *= k; b *= k; tiles = make(a, b); }
  }
  return { tiles, near, bytes: tileBytes(tiles), nearScale: a / pxPerMm, farScale: b / pxPerMm };
}
// Triangle indices sorted by the tile their middle falls in: [{ start, count, tile }].
export function groupByTile({ positions: P, indices: I }, tiles) {
  const n = I.length / 3, of = new Uint8Array(n), count = new Uint32Array(tiles.length);
  for (let t = 0; t < n; t++) {
    const x = (P[3 * I[3 * t]] + P[3 * I[3 * t + 1]] + P[3 * I[3 * t + 2]]) / 3, y = (P[3 * I[3 * t] + 1] + P[3 * I[3 * t + 1] + 1] + P[3 * I[3 * t + 2] + 1]) / 3;
    let k = tiles.findIndex(q => x >= q.x0 && x <= q.x1 && y >= q.y0 && y <= q.y1);
    if (k < 0) k = 0;
    of[t] = k; count[k]++;
  }
  const start = new Uint32Array(tiles.length); for (let k = 1; k < tiles.length; k++) start[k] = start[k - 1] + count[k - 1];
  const at = Uint32Array.from(start), indices = new Uint32Array(I.length);
  for (let t = 0; t < n; t++) { const q = 3 * at[of[t]]++; indices[q] = I[3 * t]; indices[q + 1] = I[3 * t + 1]; indices[q + 2] = I[3 * t + 2]; }
  return { indices, groups: tiles.map((_, k) => ({ start: 3 * start[k], count: 3 * count[k], tile: k })).filter(g => g.count) };
}

// ---- softening ----
// The ring's drape is moved toward its own grey (desat) and toward the look's
// background (blend), so that the model still reads as the object. Past
// 800 m of ring both grow with distance to `edge`, where the apron takes over.
export const RING_SOFTEN = { desat: 0.25, blend: 0.10, edge: { desat: 0.45, blend: 0.20 }, rampOverM: 800 };
export function ringSoften(d, padM, S = RING_SOFTEN) {
  const t = S.edge && padM > S.rampOverM ? smoothstep(0, padM, d) : 0;
  return { desat: S.desat + t * ((S.edge?.desat ?? S.desat) - S.desat), blend: S.blend + t * ((S.edge?.blend ?? S.blend) - S.blend) };
}

// ---- the features to paint ----
// As geom/model.js buildModel makes `vectors` (a test holds the two together),
// from parseOSM's output; toMm(lon, lat) -> [x, y] in model mm.
export function ringVectors(osm, toMm, mmPerM, roads = 'major-residential') {
  const V = { roads: [], rail: [], railDisused: [], powerLines: [], residues: [], woods: [], treeRows: [], lakes: [], waterways: [], footprints: [], powerAreas: [], powerPoints: [] };
  const flat = c => { const out = []; for (const [lon, lat] of c) { const [x, y] = toMm(lon, lat); out.push(+x.toFixed(2), +y.toFixed(2)); } return out; };
  const rings = g => polygonsOf(g).map(r => r.map(flat)), line = g => (g.type === 'LineString' ? [g.coordinates] : g.type === 'MultiLineString' ? g.coordinates : polygonsOf(g).flat());
  const profile = ROAD_PROFILES[roads], area = g => g.type === 'Polygon' || g.type === 'MultiPolygon';
  for (const r of osm.roads) if (profile.has(r.kind)) for (const l of line(r.geometry)) V.roads.push({ k: r.kind, p: flat(l) });
  for (const f of osm.features) {
    const g = f.geometry;
    if (f.layer === 'rail' && g.type === 'LineString') {
      if (!['tram', 'subway'].includes(f.kind) && f.status !== 'proposed') V[f.status === 'disused' ? 'railDisused' : 'rail'].push({ k: f.kind, p: flat(g.coordinates) });
    } else if (f.layer === 'residues') {
      if (g.type === 'Point') V.residues.push({ disc: [...flat([g.coordinates]), 1.6] });
      else if (g.type !== 'LineString') for (const r of rings(g)) V.residues.push({ rings: r });
    } else if (f.layer === 'landcover' && (f.kind === 'natural:wood' || f.kind === 'landuse:forest') && area(g)) {
      for (const r of rings(g)) V.woods.push({ rings: r, leaf: f.tags?.leaf_type || null });
    } else if (f.layer === 'trees' && g.type === 'LineString') V.treeRows.push({ p: flat(g.coordinates) });
    else if (f.layer === 'power' && f.status === 'existing' && POWER_AREAS.has(f.kind)) {
      const grp = powerGroup(f.kind);
      if (area(g)) for (const r of rings(g)) V.powerAreas.push({ rings: r, g: grp });
      else if (g.type === 'Point' && !f.kind.startsWith('generator')) V.powerAreas.push({ sq: [...flat([g.coordinates]), Math.max(25 * mmPerM, 2)], g: grp });
    }
  }
  for (const w of osm.water) for (const r of rings(w.geometry)) V.lakes.push({ rings: r });
  for (const w of osm.waterways) for (const l of line(w.geometry)) V.waterways.push({ k: w.kind, p: flat(l) });
  for (const b of osm.buildings) for (const r of rings(b.geometry)) V.footprints.push({ rings: r, r: b.receptor ? 1 : 0 });
  return V;
}
// The features that reach into a tile, moved to its own corner. pad: mm round it.
const each = f => f.rings || (f.p ? [f.p] : [[...(f.disc || f.sq).slice(0, 2)]]);
export function boxed(V) {
  for (const list of Object.values(V)) for (const f of list) {
    let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
    for (const r of each(f)) for (let i = 0; i < r.length; i += 2) { a = Math.min(a, r[i]); c = Math.max(c, r[i]); b = Math.min(b, r[i + 1]); d = Math.max(d, r[i + 1]); }
    f.box = [a, b, c, d];
  }
  return V;
}
export function tileVectors(V, t, pad) {
  const move = r => { const o = new Array(r.length); for (let i = 0; i < r.length; i += 2) { o[i] = r[i] - t.x0; o[i + 1] = r[i + 1] - t.y0; } return o; };
  const out = {};
  for (const [k, list] of Object.entries(V)) {
    out[k] = [];
    for (const f of list) {
      const b = f.box; if (b[2] < t.x0 - pad || b[0] > t.x1 + pad || b[3] < t.y0 - pad || b[1] > t.y1 + pad) continue;
      const m = { ...f };
      if (f.rings) m.rings = f.rings.map(move); if (f.p) m.p = move(f.p);
      if (f.disc) m.disc = [f.disc[0] - t.x0, f.disc[1] - t.y0, f.disc[2]]; if (f.sq) m.sq = [f.sq[0] - t.x0, f.sq[1] - t.y0, f.sq[2]];
      out[k].push(m);
    }
  }
  return out;
}

// ---- the context section cut back to the width it has with no ring ----
export function plainContext(context) {
  const pad = context.pad_plain_m, E = context.elevation;
  if (!pad || pad >= context.pad_m) return { context };
  const px = Math.ceil(pad / E.dx_m - 1e-6), py = Math.ceil(pad / E.dy_m - 1e-6), cx = E.pad_cells_x - px, cy = E.pad_cells_y - py;
  if (cx <= 0 && cy <= 0) return { context };
  const all = decodeContextGrid(E), w = E.w - 2 * cx, h = E.h - 2 * cy, z = new Float32Array(w * h);
  for (let r = 0; r < h; r++) z.set(all.subarray((r + cy) * E.w + cx, (r + cy) * E.w + cx + w), r * w);
  const x0 = E.plain_x0_m ?? E.x0_m + cx * E.dx_m, y1 = E.plain_y_top_m ?? E.y_top_m - cy * E.dy_m, box = { x0: x0 - 60, y0: y1 - (h - 1) * E.dy_m - 60, x1: x0 + (w - 1) * E.dx_m + 60, y1: y1 + 60 };
  return { z, box, context: { ...context, pad_m: pad, elevation: { ...E, w, h, x0_m: x0, y_top_m: y1, pad_cells_x: px, pad_cells_y: py } } };
}
