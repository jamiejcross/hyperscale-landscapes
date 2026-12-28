// Floating labels over the model: a pale box with a title and a note, laid out
// so that none overlap, each with a thread down to its place on the terrain.
// Used by the water supply catchments and the site layers. Kept out of the ink pass.
import * as THREE from 'three';
import { layoutLabels, silhouette } from './pits-math.js';

const FONT = 'DejaVu Sans, Helvetica, Arial, sans-serif';
export const LABEL_PX = 24;                   // label height on screen, CSS px
export const PALE = 'rgba(255,250,236,0.97)';

// items: [{ x, y, z, title, note, colour? }] in print mm (z: the terrain there);
// terrain: the terrain mesh's position array (for the screen silhouette); around: more points [x, y, z] to stand clear of.
// inView: leave out a label whose place is out of view, or that has no room above it (the land fills the view with 3km Detail on).
export function createFloatingLabels({ items, terrain, around = [], inView = false, ink = '#221d18', name = 'labels' }) {
  const group = new THREE.Group(); group.name = name;
  const threadMat = new THREE.LineBasicMaterial({ color: ink, transparent: true, opacity: 0.85, depthTest: true, fog: false });
  const topPts = around.map(p => new THREE.Vector3(...p));
  for (let i = 0; i < terrain.length; i += 3 * 7) topPts.push(new THREE.Vector3(terrain[i], terrain[i + 1], terrain[i + 2]));
  let lastKey = '';
  const labels = items.map(({ x, y, z, title, note, colour }) => {
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture(title, note, colour), depthTest: false, depthWrite: false, sizeAttenuation: false, fog: false }));
    sp.center.set(0.5, 0); sp.renderOrder = 10; sp.userData.aspect = sp.material.map.image.width / sp.material.map.image.height;
    sp.position.set(x, y, z + 10);
    const lg = new THREE.BufferGeometry();
    lg.setAttribute('position', new THREE.BufferAttribute(new Float32Array([x, y, z + 0.05, x, y, z + 10]), 3));
    const lines = new THREE.LineSegments(lg, threadMat); lines.renderOrder = 9;
    group.add(lines, sp);
    return { sp, lines, cx: x, cy: y, cz: z, on: true };
  });

  function texture(title, note, colour) {
    const c0 = document.createElement('canvas').getContext('2d');
    c0.font = `bold 44px ${FONT}`; const w1 = c0.measureText(title).width;
    c0.font = `30px ${FONT}`; const w2 = c0.measureText(note).width;
    const x0 = colour ? 44 : 20;
    const cv = document.createElement('canvas'); cv.width = Math.ceil(Math.max(w1, w2)) + x0 + 20; cv.height = 112;
    const c = cv.getContext('2d');
    c.fillStyle = PALE; c.fillRect(0, 0, cv.width, cv.height);
    if (colour) { c.fillStyle = colour; c.fillRect(0, 0, 26, cv.height); }
    c.strokeStyle = ink; c.lineWidth = 5; c.strokeRect(2.5, 2.5, cv.width - 5, cv.height - 5);
    c.fillStyle = ink; c.font = `bold 44px ${FONT}`; c.fillText(title, x0, 50);
    c.fillStyle = '#5a5248'; c.font = `30px ${FONT}`; c.fillText(note, x0, 92);
    const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.generateMipmaps = true;
    return t;
  }

  // Screen layout for the current camera and canvas (CSS px): as pits.js.
  const v = new THREE.Vector4(), M = new THREE.Matrix4();
  function layout(camera, size, inner) {
    let on = labels.filter(L => L.on);
    if (!group.visible || !on.length) return;
    inner.updateMatrixWorld(true); camera.updateMatrixWorld();
    const key = [...camera.matrixWorld.elements, ...camera.projectionMatrix.elements, ...inner.matrixWorld.elements, size.x, size.y].map(n => n.toFixed(5)).join();
    if (key === lastKey) return;
    lastKey = key;
    const W = size.x, H = size.y;
    M.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).multiply(inner.matrixWorld);
    const scr = (x, y, z) => { v.set(x, y, z, 1).applyMatrix4(M); return [(v.x / v.w + 1) / 2 * W, (1 - v.y / v.w) / 2 * H, v.w]; };
    const silTop = silhouette(topPts.map(p => scr(p.x, p.y, p.z)).filter(q => q[2] > 0), W, H);
    const P11 = camera.projectionMatrix.elements[5], sy = LABEL_PX * 2 / (P11 * H);
    if (inView) on = on.filter(L => { const [x, y, w] = scr(L.cx, L.cy, L.cz), ok = w > 0 && x >= 0 && x <= W && y >= 0 && y <= H; L.sp.visible = L.lines.visible = ok; return ok; });
    const its = on.map(L => ({ ax: scr(L.cx, L.cy, 0)[0], hpx: LABEL_PX, wpx: LABEL_PX * L.sp.userData.aspect }));
    const boxes = layoutLabels(its, silTop, { width: W, pad: 4, sep: 5 });
    on.forEach((L, i) => {
      if (inView) L.sp.visible = L.lines.visible = boxes[i].top >= 0;
      L.sp.scale.set(sy * L.sp.userData.aspect, sy, 1);
      L.sp.center.set(0.5 - boxes[i].shift / its[i].wpx, 0);
      let lo = -50, hi = 2000;
      for (let n = 0; n < 40; n++) { const mid = (lo + hi) / 2, q = scr(L.cx, L.cy, mid); if (q[2] > 0 && q[1] > boxes[i].bottom) lo = mid; else hi = mid; }
      const z = (lo + hi) / 2;
      L.sp.position.z = z;
      const pa = L.lines.geometry.attributes.position; pa.setZ(1, z); pa.needsUpdate = true; L.lines.geometry.computeBoundingSphere();
    });
  }
  function setVisible(on) { group.visible = !!on; lastKey = ''; }
  // Which labels are shown: test(index) -> boolean.
  function filter(test) { labels.forEach((L, i) => { L.on = L.sp.visible = L.lines.visible = !!test(i); }); lastKey = ''; }
  function dispose() {
    for (const L of labels) { L.sp.material.map.dispose(); L.sp.material.dispose(); L.lines.geometry.dispose(); }
    threadMat.dispose(); group.removeFromParent();
  }
  return { group, layout, setVisible, filter, dispose, count: labels.length };
}

// A filled arrowhead just inside the slab edge at canvas (ex, ey), pointing out on `bearing` (SCHEMATIC).
export function edgeArrow(g, ex, ey, bearing, px, { length = 22, colour = '#221d18' } = {}) {
  const r = bearing * Math.PI / 180, dx = Math.sin(r), dy = -Math.cos(r);   // canvas y runs down
  const L = length * px, tipX = ex - dx * 3 * px, tipY = ey - dy * 3 * px;
  const bx = tipX - dx * L, by = tipY - dy * L, nx = -dy * L * 0.42, ny = dx * L * 0.42;
  g.beginPath(); g.moveTo(tipX, tipY); g.lineTo(bx + nx, by + ny); g.lineTo(bx - nx, by - ny); g.closePath();
  g.lineWidth = 3 * px; g.strokeStyle = PALE; g.stroke();
  g.fillStyle = colour; g.fill();
}
