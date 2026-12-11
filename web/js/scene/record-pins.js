// New York record pins on the model (record-pins-math.js): a thin stem and a
// head whose shape is the evidence class and whose colour is the source, one
// group per layer so each can be switched on its own; DEC remediation site
// boundaries as dashed outlines draped on the terrain. Pins beyond the model
// stand on the slab edge on their bearing. A hover or click on a head opens
// a card (recordCard). Screen only: kept out of the ink pass and never printed.
import * as THREE from 'three';
import { heightSampler } from './props-math.js';
import { PIN, pinPosition, spreadEdge } from './pollution-pins-math.js';
import { SHAPES, recordCard, remediationBoundaries } from './record-pins-math.js';
import { envColour, isEnv } from './env-quality-math.js';

export function createRecordPins({ layers, bundle, grid, heights, ink = '#221d18' }) {
  if (!layers.length) return null;
  const mmPerM = grid.mmPerM, zAt = heightSampler(grid, heights);
  const group = new THREE.Group(); group.name = 'record-pins';
  const stemMat = new THREE.MeshBasicMaterial({ color: ink, fog: false });
  const stemGeo = new THREE.CylinderGeometry(PIN.stem, PIN.stem, 1, 6); stemGeo.rotateX(Math.PI / 2); stemGeo.translate(0, 0, 0.5);
  const heads = [], mats = [], sub = {};

  const made = new Map();
  function headMat(shape, colour, letter = '') {
    const key = `${shape} ${colour} ${letter}`;
    if (made.has(key)) return made.get(key);
    const cv = document.createElement('canvas'); cv.width = cv.height = 64;
    const c = cv.getContext('2d');
    c.beginPath();
    if (shape === 'circle') c.arc(32, 32, 26, 0, Math.PI * 2);
    else if (shape === 'diamond') { c.moveTo(32, 3); c.lineTo(61, 32); c.lineTo(32, 61); c.lineTo(3, 32); c.closePath(); }
    else c.rect(8, 8, 48, 48);
    c.fillStyle = colour; c.fill(); c.lineWidth = 5; c.strokeStyle = ink; c.stroke();
    if (letter) { c.fillStyle = '#fff'; c.font = '700 40px Inter, Helvetica, Arial, sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(letter, 32, 34); }
    const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace;
    const m = new THREE.SpriteMaterial({ map: t, depthTest: true, fog: false });
    mats.push(m); made.set(key, m);
    return m;
  }

  // Every pin's position, edge pins spread along the slab edge together.
  const all = layers.flatMap(L => L.records.map(r => ({ layer: L, record: r })));
  const pos = spreadEdge(all.map(p => pinPosition(p.record, grid.Wmm, grid.Hmm, mmPerM)), grid.Wmm, grid.Hmm);
  for (const L of layers) {
    const g = new THREE.Group(); g.name = `records-${L.id}`; g.visible = false;
    sub[L.id] = g; group.add(g);
    L._mat = headMat(SHAPES[L.evidence], L.colour);
  }
  // environmental quality pins of one group on the same spot stand one above the other
  const spot = new Map();
  all.forEach((p, i) => {
    const env = isEnv(p.layer), { x, y } = pos[i], g = sub[p.layer.id];
    const at = `${p.layer.id} ${Math.round(x)} ${Math.round(y)}`, up = env ? spot.get(at) || 0 : 0;
    if (env) spot.set(at, up + 1);
    const z0 = zAt(x, y), h = p.layer.heightMm + up * PIN.head * 2;
    if (p.layer.dashed) {
      for (let z = 0; z < h; z += 2) { const m = new THREE.Mesh(stemGeo, stemMat); m.position.set(x, y, z0 + z); m.scale.z = Math.min(1.2, h - z); g.add(m); }
    } else { const m = new THREE.Mesh(stemGeo, stemMat); m.position.set(x, y, z0); m.scale.z = h; g.add(m); }
    const hd = new THREE.Sprite(env ? headMat('square', envColour(p.layer, p.record), p.layer.kinds[p.record.kind].letter) : p.layer._mat), r = PIN.head * 0.9;
    hd.scale.set(2 * r, 2 * r, 1); hd.position.set(x, y, z0 + h + r * 0.6); hd.renderOrder = 8;
    hd.userData.pin = p; g.add(hd); heads.push(hd);
  });

  // DEC remediation site boundaries: a dashed ribbon (0.45 mm wide, 1.2 mm
  // dashes) draped 0.3 mm over the terrain; GL lines are one pixel wide.
  const rem = sub.remediation;
  let lineMat = null;
  if (rem) {
    const DASH = 1.2, GAP = 0.8, HALF = 0.225, LIFT = 0.3, pos = [];
    const quad = (x0, y0, x1, y1) => {
      const L = Math.hypot(x1 - x0, y1 - y0); if (L < 1e-6) return;
      const nx = -(y1 - y0) / L * HALF, ny = (x1 - x0) / L * HALF;
      const z0 = zAt(x0, y0) + LIFT, z1 = zAt(x1, y1) + LIFT;
      const a = [x0 + nx, y0 + ny, z0], b = [x0 - nx, y0 - ny, z0], c = [x1 - nx, y1 - ny, z1], d = [x1 + nx, y1 + ny, z1];
      pos.push(...a, ...b, ...c, ...a, ...c, ...d);
    };
    for (const bd of remediationBoundaries(bundle)) {
      for (const ring of bd.rings) {
        let carry = 0;                                  // distance into the current dash period
        for (let k = 0; k < ring.length; k += 2) {
          const j = (k + 2) % ring.length;
          const x0 = ring[k] * mmPerM, y0 = ring[k + 1] * mmPerM, x1 = ring[j] * mmPerM, y1 = ring[j + 1] * mmPerM;
          const L = Math.hypot(x1 - x0, y1 - y0);
          let t = 0;
          while (t < L) {
            const inDash = carry < DASH, left = inDash ? DASH - carry : DASH + GAP - carry, step = Math.min(left, L - t);
            if (inDash) quad(x0 + (x1 - x0) * t / L, y0 + (y1 - y0) * t / L, x0 + (x1 - x0) * (t + step) / L, y0 + (y1 - y0) * (t + step) / L);
            t += step; carry = (carry + step) % (DASH + GAP);
          }
        }
      }
    }
    if (pos.length) {
      const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      lineMat = new THREE.MeshBasicMaterial({ color: '#D55E00', side: THREE.DoubleSide, fog: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
      const m = new THREE.Mesh(geo, lineMat); m.renderOrder = 7; rem.add(m);
    }
  }

  // Environmental quality lines and areas: painted on one sheet per group,
  // draped a little above the terrain.
  const sheets = [];
  for (const L of layers.filter(isEnv)) {
    const drawn = L.records.filter(r => r.lines || r.area);
    if (!drawn.length) continue;
    const W = grid.Wmm, H = grid.Hmm, cv = document.createElement('canvas');
    cv.width = 2048; cv.height = Math.max(2, Math.round(2048 * H / W));
    const c = cv.getContext('2d'), px = 2048 / W;
    const trace = (flat, close) => { for (let k = 0; k < flat.length; k += 2) c[k ? 'lineTo' : 'moveTo'](flat[k] * mmPerM * px, (H - flat[k + 1] * mmPerM) * px); if (close) c.closePath(); };
    c.lineJoin = c.lineCap = 'round';
    for (const r of [...drawn].sort((a, b) => !!a.lines - !!b.lines)) {          // areas under lines
      c.strokeStyle = c.fillStyle = envColour(L, r);
      c.beginPath();
      if (r.area) {
        for (const poly of r.area) for (const ring of poly) trace(ring, true);
        c.globalAlpha = 0.22; c.fill('evenodd'); c.globalAlpha = 1; c.lineWidth = 0.5 * px; c.stroke();
      } else { for (const ln of r.lines) trace(ln, false); c.lineWidth = 0.9 * px; c.stroke(); }
    }
    const nx = Math.min(grid.nx, 480), ny = Math.min(grid.ny, 480);
    const geo = new THREE.PlaneGeometry(W, H, nx - 1, ny - 1), at = geo.attributes.position;
    for (let k = 0; k < at.count; k++) {
      const x = at.getX(k) + W / 2, y = at.getY(k) + H / 2;
      at.setXYZ(k, x, y, zAt(x, y) + 0.35);
    }
    const map = new THREE.CanvasTexture(cv); map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 4;
    const mat = new THREE.MeshBasicMaterial({ map, transparent: true, depthWrite: false, side: THREE.DoubleSide, fog: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
    const m = new THREE.Mesh(geo, mat); m.renderOrder = 6; m.name = `records-${L.id}-sheet`;
    sub[L.id].add(m); sheets.push(mat);
  }

  const byId = Object.fromEntries(layers.map(L => [L.id, L]));
  function setLayer(id, on) { if (sub[id]) sub[id].visible = !!on; }
  const shown = () => new Set(Object.keys(sub).filter(id => sub[id].visible));
  function pick(raycaster) {
    const vis = heads.filter(h => h.parent.visible);
    const hit = vis.length ? raycaster.intersectObjects(vis, false)[0] : null;
    return hit ? hit.object.userData.pin : null;
  }
  const card = p => recordCard(byId[p.layer.id], p.record);
  function dispose() {
    group.traverse(o => { if (o.geometry && o.geometry !== stemGeo) o.geometry.dispose(); });
    stemGeo.dispose(); stemMat.dispose(); lineMat?.dispose();
    for (const m of [...mats, ...sheets]) { m.map.dispose(); m.dispose(); }
    group.removeFromParent();
  }
  return { group, setLayer, shown, pick, card, dispose, counts: Object.fromEntries(layers.map(L => [L.id, L.records.length])) };
}
