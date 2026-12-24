// The LiDAR surface files (pipeline lidar_surface.py) as numbers and triangles. Pure functions, so Node can test them.

// Heights in metres, NaN where there is no survey. v: one of the file's levels.
export function decodeLevel(v, gapDm) {
  const raw = atob(v.data), b = new Uint8Array(raw.length);
  for (let i = 0; i < b.length; i++) b[i] = raw.charCodeAt(i);
  const d = new Int16Array(b.buffer), z = new Float32Array(v.w * v.h);
  for (let r = 0, o = 0; r < v.h; r++) for (let c = 0, a = 0; c < v.w; c++, o++) { a += d[o]; z[o] = a === gapDm ? NaN : a / 10; }
  return z;
}

export const levelRect = v => ({ x0: v.x0_m, y0: v.y_top_m - (v.h - 1) * v.dy_m, x1: v.x0_m + (v.w - 1) * v.dx_m, y1: v.y_top_m });

// The triangles of one level, leaving out cells with a gap at any corner and cells inside `hole` (a rectangle in
// metres, or null). place(x, y, z) gives the drawn position; the
// texture runs over `app` [x0, y0, x1, y1].
export function levelMesh(v, z, { hole = null, app, place }) {
  const P = new Float32Array(v.w * v.h * 3), U = new Float32Array(v.w * v.h * 2), I = [];
  const xs = Array.from({ length: v.w }, (_, c) => v.x0_m + c * v.dx_m), ys = Array.from({ length: v.h }, (_, r) => v.y_top_m - r * v.dy_m), e = 0.01 * v.dx_m;
  for (let r = 0, o = 0; r < v.h; r++) for (let c = 0; c < v.w; c++, o++) {
    const h = z[o], p = place(xs[c], ys[r], Number.isFinite(h) ? h : 0);
    P[3 * o] = p[0]; P[3 * o + 1] = p[1]; P[3 * o + 2] = p[2];
    U[2 * o] = (xs[c] - app[0]) / (app[2] - app[0]); U[2 * o + 1] = (ys[r] - app[1]) / (app[3] - app[1]);
  }
  const inHole = (r, c) => hole && xs[c] >= hole.x0 - e && xs[c + 1] <= hole.x1 + e && ys[r + 1] >= hole.y0 - e && ys[r] <= hole.y1 + e;
  for (let r = 0; r + 1 < v.h; r++) for (let c = 0; c + 1 < v.w; c++) {
    const a = r * v.w + c, b = a + 1, d = a + v.w, f = d + 1;
    if (!Number.isFinite(z[a] + z[b] + z[d] + z[f]) || inHole(r, c)) continue;
    I.push(a, d, b, b, d, f);
  }
  return { positions: P, uvs: U, indices: new Uint32Array(I) };
}

// The two finer levels on every third line, for a small device (a third of the triangles or fewer). The spacing of
// each stays a whole share of the next one's, and the finest level's edge is laid on the next one's lines again.
export function thinLevels(levels, k = 3) {
  const out = levels.slice(0, 2).map(({ v, z }) => {
    const w = (v.w - 1) / k + 1, h = (v.h - 1) / k + 1, q = new Float32Array(w * h);
    for (let r = 0; r < h; r++) for (let c = 0; c < w; c++) q[r * w + c] = z[r * k * v.w + c * k];
    return { v: { ...v, w, h, dx_m: v.dx_m * k, dy_m: v.dy_m * k }, z: q };
  });
  const [{ v, z }, next] = out, n = next ? Math.round(next.v.dx_m / v.dx_m) : 1;
  const lay = (len, at) => { for (let i = 0; i < len; i++) { const f = i % n; if (f) z[at(i)] = z[at(i - f)] + (z[at(i - f + n)] - z[at(i - f)]) * f / n; } };
  if (n > 1) { for (const r of [0, v.h - 1]) lay(v.w, i => r * v.w + i); for (const c of [0, v.w - 1]) lay(v.h, i => i * v.w + c); }
  return [...out, ...levels.slice(2)];
}

// Height at (x, y) in metres on the finest level that has one there, or NaN.
export function levelHeight(levels, x, y) {
  for (const { v, z } of levels) {
    const c = Math.round((x - v.x0_m) / v.dx_m), r = Math.round((v.y_top_m - y) / v.dy_m);
    if (c >= 0 && r >= 0 && c < v.w && r < v.h) return z[r * v.w + c];
  }
  return NaN;
}
