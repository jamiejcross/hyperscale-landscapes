// Buildings and trees in 3D across the detail ring (trial; screen only, never
// printed). Built from a file of its own after the ring is on screen, a piece
// at a time so that the page stays responsive. The buildings are the model's
// own kind of block at heights measured by LiDAR; the trees are simpler than
// the model's, and fewer with distance (pipeline ring3d.py). Colours are
// softened with distance as the ring's land is. No shadows are cast. A file
// with every tree (computers only) gets the model's own tree shapes, trunks
// and all, up to NEAR_M; its estimated trees are always the simple crowns.
import * as THREE from 'three';
import { hexRGB } from './apron-math.js';
import { PALETTES } from './palettes.js';
import { rng } from './props-math.js';
import { ARCHETYPES, partColour } from './props.js';
import { ringSoften, RING_SOFTEN } from './ring-math.js';
import { bySquare, ringBlocks, ringFootprints, ringTrees, softened } from './ring3d-math.js';

const SQUARE_M = 1500, NEAR_M = 800, BATCH = 600;
const LAYERS = { buildings: 0, receptors: 1 };

// Unit trees (base at 0, height 1, z up): a crown and no trunk, 20 faces or
// fewer (the model's have 60 to 150). unitR: the crown's radius.
const CROWN = {
  broadleaf: { unitR: 0.40, near: () => new THREE.IcosahedronGeometry(0.4, 0).scale(1, 1, 0.78).translate(0, 0, 0.66) },
  birch: { unitR: 0.20, near: () => new THREE.IcosahedronGeometry(0.2, 0).scale(1, 1, 1.6).translate(0, 0, 0.66) },
  scots_pine: { unitR: 0.33, near: () => new THREE.IcosahedronGeometry(0.33, 0).scale(1, 1, 0.5).translate(0, 0, 0.82) },
  spruce: { unitR: 0.20, near: () => cone(0.2, 0.9, 6), far: () => cone(0.2, 0.95, 4) },
  young: { unitR: 0.30, near: () => cone(0.3, 0.9, 6), far: () => cone(0.3, 0.95, 4) },
};
const cone = (r, h, n) => new THREE.ConeGeometry(r, h, n, 1, true).rotateX(Math.PI / 2).translate(0, 0, 1 - h / 2);
const pause = () => new Promise(r => setTimeout(r));

// ring: createRing's; detail: bundle.detail; pack: the ring3d file; toMm(lon, lat) -> model mm; grid, zExag, seed: the model's.
export async function createRing3d({ ring, detail, pack, toMm, grid, zExag = 1, seed = 1, ramp, stop = () => false }) {
  const t0 = performance.now(), { Wmm, Hmm, mmPerM } = grid, root = new THREE.Group(); root.name = 'ring-3d';
  const parts = { buildings: [], receptors: [], trees: [] }, geos = [], off = (x, y) => Math.hypot(Math.max(0, -x, x - Wmm), Math.max(0, -y, y - Hmm)) / mmPerM;
  let longest = 0; const step = async f => { const a = performance.now(), v = f(); longest = Math.max(longest, performance.now() - a); await pause(); return v; };
  const stats = { buildings: 0, trees: 0, triangles: 0, meshes: 0, sources: {} };
  const mat = new THREE.MeshToonMaterial({ vertexColors: true, gradientMap: ramp?.() }), treeMat = new THREE.MeshToonMaterial({ gradientMap: ramp?.() });
  const dispose = () => { for (const g of geos) g.dispose(); for (const m of parts.trees) m.dispose(); mat.dispose(); treeMat.dispose(); root.removeFromParent(); };
  const add = (mesh, kind) => { mesh.userData.context = true; mesh.userData.inkId = 5; mesh.castShadow = mesh.receiveShadow = false; root.add(mesh); parts[kind].push(mesh); stats.meshes++; };

  // ---- buildings ----
  const F = await step(() => ringFootprints(detail.osm.elements, pack, toMm, mmPerM)), size = SQUARE_M * mmPerM;
  for (const [kind, flag] of Object.entries(LAYERS)) {
    const list = F.filter(f => !!f.receptor === !!flag);
    for (const [k, idx] of bySquare(list.length, i => list[i].rings[0][0], size)) {
      if (stop()) { dispose(); return null; }
      const B = await step(() => ringBlocks(idx.map(i => list[i]), ring.zAt, mmPerM));
      if (!B.at.length) continue;
      const g = new THREE.BufferGeometry(); geos.push(g);
      g.setAttribute('position', new THREE.BufferAttribute(B.positions, 3)); g.setAttribute('normal', new THREE.BufferAttribute(B.normals, 3));
      g.setAttribute('color', new THREE.BufferAttribute(new Uint16Array(B.positions.length), 3, true));
      const m = new THREE.Mesh(g, mat); m.name = `ring-${kind}-${k}`; m.userData.blocks = B; g.computeBoundingSphere();
      add(m, kind); stats.triangles += B.positions.length / 9;
      for (const [s, n] of Object.entries(B.sources)) { stats.sources[s] = (stats.sources[s] || 0) + n; stats.buildings += n; }
    }
  }

  // ---- trees ----
  const T = await step(() => ringTrees(pack, Wmm / mmPerM, Hmm / mmPerM));
  if (T) {
    const q = new THREE.Quaternion(), v = new THREE.Vector3(), s = new THREE.Vector3(), m4 = new THREE.Matrix4(), Z = new THREE.Vector3(0, 0, 1), unit = {};
    const shape = (arch, near) => unit[`${arch}|${near}`] ||= (g => { geos.push(g); return g; })((!near && CROWN[arch].far || CROWN[arch].near)());
    const groups = new Map(), estimated = T.sources.indexOf('estimated');
    for (let i = 0; i < T.count; i++) {
      const arch = T.archetypes[T.archetype[i]], near = T.d[i] <= NEAR_M, own = near && !!pack.trees.every && T.source[i] !== estimated; if (!CROWN[arch]) continue;
      const k = `${arch}|${near}|${own}|${Math.floor(T.x[i] / SQUARE_M)},${Math.floor(T.y[i] / SQUARE_M)}`;
      if (!groups.has(k)) groups.set(k, { arch, near, own, idx: [] }); groups.get(k).idx.push(i);
    }
    let since = 0; const full = {};                  // archetype -> the model's own parts
    for (const [k, { arch, near, own, idx }] of groups) {
      if (stop()) { dispose(); return null; }
      const unitR = (own ? ARCHETYPES : CROWN)[arch].unitR;
      const list = own ? full[arch] ||= ARCHETYPES[arch].parts().map(([g, role]) => { geos.push(g); return [g, role]; }) : [[shape(arch, near), 'crown']];
      for (const [g, role] of list) {
      const mesh = new THREE.InstancedMesh(g, treeMat, idx.length), a = performance.now();
      idx.forEach((i, n) => {
        const x = T.x[i] * mmPerM, y = T.y[i] * mmPerM, w = Math.max(1, T.crownR[i]) * mmPerM / unitR;
        mesh.setMatrixAt(n, m4.compose(v.set(x, y, ring.zAt(x, y) - 0.05), q.setFromAxisAngle(Z, rng(seed ^ i)() * Math.PI * 2), s.set(w, w, T.h[i] * mmPerM * zExag)));
      });
      mesh.name = `ring-tree-${k}|${role}`; mesh.userData.trees = { arch, idx, role }; mesh.computeBoundingSphere();
      add(mesh, 'trees'); if (role === 'crown') stats.trees += idx.length; stats.triangles += idx.length * (g.index ? g.index.count : g.attributes.position.count) / 3;
      longest = Math.max(longest, performance.now() - a);
      if ((since += idx.length) > BATCH) { since = 0; await pause(); }
      }
    }
  }

  // ---- colours: the look's own, softened with distance as the ring's land is ----
  let key = null;
  function setLook({ look, bgHex, soften }) {
    const k = JSON.stringify([look, bgHex, soften || null]); if (k === key) return; key = k;
    const P = PALETTES[look] || PALETTES.field, bg = hexRGB(bgHex), S = soften || RING_SOFTEN, soft = d => ringSoften(d, detail.pad_m, S), c = new THREE.Color();
    for (const kind of Object.keys(LAYERS)) for (const m of parts[kind]) {
      const { at, roof } = m.userData.blocks, col = m.geometry.attributes.color, wall = hexRGB(P.layers[kind]), top = kind === 'buildings' ? hexRGB(P.roof) : wall;
      for (const b of at) {
        const f = soft(off(b.x, b.y)), two = [wall, top].map(h => { const [r, g, u] = softened(h, f, bg); c.setRGB(r / 255, g / 255, u / 255, THREE.SRGBColorSpace); return [c.r, c.g, c.b].map(x => Math.round(x * 65535)); });
        for (let i = b.start; i < b.start + b.count; i++) col.array.set(two[roof[i]], 3 * i);
      }
      col.needsUpdate = true;
    }
    for (const m of parts.trees) {
      const { arch, idx, role } = m.userData.trees, base = hexRGB(partColour(P, arch, role));
      idx.forEach((i, n) => { const j = 1 + (rng(seed ^ (i * 31))() - 0.5) * 0.14, [r, g, b] = softened(base.map(u => Math.min(255, u * j)), soft(T.d[i]), bg); m.setColorAt(n, c.setRGB(r / 255, g / 255, b / 255, THREE.SRGBColorSpace)); });
      m.instanceColor.needsUpdate = true;
    }
  }
  function setVisible(kind, on) { for (const m of parts[kind] || []) m.visible = !!on; }
  stats.triangles = Math.round(stats.triangles); stats.buildMs = Math.round(performance.now() - t0); stats.longestMs = Math.round(longest);
  stats.standsFor = pack.trees?.stands_for ?? null; stats.years = pack.survey_years || [];
  const inkHide = [...parts.trees, ...parts.buildings, ...parts.receptors];     // no ink: at this distance the lines would merge into solid black
  return { root, parts, stats, inkHide, setLook, setVisible, dispose };
}
