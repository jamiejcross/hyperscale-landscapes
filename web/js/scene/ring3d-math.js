// Buildings and trees in 3D across the detail ring (trial; pipeline ring3d.py):
// pure functions, no Three.js and no DOM, so Node tests can run them.
// CONTEXT, screen only: nothing here reaches a print file.
import { parseOSM } from '../data/overpass.js';
import { decodeTrees } from '../data/props.js';
import { decodeHeights } from '../geom/building-height.js';
import { buildingBlock } from '../geom/model.js';
import { decodeElements } from './ring-math.js';

// The ring's buildings as outlines in model mm, with their measurements. A
// building that crosses the model's edge comes cut back to the part outside.
// elements: detail.osm.elements; pack: the ring3d file; toMm(lon, lat) -> [x, y] in model mm.
export function ringFootprints(elements, pack, toMm, mmPerM) {
  const heights = decodeHeights(pack.buildings), cut = pack.buildings?.cut || {}, out = [], done = new Set();
  const osm = parseOSM({ elements: decodeElements(elements.filter(e => e.tags?.building)) }, { heights });
  for (const b of osm.buildings) {
    const f = { osm: b.osm, part: b.part, tags: b.tags, measured: b.measured, receptor: b.receptor };
    if (!(b.osm in cut)) { out.push({ ...f, rings: b.geometry.coordinates.map(r => r.map(([lon, lat]) => toMm(lon, lat))) }); continue; }
    if (done.has(b.osm)) continue;
    done.add(b.osm);
    for (const p of cut[b.osm]) out.push({ ...f, rings: p.map(r => r.map(([x, y]) => [x * mmPerM, y * mmPerM])) });
  }
  return out;
}

// Every building as a block (geom/model.js buildingBlock, the model's own
// rule), its faces laid out singly so that walls and roofs can have their own
// colour. Returns { positions, normals, roof (1 a roof, 0 a wall), at: [{ start, count, x, y, receptor }] in vertices, sources }.
// The underside, which is in the ground, is left out.
export function ringBlocks(footprints, zAt, mmPerM) {
  const pos = [], nor = [], roof = [], at = [], sources = {}, seen = new Set();
  for (const f of footprints) {
    const { mesh: m, source } = buildingBlock(f, zAt, mmPerM);
    if (!m) continue;
    if (!f.part && !seen.has(f.osm)) { seen.add(f.osm); sources[source] = (sources[source] || 0) + 1; }
    const P = m.positions, I = m.indices, start = pos.length / 3; let x = 0, y = 0;
    for (const p of f.rings[0]) { x += p[0]; y += p[1]; }
    for (let t = 0; t < I.length; t += 3) {
      const [a, b, c] = [3 * I[t], 3 * I[t + 1], 3 * I[t + 2]];
      const ux = P[b] - P[a], uy = P[b + 1] - P[a + 1], uz = P[b + 2] - P[a + 2], vx = P[c] - P[a], vy = P[c + 1] - P[a + 1], vz = P[c + 2] - P[a + 2];
      let nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx; const l = Math.hypot(nx, ny, nz);
      if (!l || nz / l < -0.5) continue;
      nx /= l; ny /= l; nz /= l;
      for (const q of [a, b, c]) { pos.push(P[q], P[q + 1], P[q + 2]); nor.push(nx, ny, nz); roof.push(nz > 0.5 ? 1 : 0); }
    }
    at.push({ start, count: pos.length / 3 - start, x: x / f.rings[0].length, y: y / f.rings[0].length, receptor: !!f.receptor });
  }
  return { positions: new Float32Array(pos), normals: new Float32Array(nor), roof: new Uint8Array(roof), at, sources };
}

// The trees in the model's frame (metres), their distance from its edge with them.
export function ringTrees(pack, Wm, Hm) {
  const T = decodeTrees({ trees: pack.trees });
  if (!T) return null;
  const d = new Float32Array(T.count), { x0_m: x0, y0_m: y0 } = pack.trees;
  for (let i = 0; i < T.count; i++) {
    const x = T.x[i] += x0, y = T.y[i] += y0;
    d[i] = Math.hypot(Math.max(0, -x, x - Wm), Math.max(0, -y, y - Hm));
  }
  return { ...T, d };
}

// Squares of side `size` over the ring, so that what is out of view is not
// drawn: Map of square -> [indices]. xy(i) -> [x, y].
export function bySquare(n, xy, size) {
  const out = new Map();
  for (let i = 0; i < n; i++) { const [x, y] = xy(i), k = `${Math.floor(x / size)},${Math.floor(y / size)}`; if (!out.has(k)) out.set(k, []); out.get(k).push(i); }
  return out;
}

// A colour moved toward its own grey, then toward the background, as the
// ring's painted land is (ring-math.js ringSoften). rgb, bg: 0-255.
export function softened([r, g, b], { desat, blend }, bg) {
  const y = 0.3 * r + 0.59 * g + 0.11 * b;
  return [r, g, b].map((v, i) => { const s = v + (y - v) * desat; return s + (bg[i] - s) * blend; });
}
