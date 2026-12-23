// The woodland canopy as one printable surface: decode the bundle's
// `woodland` section and keep what will print at this scale. The rules are
// those of pipeline/hyperscale_landscapes/providers/woodland_surface.py and
// are tested against the same cases (pipeline/tests/fixtures/woodland.json).
export const NOT_TREE_M = 2.5, MIN_PRINT_MM = 1;

export function decodeWoodland(s) {
  if (!s) return null;
  const bin = Uint8Array.from(atob(s.data), c => c.charCodeAt(0)), z = new Float64Array(s.w * s.h);
  for (let i = 0; i < z.length; i++) z[i] = bin[i] * s.step_m;
  return { ...s, data: null, z };
}

function opened(m, w, h, k) {                       // what a k x k square fits inside
  if (k <= 1) return m.slice();
  const c = new Int32Array((w + 1) * (h + 1)), out = new Uint8Array(m.length);
  for (let r = 0; r < h; r++) for (let i = 0; i < w; i++) c[(r + 1) * (w + 1) + i + 1] = m[r * w + i] + c[r * (w + 1) + i + 1] + c[(r + 1) * (w + 1) + i] - c[r * (w + 1) + i];
  for (let r = 0; r + k <= h; r++) for (let i = 0; i + k <= w; i++) {
    if (c[(r + k) * (w + 1) + i + k] - c[r * (w + 1) + i + k] - c[(r + k) * (w + 1) + i] + c[r * (w + 1) + i] !== k * k) continue;
    for (let b = 0; b < k; b++) out.fill(1, (r + b) * w + i, (r + b) * w + i + k);
  }
  return out;
}
function patches(m, w, h, want, fn) {               // each 4-connected patch of cells equal to `want`
  const seen = new Uint8Array(m.length), stack = [];
  for (let s = 0; s < m.length; s++) {
    if (seen[s] || !!m[s] !== want) continue;
    const cells = []; let edge = false; seen[s] = 1; stack.push(s);
    while (stack.length) {
      const k = stack.pop(), c = k % w, r = (k - c) / w; cells.push(k);
      if (!c || !r || c === w - 1 || r === h - 1) edge = true;
      for (const [ok, q] of [[c > 0, k - 1], [c < w - 1, k + 1], [r > 0, k - w], [r < h - 1, k + w]]) if (ok && !seen[q] && !!m[q] === want) { seen[q] = 1; stack.push(q); }
    }
    fn(cells, edge);
  }
}

export function printable({ z, w, h, cell_m }, mmPerM) {
  const wide = MIN_PRINT_MM / mmPerM / cell_m, least = wide * wide, tall = Uint8Array.from(z, v => (v >= NOT_TREE_M - 1e-6 ? 1 : 0));
  const m = opened(tall, w, h, Math.max(1, Math.ceil(wide - 1e-9)));
  const fill = []; patches(m, w, h, false, (cells, edge) => { if (cells.length < least && !edge) fill.push(...cells); });
  for (const k of fill) m[k] = 1;
  const drop = []; patches(m, w, h, true, cells => { if (cells.length < least) drop.push(...cells); });
  for (const k of drop) m[k] = 0;
  const ha = n => Math.round(n * cell_m * cell_m / 1e4 * 10) / 10; let a = 0, b = 0, d = 0, f = 0;
  for (let k = 0; k < m.length; k++) { a += tall[k]; b += m[k]; if (tall[k] && !m[k]) d++; if (m[k] && !tall[k]) f++; }
  return { mask: m, z: Float64Array.from(z, v => Math.max(v, NOT_TREE_M)), facts: { smoothed_ha: ha(a), printed_ha: ha(b), dropped_ha: ha(d), gaps_filled_ha: ha(f) } };
}

export function woodlandText(facts, years, pct) {
  const src = pct >= 100 ? 'MODELLED (Meta/WRI)' : `from LiDAR surveyed ${years.map(y => y.replace('-', '–')).join(', ')}${pct ? `, ${pct}% MODELLED (Meta/WRI)` : ''}`;
  return `Woodland: ${facts.printed_ha} ha of tree canopy at its average height, ${src}; ${facts.dropped_ha} ha too small to print is left out`;
}
