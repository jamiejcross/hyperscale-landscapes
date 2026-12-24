// The LiDAR surface drawn on its own: the "LiDAR" surface, and the "Visual screening" view with the visibility map
// over it; and, on the ordinary terrain, the part of a 10 km visibility map that lies past the detail ring.
// Its own geometry and pictures (pipeline lidar_surface.py). Screen only: never printed.
import * as THREE from 'three';
import { decodeLevel, levelHeight, levelMesh, levelRect, thinLevels } from './lidar-math.js';

const INK_ID = 0;

// doc: the unzipped <site>.lidar.json.gz; image(file): a loaded picture; grid, relief: the model's.
export async function createLidarSurface({ doc, image, grid, relief, maxTexture = 4096, light = false }) {
  const { mmPerM } = grid, kz = relief.zExag * mmPerM;
  const place = (x, y, z) => [x * mmPerM, y * mmPerM, Math.max(0.3, relief.base + (z - relief.minM) * kz)];
  const all = doc.levels.map(v => ({ v, z: decodeLevel(v, doc.gap_dm) })), levels = light ? thinLevels(all) : all, rects = levels.map(l => levelRect(l.v));
  const shades = { near: await image(doc.shade.near.file), wide: await image(doc.shade.wide.file) }, screens = {};
  const root = new THREE.Group(); root.name = 'lidar-surface'; root.visible = false;
  const parts = {}, canvases = {};
  let lo = Infinity, hi = -Infinity; for (const { z } of levels) for (const h of z) { if (h < lo) lo = h; if (h > hi) hi = h; }

  // One picture for the model (2 m shading) and one for everything round it (5 m).
  function picture(which) {
    if (canvases[which]) return canvases[which];
    const img = shades[which], max = Math.min(maxTexture, light ? 2048 : which === 'near' ? 3200 : 4096), k = Math.min(which === 'near' ? 2 : 1, max / Math.max(img.width, img.height));
    const canvas = document.createElement('canvas'); canvas.width = Math.round(img.width * k); canvas.height = Math.round(img.height * k);
    const tex = new THREE.CanvasTexture(canvas); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
    return canvases[which] = { canvas, tex, key: null, mat: new THREE.MeshBasicMaterial({ map: tex, fog: false, side: THREE.DoubleSide }) };
  }
  // kind: 'screened', 'bare' or null; alone: the map's colours are shaded by the relief, as on the map sheets;
  // otherwise it is laid over land in the look's own colour, as the layer is on the model and the ring.
  function paint(which, { kind, opacity, tint }) {
    const p = picture(which), key = JSON.stringify([kind, opacity, tint, !!screens[kind]]);
    if (p.key === key) return;
    p.key = key;
    const g = p.canvas.getContext('2d'), { width: W, height: H } = p.canvas, app = doc.shade[which].app, s = screens[kind];
    g.globalAlpha = 1; g.globalCompositeOperation = 'source-over'; g.imageSmoothingEnabled = true;
    if (tint) { g.fillStyle = '#fff'; g.fillRect(0, 0, W, H); g.globalAlpha = 0.5; }      // the land round it is not relief-shaded this strongly
    g.drawImage(shades[which], 0, 0, W, H); g.globalAlpha = 1;
    if (tint) { g.globalCompositeOperation = 'multiply'; g.fillStyle = tint; g.fillRect(0, 0, W, H); }
    if (s) {
      const [x0, y0, x1, y1] = doc.screen[kind].app, X = x => (x - app[0]) / (app[2] - app[0]) * W, Y = y => (app[3] - y) / (app[3] - app[1]) * H;
      g.globalCompositeOperation = tint ? 'source-over' : 'multiply'; g.globalAlpha = opacity; g.imageSmoothingEnabled = false;
      g.drawImage(s, X(x0), Y(y1), X(x1) - X(x0), Y(y0) - Y(y1));
    }
    g.globalAlpha = 1; g.globalCompositeOperation = 'source-over'; p.tex.needsUpdate = true;
  }
  function part(i) {
    if (parts[i]) return parts[i];
    const which = i === 0 ? 'near' : 'wide', m = levelMesh(levels[i].v, levels[i].z, { hole: i ? rects[i - 1] : null, app: doc.shade[which].app, place });
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(m.positions, 3)); g.setAttribute('uv', new THREE.BufferAttribute(m.uvs, 2)); g.setIndex(new THREE.BufferAttribute(m.indices, 1));
    const mesh = new THREE.Mesh(g, picture(which).mat); mesh.name = `lidar-${i}`; mesh.userData = { inkId: INK_ID, context: true, which };
    root.add(mesh);
    return parts[i] = mesh;
  }
  async function loadScreen(kind) { if (kind && doc.screen?.[kind] && !screens[kind]) screens[kind] = await image(doc.screen[kind].file); }
  // from: the first level drawn (0: all of it; 1: round the model; 2: past the detail ring).
  function show({ from = 0, kind = null, opacity = 1, tint = null }) {
    levels.forEach((_, i) => { if (i >= from) { const m = part(i); m.visible = true; paint(m.userData.which, { kind, opacity, tint }); } else if (parts[i]) parts[i].visible = false; });
    root.visible = true;
  }
  const R = rects.at(-1);
  return { root, doc, show, loadScreen, hide() { root.visible = false; }, wide: doc.circle && levels.length > 2,
    zAt: (x, y) => { const h = levelHeight(levels, x / mmPerM, y / mmPerM); return Number.isFinite(h) ? place(0, 0, h)[2] : 0; },
    box: () => new THREE.Box3(new THREE.Vector3(...place(R.x0, R.y0, lo)), new THREE.Vector3(...place(R.x1, R.y1, hi))),
    get stats() { return { triangles: root.children.filter(m => m.visible).reduce((n, m) => n + m.geometry.index.count / 3, 0) }; },
    dispose() { for (const m of Object.values(parts)) m.geometry.dispose(); for (const p of Object.values(canvases)) { p.tex.dispose(); p.mat.dispose(); p.canvas.width = p.canvas.height = 1; } root.removeFromParent(); } };
}
