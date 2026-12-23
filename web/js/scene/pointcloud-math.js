// Point Cloud look: the pure parts (no three.js), so they can be tested in
// node. Everything works in print millimetres, z up, on the model's height
// grid (grid: { nx, ny, dx, dy, Wmm, Hmm }; z[j * nx + i] with row 0 at the
// north edge, as heightSampler reads it). Screen only: nothing here touches
// the print geometry.
import { prng } from './palettes.js';

export const hexRGB = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
const mix = (a, b, t) => a.map((v, k) => v + (b[k] - v) * t);
const clamp01 = v => (v < 0 ? 0 : v > 1 ? 1 : v);

// Brightness of the ground per grid cell (0-1): slope and ridges (convexity)
// catch the light; flat ground and hollows stay dim.
export function groundLight(grid, z, { slopeGain = 2.2, ridgeGain = 9, floor = 0.18 } = {}) {
  const { nx, ny, dx, dy } = grid, out = new Float32Array(nx * ny);
  const at = (i, j) => z[Math.min(ny - 1, Math.max(0, j)) * nx + Math.min(nx - 1, Math.max(0, i))];
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const gx = (at(i + 1, j) - at(i - 1, j)) / (2 * dx), gy = (at(i, j + 1) - at(i, j - 1)) / (2 * dy);
    const slope = Math.hypot(gx, gy);
    const ridge = (at(i, j) - (at(i - 2, j) + at(i + 2, j) + at(i, j - 2) + at(i, j + 2)) / 4) / (2 * Math.max(dx, dy));
    out[j * nx + i] = clamp01(floor + slopeGain * slope + ridgeGain * Math.max(0, ridge));
  }
  return out;
}

// The terrain returns: `count` points scattered at random over the plate (so
// any prefix of the list is an even, thinner sample: the LOD draws a prefix),
// on the displayed surface, coloured by groundLight, with size and alpha
// jitter. zAt(x, y): ground (mm); waterAt(x, y): true over open water.
// keep(x, y), where given: only the points it accepts (the places without survey returns).
export function samplePoints({ grid, z, zAt, waterAt = null, count, seed = 1, cfg, keep = null }) {
  const r = prng(seed), light = groundLight(grid, z, cfg);
  const lo = hexRGB(cfg.terrainLow), hi = hexRGB(cfg.terrainHigh), wet = hexRGB(cfg.water);
  const pos = new Float32Array(count * 3), col = new Float32Array(count * 3), aux = new Float32Array(count * 2);
  const { nx, ny, dx, dy, Wmm, Hmm } = grid;
  const [s0, s1] = cfg.pointPx, [a0, a1] = cfg.alpha;
  let k = 0;
  for (let tries = 0; tries < count; tries++) {
    const x = r() * Wmm, y = r() * Hmm;
    if (keep && !keep(x, y)) continue;
    const i = Math.min(nx - 1, Math.round(x / dx)), j = Math.min(ny - 1, Math.max(0, Math.round((Hmm - y) / dy)));
    const water = waterAt ? waterAt(x, y) : false;
    pos[3 * k] = x; pos[3 * k + 1] = y; pos[3 * k + 2] = zAt(x, y) + cfg.lift;
    const b = water ? 0 : light[j * nx + i] ** (cfg.lightGamma ?? 1), c = water ? wet : mix(lo.map(v => v * (cfg.dimFlat ?? 1)), hi, b);
    const glint = 0.75 + 0.5 * r();                        // a little per-return variation
    col[3 * k] = c[0] * glint; col[3 * k + 1] = c[1] * glint; col[3 * k + 2] = c[2] * glint;
    aux[2 * k] = s0 + (s1 - s0) * (water ? 0.2 : 0.35 * r() + 0.65 * b);       // size (px)
    aux[2 * k + 1] = water ? cfg.waterAlpha : a0 + (a1 - a0) * (0.4 * r() + 0.6 * b);   // alpha
    k++;
  }
  return keep ? { pos: pos.slice(0, 3 * k), col: col.slice(0, 3 * k), aux: aux.slice(0, 2 * k) } : { pos, col, aux };
}

// How many of the points to draw: about one per `spacingPx` device pixels over
// the plate's area on screen (pxPerMm: device px per model mm at the target).
export function lodCount({ Wmm, Hmm, pxPerMm, spacingPx, min, max }) {
  const n = Math.round(Wmm * Hmm * pxPerMm * pxPerMm / (spacingPx * spacingPx));
  return Math.max(Math.min(min, max), Math.min(max, n));
}

// A round interval near span / n (1, 2 or 5 x 10^k).
export function niceStep(span, n) {
  const raw = span / Math.max(1, n), p = 10 ** Math.floor(Math.log10(raw || 1)), m = raw / p;
  return (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * p;
}

// Contour filaments (marching squares) on the height grid: segments
// [x0, y0, z0, x1, y1, z1, ...] at every `step` mm of height.
export function contourSegments(grid, z, step, lift = 0) {
  const { nx, ny, dx, dy, Hmm } = grid, out = [];
  let lo = Infinity, hi = -Infinity;
  for (const v of z) { if (v < lo) lo = v; if (v > hi) hi = v; }
  if (!(step > 0) || !(hi > lo)) return new Float32Array(0);
  const X = i => Math.min(i * dx, grid.Wmm), Y = j => Math.max(0, Hmm - j * dy);
  for (let level = Math.ceil(lo / step) * step; level <= hi; level += step) {
    for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
      const v = [z[j * nx + i], z[j * nx + i + 1], z[(j + 1) * nx + i + 1], z[(j + 1) * nx + i]];
      const c = [[X(i), Y(j)], [X(i + 1), Y(j)], [X(i + 1), Y(j + 1)], [X(i), Y(j + 1)]];
      const hits = [];
      for (let e = 0; e < 4; e++) {
        const a = v[e], b = v[(e + 1) % 4];
        if ((a < level) !== (b < level)) {
          const t = (level - a) / (b - a), p = c[e], q = c[(e + 1) % 4];
          hits.push([p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t]);
        }
      }
      for (let h = 0; h + 1 < hits.length; h += 2) out.push(hits[h][0], hits[h][1], level + lift, hits[h + 1][0], hits[h + 1][1], level + lift);
    }
  }
  return Float32Array.from(out);
}

// A polyline [x, y, x, y, ...] laid on the ground as segments, densified so it
// follows the terrain (step mm), lifted by `lift` mm; pieces off the plate are dropped.
export function drapeLine(p, zAt, { step = 0.5, lift = 0.1, Wmm = Infinity, Hmm = Infinity } = {}) {
  const out = [];
  const on = (x, y) => x >= 0 && y >= 0 && x <= Wmm && y <= Hmm;
  for (let k = 2; k < p.length; k += 2) {
    const x0 = p[k - 2], y0 = p[k - 1], x1 = p[k], y1 = p[k + 1];
    const n = Math.max(1, Math.ceil(Math.hypot(x1 - x0, y1 - y0) / step));
    for (let s = 0; s < n; s++) {
      const ax = x0 + (x1 - x0) * s / n, ay = y0 + (y1 - y0) * s / n, bx = x0 + (x1 - x0) * (s + 1) / n, by = y0 + (y1 - y0) * (s + 1) / n;
      if (!on(ax, ay) || !on(bx, by)) continue;
      out.push(ax, ay, zAt(ax, ay) + lift, bx, by, zAt(bx, by) + lift);
    }
  }
  return out;
}

// Evenly spaced points along segments [x0,y0,z0,x1,y1,z1,...] (halo sprites, markers).
export function pointsAlong(seg, step) {
  const out = [];
  let carry = 0;
  for (let k = 0; k < seg.length; k += 6) {
    const L = Math.hypot(seg[k + 3] - seg[k], seg[k + 4] - seg[k + 1], seg[k + 5] - seg[k + 2]);
    let t = carry;
    while (t <= L) { const f = L ? t / L : 0; out.push(seg[k] + (seg[k + 3] - seg[k]) * f, seg[k + 1] + (seg[k + 4] - seg[k + 1]) * f, seg[k + 2] + (seg[k + 5] - seg[k + 2]) * f); t += step; }
    carry = t - L;
  }
  return out;
}

// A lattice-tower outline at unit height, as segments (local x across the
// line, y along it, z up): four tapering legs, horizontal frames, X-bracing on
// each face, and three crossarms (the widths of props.js's solid tower).
export function latticeTower() {
  const levels = [0, 0.2, 0.4, 0.62, 0.78, 0.93, 1];
  const half = h => (h <= 0.62 ? 0.12 - (0.12 - 0.035) * h / 0.62 : 0.035 - 0.015 * (h - 0.62) / 0.38);
  const corner = (h, c) => { const w = half(h); return [[-w, -w], [w, -w], [w, w], [-w, w]][c].concat(h); };
  const s = [];
  const seg = (a, b) => s.push(...a, ...b);
  for (let l = 0; l < levels.length - 1; l++) {
    const h0 = levels[l], h1 = levels[l + 1];
    for (let c = 0; c < 4; c++) {
      seg(corner(h0, c), corner(h1, c));                               // leg
      seg(corner(h1, c), corner(h1, (c + 1) % 4));                     // frame
      if (h1 <= 0.62) { seg(corner(h0, c), corner(h1, (c + 1) % 4)); seg(corner(h0, (c + 1) % 4), corner(h1, c)); }   // X-bracing
    }
  }
  for (const [h, w] of [[0.62, 0.25], [0.78, 0.31], [0.93, 0.21]]) {
    seg([-w, 0, h], [w, 0, h]);                                          // arm
    seg([-w, 0, h], [-half(h), 0, h + 0.05]); seg([w, 0, h], [half(h), 0, h + 0.05]);   // ties
    seg([-w, 0, h], [-w, 0, h - 0.04]); seg([w, 0, h], [w, 0, h - 0.04]);               // insulators
  }
  return s;
}
export function poleGlyph() { return [0, 0, 0, 0, 0, 1, -0.1, 0, 0.93, 0.1, 0, 0.93]; }
// A wind turbine: tower, nacelle and three blades (unit hub height, rotor radius R).
export function turbineGlyph(R) {
  const s = [0, 0, 0, 0, 0, 1];
  for (let b = 0; b < 3; b++) { const a = Math.PI / 2 + b * 2 * Math.PI / 3; s.push(0, -0.03, 1, Math.cos(a) * R, -0.03, 1 + Math.sin(a) * R); }
  return s;
}
// A glyph's strokes as thin tubes: each segment becomes four parallel lines
// round it at radius r (glyph units), on two axes square to the segment. Lines
// are one pixel wide in WebGL, so this is how a turbine gets the weight the
// lattice pylons have from their legs and bracing.
export function tubeGlyph(unit, r) {
  if (!(r > 0)) return unit;
  const out = [];
  for (let k = 0; k < unit.length; k += 6) {
    const a = unit.slice(k, k + 3), b = unit.slice(k + 3, k + 6);
    const d = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], L = Math.hypot(...d) || 1;
    const u = d.map(v => v / L);
    const ref = Math.abs(u[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0];
    const cross = (p, q) => [p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]];
    const n1 = cross(u, ref), l1 = Math.hypot(...n1), m1 = n1.map(v => v / l1), m2 = cross(u, m1);
    for (const [s, n] of [[1, m1], [-1, m1], [1, m2], [-1, m2]]) {
      const o = n.map(v => v * s * r);
      out.push(a[0] + o[0], a[1] + o[1], a[2] + o[2], b[0] + o[0], b[1] + o[1], b[2] + o[2]);
    }
  }
  return out;
}
// Place a unit glyph: scale h, turn by yaw (radians about z), move to (x, y, z0).
export function placeGlyph(unit, { x, y, z0, h, yaw = 0 }) {
  const c = Math.cos(yaw), s = Math.sin(yaw), out = new Array(unit.length);
  for (let k = 0; k < unit.length; k += 3) {
    const u = unit[k] * h, v = unit[k + 1] * h;
    out[k] = x + u * c - v * s; out[k + 1] = y + u * s + v * c; out[k + 2] = z0 + unit[k + 2] * h;
  }
  return out;
}

// The model's bounding box (0..W, 0..H, 0..top) as 12 edges, and its 8 corners.
export function boxEdges(W, H, top) {
  const c = [[0, 0, 0], [W, 0, 0], [W, H, 0], [0, H, 0], [0, 0, top], [W, 0, top], [W, H, top], [0, H, top]];
  const e = [[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 7], [7, 4], [0, 4], [1, 5], [2, 6], [3, 7]];
  return { segments: e.flatMap(([a, b]) => [...c[a], ...c[b]]), corners: c.flat() };
}

// Tree returns: a small cluster per tree, around the crown above its ground.
// trees: decodeTrees() (metres); mmPerM; zAt(x, y) mm.
export function treePoints(trees, { mmPerM, zAt, Wmm, Hmm, seed = 1, cfg, max = Infinity, keep = null }) {
  const r = prng(seed ^ 0x9e3779b9), lo = hexRGB(cfg.treeLow), hi = hexRGB(cfg.treeHigh);
  const pos = [], col = [];
  const [n0, n1] = cfg.treePointsPerTree;
  for (let i = 0; i < trees.count && pos.length / 3 < max; i++) {
    const x = trees.x[i] * mmPerM, y = trees.y[i] * mmPerM;
    if (x < 0 || y < 0 || x > Wmm || y > Hmm || (keep && !keep(x, y))) continue;
    const h = Math.max(2, trees.h[i]) * mmPerM * cfg.treeHeightK, rad = Math.max(1.5, trees.crownR[i]) * mmPerM, g = zAt(x, y);
    const n = Math.round(n0 + (n1 - n0) * Math.min(1, trees.crownR[i] / 6));
    for (let k = 0; k < n; k++) {
      const a = r() * 2 * Math.PI, d = Math.sqrt(r()) * rad, up = 0.35 + 0.65 * r();
      pos.push(x + Math.cos(a) * d, y + Math.sin(a) * d, g + cfg.lift + h * up);
      const c = mix(lo, hi, 0.3 * r() + 0.7 * up);
      col.push(...c);
    }
  }
  return { pos: Float32Array.from(pos), col: Float32Array.from(col) };
}

// ---- Real survey returns (pipeline survey_points.py; <site>.points.bin.gz, unzipped) ----
// A header, then for every cell of the model one laser return, with up to two
// more where it came from a tree. Returned in a random order, so that any
// prefix is an even, thinner sample. x, y: metres in the model's frame; up:
// metres above the survey's ground; cls: 0 ground or low growth, 1 tree,
// 2 building, 3 other. empty: 1 for each block of BLOCK x BLOCK cells that
// sent back nothing (open water, or no survey).
export const SURVEY = { GROUND: 0, TREE: 1, BUILDING: 2, OTHER: 3, BLOCK: 8 };
export function decodeSurvey(raw, seed = 1) {
  const n = new DataView(raw.buffer, raw.byteOffset, 4).getUint32(0, true), head = JSON.parse(new TextDecoder().decode(raw.subarray(4, 4 + n)));
  if (head.schema !== 'hyperscale-landscapes/survey-points@1') throw new Error('survey points: unknown file');
  let o = 4 + n; const A = {};
  for (const [k, size] of head.arrays) { A[k] = raw.subarray(o, o + size); o += size; }
  const { w, h, none, step_m, raised_code, returns: count } = head, dx = head.W_m / w, dy = head.H_m / h, B = SURVEY.BLOCK, bw = Math.ceil(w / B), bh = Math.ceil(h / B);
  const x = new Float32Array(count), y = new Float32Array(count), up = new Float32Array(count), cls = new Uint8Array(count), empty = new Uint8Array(bw * bh).fill(1);
  const r = prng(seed), order = new Uint32Array(count); for (let i = 0; i < count; i++) order[i] = i;
  for (let i = count - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)), t = order[i]; order[i] = order[j]; order[j] = t; }
  const sub = i => (A.sub[i >> 1] >> (i & 1 ? 4 : 0)) & 15;
  let k = 0, q = 0, s = 0; const trees = [];
  const put = (cell, code, c, at) => { const i = order[k++]; x[i] = (cell % w + ((at & 3) + 0.5) / 4) * dx; y[i] = head.H_m - (Math.floor(cell / w) + ((at >> 2) + 0.5) / 4) * dy; up[i] = code * step_m; cls[i] = c; };
  for (let c = 0; c < w * h; c++) {
    const code = A.up[c]; if (code === none) continue;
    const kind = code >= raised_code ? A.cls[q++] : 0; if (kind === SURVEY.TREE) trees.push(c);
    empty[Math.floor(c / w / B) * bw + Math.floor(c % w / B)] = 0; put(c, code, kind, sub(s++));
  }
  for (let i = 0; i < trees.length; i++) for (let j = 0; j < 2; j++) { const code = A.more[2 * i + j], at = sub(s++); if (code !== none) put(trees[i], code, SURVEY.TREE, at); }
  if (k !== count) throw new Error('survey points: count does not match');
  return { head, count, x, y, up, cls, empty: (xm, ym) => empty[Math.min(bh - 1, Math.max(0, Math.floor((head.H_m - ym) / dy / B))) * bw + Math.min(bw - 1, Math.max(0, Math.floor(xm / dx / B)))] === 1 };
}

// The returns as points on the model, at their surveyed height above the
// displayed ground (heightK: the model's own height exaggeration), in three sets: ground,
// trees, and raised (buildings and other structures). Ground returns are lit as the sampled ones are.
export function surveyPoints(S, { grid, z, zAt, mmPerM, heightK = 1, cfg, max = Infinity, seed = 1 }) {
  const n = Math.min(S.count, max), num = [0, 0, 0], setOf = [0, 1, 2, 2], r = prng(seed ^ 0x51ed270b), light = groundLight(grid, z, cfg);
  for (let i = 0; i < n; i++) num[setOf[S.cls[i]]]++;
  const out = num.map(m => ({ pos: new Float32Array(m * 3), col: new Float32Array(m * 3), aux: new Float32Array(m * 2) })), at = [0, 0, 0];
  const lo = hexRGB(cfg.terrainLow).map(v => v * (cfg.dimFlat ?? 1)), hi = hexRGB(cfg.terrainHigh), t0 = hexRGB(cfg.treeLow), t1 = hexRGB(cfg.treeHigh), [s0, s1] = cfg.pointPx, [a0, a1] = cfg.alpha;
  for (let i = 0; i < n; i++) {
    const g = setOf[S.cls[i]], k = at[g]++, o = out[g], x = S.x[i] * mmPerM, y = S.y[i] * mmPerM, ground = g === 0, u = r();
    o.pos[3 * k] = x; o.pos[3 * k + 1] = y; o.pos[3 * k + 2] = zAt(x, y) + cfg.lift + (ground ? 0 : S.up[i] * mmPerM * heightK);
    let c, size, alpha;
    if (ground) {
      const b = light[Math.min(grid.ny - 1, Math.max(0, Math.round((grid.Hmm - y) / grid.dy))) * grid.nx + Math.min(grid.nx - 1, Math.round(x / grid.dx))] ** (cfg.lightGamma ?? 1);
      c = mix(lo, hi, b); size = s0 + (s1 - s0) * (0.35 * u + 0.65 * b); alpha = a0 + (a1 - a0) * (0.4 * r() + 0.6 * b);
    } else if (g === 1) { c = mix(t0, t1, clamp01(S.up[i] / 20)); size = cfg.treePx * (0.7 + 0.6 * u); alpha = cfg.treeAlpha; } else { c = hi; size = s1; alpha = a1; }
    const glint = 0.75 + 0.5 * r();
    for (let j = 0; j < 3; j++) o.col[3 * k + j] = c[j] * glint;
    o.aux[2 * k] = size; o.aux[2 * k + 1] = alpha;
  }
  return { ground: out[0], trees: out[1], raised: out[2] };
}
