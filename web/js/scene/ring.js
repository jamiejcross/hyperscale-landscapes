// The detail ring (screen only; docs/claude-code-prompt-detail-ring-wide.md,
// stage 2): survey LiDAR and the full map round the model, on the bundle's
// `detail` section, painted by the model's own drape painters in each look.
//
// CONTEXT, not the model: never printed, never in a print file. The ring uses
// the model's own edge vertices, so there is no seam; an ink line marks the
// printed extent; and its colours are softened (RING_SOFTEN) so that the
// model still reads as the object.
import * as THREE from 'three';
import { M_PER_DEG_LAT } from '../geo.js';
import { parseOSM } from '../data/overpass.js';
import { seaFromCoastlines } from '../geom/model.js';
import { contourInterval, reliefCanvas } from './contours.js';
import { paintCarto, paintWater, seaCanvas } from './carto.js';
import { paintOverlays } from './overlays.js';
import { brushStrokes, paintBrushwork } from './palettes.js';
import { hexRGB } from './apron-math.js';
import { bandMesh, boxed, decodeElements, groupByTile, grow, ringRect, ringSampler, ringSoften, ringVectors, RING_SOFTEN, scaleRect, tilePlan, tileVectors, within } from './ring-math.js';

export const RING_FULL_M = 800;       // the model's own texture resolution and 4 m land to here
const HALF_M = 1500, STEPS_M = [4, 8, 16];      // land spacing to 800 m, to 1,500 m and beyond (the mesh; the data stay 4 m and 8 m)
const GUTTER_M = 24;                  // painted past each tile's edge, more than one land step
const BORDER_MM = 0.4, INK_ID = 0;

// detail: bundle.detail; grid, relief, seed, landcover(grid, features, widthPx): as the model's;
// modelM(x, y): the model's height in metres; modelOSM: parseOSM of the model (for the coast).
export function createRing({ detail, bbox, grid, relief, seed, landcover, modelM, modelRange, modelOSM, edgeZ, maxTexture = 4096, ramp }) {
  const t0 = performance.now(), { Wmm, Hmm, mmPerM } = grid;
  const mlon = M_PER_DEG_LAT * Math.cos((bbox.min_lat + bbox.max_lat) / 2 * Math.PI / 180);        // (geo.js makeProjection)
  const toMm = (lon, lat) => [(lon - bbox.min_lon) * mlon * mmPerM, (lat - bbox.min_lat) * M_PER_DEG_LAT * mmPerM];
  const osm = parseOSM({ elements: decodeElements(detail.osm.elements) });
  const V = boxed(ringVectors(osm, toMm, mmPerM));
  const parseMs = performance.now() - t0;
  const rectM = ringRect(detail), rect = scaleRect(rectM, mmPerM), model = { x0: 0, y0: 0, x1: Wmm, y1: Hmm };
  const lidar = ringSampler(detail, modelM), sea = seaMask();
  const metres = sea ? (x, y) => (sea(x, y) ? 0 : Math.max(0, lidar(x, y))) : (x, y) => Math.max(0, lidar(x, y));
  const kz = relief.zExag * mmPerM;
  const zAt = (x, y) => Math.max(0.3, relief.base + (metres(x / mmPerM, y / mmPerM) - relief.minM) * kz);
  const decodeMs = performance.now() - t0;

  // The sea from the coastline, as the model's; null where none is mapped (then height 0 is the sea).
  function seaMask() {
    const coast = [...osm.coastlines, ...(modelOSM?.coastlines || [])];
    if (!coast.length) return null;
    const w = rectM.x1 - rectM.x0, h = rectM.y1 - rectM.y0, cx = Math.round(w / 8), cy = Math.round(h / 8), nx = cx + 1, ny = cy + 1, dx = w / cx, dy = h / cy;
    const e = new Float32Array(nx * ny);
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) e[j * nx + i] = lidar(rectM.x0 + i * dx, rectM.y1 - j * dy);
    const g = { cx, cy, nx, ny, dx, dy, Wmm: w, Hmm: h, mm: (lon, lat) => { const [x, y] = toMm(lon, lat); return [x / mmPerM - rectM.x0, y / mmPerM - rectM.y0]; } };
    const m = seaFromCoastlines(g, coast, { e });
    return m && ((x, y) => { const i = Math.floor((x - rectM.x0) / dx), j = Math.floor((rectM.y1 - y) / dy); return i >= 0 && j >= 0 && i < cx && j < cy && m[j * cx + i] === 1; });
  }

  // ---- the land: bands of wider spacing with distance, sharing their edge vertices ----
  const xs = Array.from({ length: grid.nx }, (_, i) => Math.min(Wmm, i * grid.dx)), ys = Array.from({ length: grid.ny }, (_, j) => Math.max(0, Hmm - (grid.ny - 1 - j) * grid.dy));
  xs[xs.length - 1] = Wmm; ys[0] = 0; ys[ys.length - 1] = Hmm;
  const nearRect = within(grow(model, RING_FULL_M * mmPerM), rect), bands = [];
  let edge = { xs, ys, z: edgeZ };
  [nearRect, within(grow(model, HALF_M * mmPerM), rect), rect].forEach((outer, i) => {
    if (outer.x0 > edge.xs[0] - 0.05) return;               // the ring ends inside the last band
    const b = bandMesh({ outer, inner: edge, z: zAt, step: STEPS_M[i] * mmPerM });
    bands.push(b); edge = b.edge;
  });
  const root = new THREE.Group(); root.name = 'detail-ring';
  const meshes = bands.map((b, i) => {
    const g = new THREE.BufferGeometry(), uv = new Float32Array(b.positions.length / 3 * 2);
    for (let k = 0, j = 0; j < uv.length; k += 3, j += 2) { uv[j] = b.positions[k]; uv[j + 1] = b.positions[k + 1]; }      // mm; each tile's texture maps its own part
    g.setAttribute('position', new THREE.BufferAttribute(b.positions, 3)); g.setAttribute('normal', new THREE.BufferAttribute(b.normals, 3)); g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
    const m = new THREE.Mesh(g, []); m.name = `detail-ring-${i}`; m.userData = { inkId: INK_ID, context: true }; m.castShadow = m.receiveShadow = false;
    root.add(m); return m;
  });

  // ---- the ink line round the printed extent: a flat ribbon on the shared edge ----
  const loop = [...xs.map(x => [x, 0]), ...ys.slice(1).map(y => [Wmm, y]), ...xs.slice(0, -1).reverse().map(x => [x, Hmm]), ...ys.slice(1, -1).reverse().map(y => [0, y])];
  const bg = new THREE.BufferGeometry(), bp = new Float32Array(loop.length * 6), bi = [];
  const layBorder = fn => loop.forEach(([x, y], i) => {
    const ox = x <= 0 ? -1 : x >= Wmm ? 1 : 0, oy = y <= 0 ? -1 : y >= Hmm ? 1 : 0, h = fn(x, y) + 0.12;
    bp.set([x, y, h, x + ox * BORDER_MM, y + oy * BORDER_MM, Math.max(h, zAt(x + ox * BORDER_MM, y + oy * BORDER_MM) + 0.12)], 6 * i);
  });
  layBorder(edgeZ);
  for (let i = 0; i < loop.length; i++) { const a = 2 * i, b = 2 * ((i + 1) % loop.length); bi.push(a, a + 1, b + 1, a, b + 1, b); }
  bg.setAttribute('position', new THREE.BufferAttribute(bp, 3)); bg.setIndex(bi);
  const border = new THREE.Mesh(bg, new THREE.MeshBasicMaterial({ color: '#221d18', side: THREE.DoubleSide, fog: false, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 }));
  border.name = 'detail-ring-border'; border.userData = { inkId: INK_ID, context: true }; border.renderOrder = 2; root.add(border);
  function setEdge(fn) {              // the displayed edge changed (Anthropogenic's smoothed land, filled water)
    const a = meshes[0].geometry.attributes.position;
    for (const i of bands[0].inner) a.setZ(i, fn(a.getX(i), a.getY(i)));
    a.needsUpdate = true; layBorder(fn); bg.attributes.position.needsUpdate = true;
  }

  // ---- the drape: the model's painters, tile by tile, in the model drape's own pixel frame ----
  let tiles = [], plan = null, key = null, job = 0, ready = Promise.resolve(), fresh = true;
  const interval = contourInterval(modelRange);
  function framed(canvas, w, h, K) {         // a canvas that says it is w x h mm at K px per mm, whatever its real size
    const g = canvas.getContext('2d'), fake = { width: w * K, height: h * K }, bound = new Map();
    g.setTransform(canvas.width / fake.width, 0, 0, canvas.height / fake.height, 0, 0);
    const ctx = new Proxy(g, {
      get: (t, p) => { if (p === 'canvas') return fake; const v = t[p]; if (typeof v !== 'function') return v; if (!bound.has(p)) bound.set(p, v.bind(t)); return bound.get(p); },
      set: (t, p, v) => { t[p] = v; return true; } });
    fake.getContext = () => ctx;
    return { ctx, fake };
  }
  function paintTile(t, i, { P, C, drapeW, show, bgHex, brushwork, relief: shade, crowns, contours, recolour, soften, under, over }) {
    const r = grow(t, GUTTER_M * mmPerM), w = r.x1 - r.x0, h = r.y1 - r.y0, K = drapeW / Wmm, scale = t.pxPerMm / K, wM = w / mmPerM, hM = h / mmPerM;
    const canvas = t.canvas; canvas.width = Math.round(w * t.pxPerMm); canvas.height = Math.round(h * t.pxPerMm);
    const { ctx: g, fake } = framed(canvas, w, h, K), v = tileVectors(V, r, 12 * mmPerM + 0.5), local = (x, y) => metres(r.x0 / mmPerM + x, r.y0 / mmPerM + y);
    const at = { Wmm: w, Hmm: h, mm: (lon, lat) => { const [x, y] = toMm(lon, lat); return [x - r.x0, y - r.y0]; } };
    const base = recolour(landcover(at, osm.features, Math.max(8, Math.round(2048 / Wmm * w * scale)))), S = seed + i + 1;
    const lineWork = Math.max(8, Math.round((C ? C.reliefPx : 2048) / Wmm * w * scale));
    const water = show.water !== false ? seaCanvas(local, wM, hM, C ? C.water : P.water, 0.25) : null;
    if (C) {
      paintCarto(fake, { base, baseKind: 'landcover', landBase: P.landBase, relief: shade ? reliefCanvas(local, wM, hM, lineWork, hM / wM, { interval }).canvas : null, sea: water, vectors: v, Wmm: w, Hmm: h, mmPerM,
        underWater: under ? q => under.paint(q, r, K) : null, C: { ...C, drapePx: K * w }, ink: P.ink, trees: null, seed: S, show: { ...show, brushwork, relief: shade, crowns } });
    } else {
      g.imageSmoothingQuality = 'high'; g.drawImage(base, 0, 0, fake.width, fake.height);
      if (P.brushwork && brushwork) paintBrushwork(g, brushStrokes(fake.width, fake.height, S));
      if (contours) { g.save(); g.globalCompositeOperation = 'multiply'; g.globalAlpha = 0.55; g.drawImage(reliefCanvas(local, wM, hM, lineWork, hM / wM, { shade: false, interval }).canvas, 0, 0, fake.width, fake.height); g.restore(); }
      under?.paint(g, r, K);                  // a site layer that reaches past the model, as on the model's own drape
      if (show.water !== false) paintWater(g, { vectors: v, sea: water, Wmm: w, mmPerM, colour: P.water, riverM: show.riverM, streamM: show.streamM });
      if (show.buildings !== false || show.receptors !== false) for (const f of v.footprints) {          // in plan: the ring has no 3D buildings
        if (show[f.r ? 'receptors' : 'buildings'] === false) continue;
        g.fillStyle = f.r ? P.layers.receptors : P.layers.buildings; g.beginPath();
        for (const q of f.rings) { for (let k = 0; k < q.length; k += 2) (k ? g.lineTo : g.moveTo)(q[k] * K, (h - q[k + 1]) * K); g.closePath(); }
        g.fill('evenodd');
      }
      // (widths follow the model's drape: paintOverlays scales them by the width it is told)
      const m = framed(canvas, Wmm, Hmm, K).ctx; m.setTransform(canvas.width / fake.width, 0, 0, canvas.height / fake.height, 0, (h - Hmm) * K * canvas.height / fake.height);
      paintOverlays(m, v, { Wmm, Hmm, residueColour: P.layers.residues, colours: P.overlays, show: { roads: show.roads !== false, rail: show.rail !== false, power: show.power !== false, residues: show.residues !== false } });
    }
    softenTile(canvas, r, bgHex, soften);
    over?.paint(framed(canvas, w, h, K).ctx, r, K);            // a site layer's boundaries, in full strength
    const x = t.tex; x.repeat.set(1 / w, 1 / h); x.offset.set(-r.x0 / w, -r.y0 / h); x.needsUpdate = true;
  }
  function softenTile(canvas, r, bgHex, S) {
    const W = 160, H = Math.max(8, Math.round(W * (r.y1 - r.y0) / (r.x1 - r.x0))), g = canvas.getContext('2d'), [R, G, B] = hexRGB(bgHex);
    const mask = pick => {
      const c = document.createElement('canvas'); c.width = W; c.height = H; const q = c.getContext('2d'), im = q.createImageData(W, H);
      for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) {
        const x = r.x0 + (i + 0.5) / W * (r.x1 - r.x0), y = r.y1 - (j + 0.5) / H * (r.y1 - r.y0), d = Math.hypot(Math.max(0, -x, x - Wmm), Math.max(0, -y, y - Hmm)) / mmPerM;
        im.data.set([R, G, B, Math.round(255 * ringSoften(d, detail.pad_m, S)[pick])], 4 * (j * W + i));
      }
      if (pick === 'desat') for (let k = 0; k < im.data.length; k += 4) im.data[k] = im.data[k + 1] = im.data[k + 2] = 128;
      q.putImageData(im, 0, 0); return c;
    };
    g.setTransform(1, 0, 0, 1, 0, 0); g.imageSmoothingQuality = 'high';
    g.globalCompositeOperation = 'saturation'; g.drawImage(mask('desat'), 0, 0, canvas.width, canvas.height);
    g.globalCompositeOperation = 'source-over'; g.drawImage(mask('blend'), 0, 0, canvas.width, canvas.height);
  }

  function layTiles(drapeW, C, anisotropy) {
    const next = tilePlan({ model, ring: rect, nearMm: RING_FULL_M * mmPerM, pxPerMm: drapeW / Wmm, maxPx: Math.min(8192, maxTexture) - 128 });
    const lit = !C;
    if (plan && plan.sig === `${drapeW}|${lit}`) return;
    clearTiles();
    plan = next; plan.sig = `${drapeW}|${lit}`;
    tiles = plan.tiles.map(t => {
      const canvas = document.createElement('canvas'); canvas.width = canvas.height = 8;
      const tex = new THREE.CanvasTexture(canvas); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = anisotropy;
      return { ...t, canvas, tex, mat: lit ? new THREE.MeshToonMaterial({ map: tex, gradientMap: ramp?.() }) : new THREE.MeshBasicMaterial({ map: tex }) };
    });
    meshes.forEach((m, i) => {
      const s = groupByTile(bands[i], tiles);
      m.geometry.setIndex(new THREE.BufferAttribute(s.indices, 1)); m.geometry.clearGroups();
      for (const q of s.groups) m.geometry.addGroup(q.start, q.count, q.tile);
      m.material = tiles.map(t => t.mat); m.geometry.computeBoundingSphere();
    });
  }
  function clearTiles() { for (const t of tiles) { t.tex.dispose(); t.mat.dispose(); t.canvas.width = t.canvas.height = 1; } tiles = []; plan = null; key = null; fresh = true; }

  // Paint for a look. Nothing is repainted unless what it shows has changed;
  // the page is let through between tiles. The first painting is shown whole.
  function setLook(o, onDone = () => {}) {
    const k = JSON.stringify([o.look, o.drapeW, !!o.C, o.show, o.bgHex, o.brushwork, o.relief, o.crowns, o.contours, o.soften || null, o.under?.key || null, o.over?.key || null]);
    border.material.color.set(o.P.ink);
    if (k === key) return ready;
    fresh = fresh || !plan || plan.sig !== `${o.drapeW}|${!o.C}`;
    layTiles(o.drapeW, o.C, o.anisotropy); key = k;
    if (fresh) root.visible = false;            // new, empty tiles: hidden until painted
    const mine = ++job, start = performance.now();
    ready = (async () => {
      let worst = 0;
      for (let i = 0; i < tiles.length; i++) {
        await new Promise(r => setTimeout(r));
        if (mine !== job) return;
        const a = performance.now(); paintTile(tiles[i], i, { ...o, soften: o.soften || RING_SOFTEN }); worst = Math.max(worst, performance.now() - a);
      }
      fresh = false; stats.paintMs = Math.round(performance.now() - start); stats.longestTileMs = Math.round(worst);
      stats.textures = tiles.map(t => [t.canvas.width, t.canvas.height]); stats.textureMB = Math.round(plan.bytes / 1e6);
      stats.textureScale = [plan.nearScale, plan.farScale].map(v => +v.toFixed(2));
      onDone();
    })();
    return ready;
  }
  function setVisible(on) { root.visible = !!on; }
  function dispose() { job++; clearTiles(); for (const m of meshes) m.geometry.dispose(); bg.dispose(); border.material.dispose(); root.removeFromParent(); }
  const E = detail.elevation, stats = { triangles: bands.reduce((s, b) => s + b.indices.length / 3, 0), vertices: bands.reduce((s, b) => s + b.positions.length / 3, 0), bands: bands.length,
    features: detail.osm.elements.length, parseMs: Math.round(parseMs), decodeMs: Math.round(decodeMs), buildMs: Math.round(performance.now() - t0) };
  return { root, border, rect, edge, zAt, toMm, setLook, setEdge, setVisible, dispose, stats, get ready() { return ready; }, get painted() { return !!plan && !fresh; }, pad_m: detail.pad_m, source: E.source, attribution: E.attribution, osmAttribution: detail.osm.attribution };
}
