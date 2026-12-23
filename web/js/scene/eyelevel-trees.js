// Separate trees for the eye-level view (GIS quality brief, stage 8b): what to
// draw, worked out from one viewpoint. No three.js and no DOM, so Node can test it.
//
// Measured (pipeline eyelevel_trees.py): where each tree stands, its height,
// the width of its crown and where the crown begins. Drawn, not measured
// (SCHEMATIC): leaves, branches, trunks and the outline of the crown.
//
// Leaves are small round cards. Each faces the lens itself, not the picture
// plane, so the 2-degree strips of a panorama all see the same card. Nearer
// trees get more and smaller cards; the number falls smoothly with distance
// and depends only on the viewpoint, so nothing changes while turning. Every
// choice is seeded from the tree's position: the same place gives the same picture.
// Sight lines never read this file; they meet the survey surface (eyelevel-land.js).
export const TREE_TYPES = ['broadleaf', 'spruce', 'scots_pine', 'birch', 'young'];
export const LOW = 5, GRASS = 6;             // colour slots after the tree types: hedges and scrub; growth under 1 m
export const SECTORS = 24;                   // drawn by bearing, so that a narrow strip draws only what it sees
const CARDS_AT_1M = 9000, CARDS = [5, 160], CLEAR = 4, NEAR_ALL = 20;
const TURN = 2 * Math.PI * 0.5698402910, RISE = 0.7548776662;   // an even spread in two directions at once (the plane's R2 sequence)
const EVERGREEN = [false, true, true, false, false];

const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
export function decodeTrees(T) {
  const b = bytes(T.data), v = new DataView(b.buffer), n = T.count, f = () => new Float32Array(n), o = { n, x: f(), y: f(), h: f(), r: f(), base: f(), type: new Uint8Array(n), assumed: new Uint8Array(n) };
  if (T.record !== '<HHHBBB' || b.length !== 9 * n) throw new Error('unknown tree record');
  for (let i = 0, p = 0; i < n; i++, p += 9) {
    o.x[i] = v.getUint16(p, true) / 10; o.y[i] = v.getUint16(p + 2, true) / 10; o.h[i] = v.getUint16(p + 4, true) / 10; o.r[i] = b[p + 6] / 10; o.base[i] = b[p + 7] / 10;
    o.type[i] = b[p + 8] & 127; o.assumed[i] = b[p + 8] >> 7;
  }
  return o;
}
export function decodeBits(L) { const b = bytes(L.bits), o = new Uint8Array(L.w * L.h); for (let i = 0; i < o.length; i++) o[i] = (b[i >> 3] >> (i & 7)) & 1; return o; }

export function seeded(x, y) {
  let s = (Math.imul(Math.round(x * 10), 73856093) ^ Math.imul(Math.round(y * 10), 19349663)) >>> 0;
  return () => { s = (s + 0x6d2b79f5) >>> 0; let q = Math.imul(s ^ (s >>> 15), 1 | s); q = (q + Math.imul(q ^ (q >>> 7), 61 | q)) ^ q; return ((q ^ (q >>> 14)) >>> 0) / 4294967296; };
}
// Crown half-width at a share t of the way up it, as a share of its measured radius.
const oval = (t, c, w) => Math.sqrt(Math.max(0.04, 1 - ((t - c) / w) ** 2));
export const PROFILE = [t => oval(t, 0.4, 0.62), t => 0.05 + 0.95 * (1 - t), t => (t < 0.4 ? 0.35 : oval(t, 0.7, 0.36)), t => 0.9 * oval(t, 0.42, 0.62), t => oval(t, 0.4, 0.62)];
export const cardCount = (d, r, hc) => Math.min(CARDS[1], Math.max(CARDS[0], Math.round(CARDS_AT_1M / Math.max(d, 1) * Math.sqrt(r * hc / 20))));

// land: createLand's result with .trees; eye: [x, y, z]. Returns { cards, wood, trees, low }, each of
// cards and wood { n, sector (first index of each, last = the ones near the lens), and flat arrays }.
//   card: C x, y, z, seed; S half-width, half-height, colour slot, shade; N outward direction
//   wood: A x, y, z, radius; B x, y, z, radius; K colour slot
export function plant(land, eye, { proposal = true, bare = false } = {}) {
  const T = land.trees, cards = [], wood = [], { A, W, H, above, kind, masked } = land, count = { trees: 0, low: 0, hidden: 0 };
  const cellOf = (x, y) => Math.min(A.h - 1, Math.max(0, Math.floor((H - y) / H * A.h))) * A.w + Math.min(A.w - 1, Math.max(0, Math.floor(x / W * A.w)));
  const out = (x, y) => proposal && masked[cellOf(x, y)] === 1;
  const card = (x, y, z, seed, sx, sy, k, shade, nx, ny, nz) => { if (!out(x, y) && Math.hypot(x - eye[0], y - eye[1]) >= CLEAR) cards.push([x, y, z, seed, sx, sy, k, shade, nx, ny, nz]); };
  for (let i = 0; i < T.n; i++) {
    const x = T.x[i], y = T.y[i], h = T.h[i], r = T.r[i], b = Math.min(T.base[i], h - 0.5), k = T.type[i], hc = h - b, d = Math.hypot(x - eye[0], y - eye[1]), g = land.dtm(x, y), R = seeded(x, y), prof = PROFILE[k] || PROFILE[0];
    const n = cardCount(d, r, hc), s0 = Math.min(1.25 * Math.sqrt(r * hc / n), 0.6 * r, 0.45 * hc), phase = R() * 6.283, start = R(), tone = 0.94 + 0.12 * R();
    if (out(x, y)) { count.hidden++; continue; }                   // stands inside a proposed footprint
    count.trees++;
    for (let j = 0; j < n; j++) {
      let t = j ? (start + j * RISE) % 1 : 1; if (k === 1 && j) t = 1 - Math.sqrt(1 - t);        // a cone holds more low down
      const s = s0 * (k === 1 ? 0.5 + 0.5 * (1 - t) : 0.8 + 0.35 * R()), a = phase + j * TURN, u = j ? Math.sqrt(0.3 + 0.7 * R()) : 0;
      const z = b + s + t * Math.max(0, hc - 2 * s), q = u * Math.max(0, r * prof(t) - 0.6 * s), nx = Math.cos(a) * u, ny = Math.sin(a) * u, nz = (2 * t - 1) * 0.9 + 0.35, l = Math.hypot(nx, ny, nz) || 1;
      // no leaf above the survey: where the crown's outline is fuller than what was measured, the card moves in, then down
      let e = q, px = x, py = y, m = 0; for (let w = 0; w < 4; w++, e *= 0.6) { px = x + Math.cos(a) * e; py = y + Math.sin(a) * e; m = above[cellOf(px, py)]; if (m >= z + 0.6 * s) break; }
      card(px, py, g + Math.min(z, Math.max(b + s * 0.5, m - 0.6 * s)), R(), s, s, k, tone * (0.84 + 0.26 * t + 0.14 * (R() - 0.5)), nx / l, ny / l, nz / l);
    }
    if (d < CLEAR) continue;
    const leafless = bare && !EVERGREEN[k], w = 0.03 + 0.013 * h, top = leafless ? 0.8 : 0.45, m = leafless ? (d < 150 ? 14 : d < 500 ? 8 : d < 1200 ? 4 : 0) : d < 120 && k !== 1 ? 5 : 0;
    wood.push([x, y, g - 0.3, w, x, y, g + b + hc * top, w * 0.35, k]);
    for (let j = 0; j < m; j++) {
      const t0 = (j + R()) / m * 0.6, t1 = Math.min(0.97, t0 + 0.2 + 0.3 * R()), a = phase + j * TURN, q = r * prof(t1) * (0.65 + 0.3 * R());
      const px = x + Math.cos(a) * q, py = y + Math.sin(a) * q, roof = above[cellOf(px, py)], z0 = b * 0.9 + hc * t0 * top; if (roof < z0) continue;      // nor any branch
      wood.push([x, y, g + z0, w * 0.45 * (1 - 0.6 * t0), px, py, g + Math.min(b + hc * t1, roof), w * 0.1, k]);
    }
  }
  // hedges, scrub and long grass: the growth outside every crown, on the survey's own 2 m cells, taken together farther off
  const L = land.low, dx = W / A.w, dy = H / A.h, B = 4;
  for (let r0 = 0; r0 < A.h; r0 += B) for (let c0 = 0; c0 < A.w; c0 += B) {
    const D = Math.hypot((c0 + 2) * dx - eye[0], H - (r0 + 2) * dy - eye[1]), G = D < 250 ? 1 : D < 700 ? 2 : 4;
    for (let r1 = r0; r1 < Math.min(A.h, r0 + B); r1 += G) for (let c1 = c0; c1 < Math.min(A.w, c0 + B); c1 += G) {
      let m = 0, sx = 0, sy = 0, hi = 0;
      for (let r = r1; r < Math.min(A.h, r1 + G); r++) for (let c = c1; c < Math.min(A.w, c1 + G); c++) { const i = r * A.w + c; if (!L[i] || kind[i] === 2 || (proposal && masked[i])) continue; m++; sx += (c + 0.5) * dx; sy += H - (r + 0.5) * dy; hi = Math.max(hi, above[i]); }
      if (!m) continue;
      count.low += m; const x = sx / m, y = sy / m, d = Math.hypot(x - eye[0], y - eye[1]), R = seeded(x, y), n = G > 1 ? 1 : Math.min(7, Math.max(1, Math.round(110 / Math.max(d, 1)))), g = land.dtm(x, y), wide = (dx * Math.sqrt(m) * 0.62) / Math.sqrt(Math.max(1, n * 0.45));
      for (let j = 0; j < n; j++) {
        const tall = Math.min(hi / 2 * 1.1, Math.max(wide, hi * 0.3)), z = hi - tall - (n > 1 ? R() * Math.max(0, hi - 1.6 * tall) : 0), o = n > 1 ? dx * 0.9 : 0;
        card(x + (R() - 0.5) * o, y + (R() - 0.5) * o, g + z, R(), wide * (0.9 + 0.3 * R()), tall * (0.8 + 0.2 * R()), hi < 1 ? GRASS : LOW, 0.86 + 0.2 * R(), 0, 0, 1);
      }
    }
  }
  const pack = (list, at, layout) => {
    const sec = q => { const [x, y] = at(q), d = Math.hypot(x - eye[0], y - eye[1]); return d < NEAR_ALL ? SECTORS : Math.floor((Math.atan2(x - eye[0], y - eye[1]) / (2 * Math.PI) + 1) % 1 * SECTORS) % SECTORS; };
    const s = list.map(sec), first = new Uint32Array(SECTORS + 2); for (const v of s) first[v + 1]++; for (let i = 1; i < first.length; i++) first[i] += first[i - 1];
    const next = first.slice(), o = { n: list.length, first }; for (const [k, , w] of layout) o[k] = new Float32Array(list.length * w);
    list.forEach((q, i) => { const p = next[s[i]]++; for (const [k, from, w] of layout) for (let j = 0; j < w; j++) o[k][p * w + j] = q[from + j]; });
    return o;
  };
  return { cards: pack(cards, q => q, [['C', 0, 4], ['S', 4, 4], ['N', 8, 3]]), wood: pack(wood, q => [q[4], q[5]], [['A', 0, 4], ['B', 4, 4], ['K', 8, 1]]), ...count };
}
