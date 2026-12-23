// The eye-level view (eye-level brief, stage 3): the land in metres at true
// scale, seen from a person's eye height, with the proposal as a wireline.
//
// Its own small three.js scene and canvas, laid over the model view while the
// mode is on; the model view and everything it prints from are not touched.
// Fills are drawn by WebGL. Wirelines, hidden lines, ridges and the edge of
// the data are drawn on a second canvas from the same geometry on the CPU
// (eyelevel-math.js), so they keep an exact width and dash in either
// projection and at print resolution.
//
// Panoramas: narrow planar strips (2 degrees; 6 while turning) side by side
// on a cylinder. Across a 2-degree strip the planar and cylindrical pictures
// differ by under 0.01 % of the strip, so nothing is resampled and the picture
// stays as sharp as a single frame, which a reprojected cube map would not.
import * as THREE from 'three';
import { PALETTES, EVIDENCE } from './palettes.js';
import { NEAR_CLEAR_M, siteCentre } from './eyelevel-land.js';
import { CURVATURE, PLANAR, bearingTo, behindBlock, blockTops, curvatureDrop, distanceToPolygons, dotsAlong, hiddenByItems, lineOfSight, pictureAspect, placeCamera, projector, proposalPoints, ridges, visibility } from './eyelevel-math.js';
import { DASH_M, GAP_M } from './datacentre-math.js';
import { GRASS, SECTORS, TREE_TYPES, plant, seeded } from './eyelevel-trees.js';

const rad = d => d * Math.PI / 180;
const NEAR = 0.4, FAR = 40000, CHUNK = 128, STRIP = 2, STRIP_FAST = 6;

// Leaf colours: the look's own tree symbols, then hedges and scrub, then growth under 1 m.
const mixHex = (a, b, t) => `#${[1, 3, 5].map(i => Math.round(parseInt(a.slice(i, i + 2), 16) * (1 - t) + parseInt(b.slice(i, i + 2), 16) * t).toString(16).padStart(2, '0')).join('')}`;
function crownColours(P, pc) {
  if (pc) return ['#1d6f78', '#175a62', '#1b666f', '#24808a', '#1d6f78', '#1a6169', '#113f45'];
  const one = k => { const c = P.props?.[k]?.crown || P.landcover['landuse:forest']; return Array.isArray(c) ? c[0] : c; }, leaf = one('broadleaf'), scrub = mixHex(leaf, P.landcover['natural:scrub'] || leaf, 0.4);
  return [leaf, one('spruce'), one('scots_pine'), one('birch'), leaf, scrub, mixHex(scrub, P.landcover['landuse:grass'] || P.landBase, 0.65)];
}
// What the look gives the land here. Point Cloud keeps its black ground and pale lines.
export function eyePalette(look) {
  const P = PALETTES[look] || PALETTES.guthrie, pc = look === 'pointcloud';
  return { ...P, pc, veg: pc ? '#1d6f78' : P.landcover['landuse:forest'], building: pc ? '#2b8a95' : P.layers.buildings, land: P.landBase,
    waterC: P.water, road: P.overlays.roadFill, casing: P.overlays.roadCasing, rail: P.overlays.rail, line: P.ink, ridge: pc ? '#7fe9f5' : P.ink,
    crowns: crownColours(P, pc), trunks: TREE_TYPES.map(k => (pc ? '#14525a' : P.props?.[k]?.trunk || '#5b4636')), proposal: P.roof, returnLow: PALETTES.pointcloud.pc.treeLow, returnHigh: PALETTES.pointcloud.pc.treeHigh, skyStops: pc ? [[0, '#000000'], [1, '#000000']] : P.sky || [[0, '#ffffff'], [1, '#ffffff']] };
}

const VERT = `
attribute float above; attribute float kind; attribute float masked; attribute vec2 slope;
uniform vec3 eye; uniform float curve, surfOn, propOn, nearClear, vegUp;
varying vec3 vP, vR; varying vec2 vUv; varying float vAbove, vKind, vGround; varying vec2 vSlope;
uniform vec4 uvBox;
void main() {
  vec3 p = position;
  float d = distance(p.xy, eye.xy);
  float up = above * surfOn * step(nearClear, d) * (1.0 - masked * propOn) * (kind > 1.5 ? 1.0 : vegUp);
  vGround = p.z; vAbove = up; vKind = kind; vSlope = slope;
  p.z += up; vP = p; vR = vec3(p.xy - eye.xy, (p.z - eye.z));
  vUv = (p.xy - uvBox.xy) / uvBox.zw;
  p.z -= d * d * curve;
  gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0);
  #ifdef POINTS
  gl_PointSize = clamp(260.0 / max(d, 1.0), 1.0, 3.5);
  #endif
}`;
const FRAG = `
uniform sampler2D map, nearMap; uniform vec4 nearBox; uniform float hasNear; uniform vec3 land, veg, building, water, sun; uniform float ambient, hasMap, sea, bright;
uniform vec4 hole; uniform float hasHole;
varying vec3 vP, vR; varying vec2 vUv; varying float vAbove, vKind, vGround; varying vec2 vSlope;
void main() {
  if (hasHole > 0.5 && vP.x > hole.x && vP.y > hole.y && vP.x < hole.z && vP.y < hole.w) discard;
  vec3 c = hasMap > 0.5 ? texture2D(map, vUv).rgb : land;
  if (hasNear > 0.5) {                     // the ground round the lens, painted finer
    vec2 q = (vP.xy - nearBox.xy) / nearBox.zw, m = min(q, 1.0 - q);
    if (min(m.x, m.y) > 0.0) c = mix(c, texture2D(nearMap, q).rgb, smoothstep(0.0, 0.12, min(m.x, m.y)));
  }
  if (sea > 0.5 && vGround < 0.06) c = water;
  vec3 n = normalize(vec3(-vSlope, 1.0));
  if (vAbove > 0.6) {
    c = vKind > 1.5 ? building : veg;
    vec3 f = normalize(cross(dFdx(vR), dFdy(vR))); if (f.z < 0.0) f = -f;
    n = normalize(mix(n, f, 0.85));
    if (vKind < 1.5) c *= 0.86 + 0.28 * clamp(vAbove / 14.0, 0.0, 1.0);
  }
  float s = ambient + (1.0 - ambient) * max(dot(n, sun), 0.0) / max(sun.z, 0.35);
  gl_FragColor = vec4(c * min(s, 1.12) * bright, 1.0);
}`;
// A laser return: a dot that shrinks with distance.
const RETURN_VERT = `
attribute float up; attribute float kind; uniform vec3 eye, low, high, other; uniform float curve, px; varying vec3 vC;
void main() {
  vec3 p = position; float d = distance(p.xy, eye.xy); p.z -= d * d * curve;
  vC = kind > 2.5 ? other : mix(low, high, clamp(up / 20.0, 0.0, 1.0));
  gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0); if (d < ${NEAR_CLEAR_M.toFixed(1)}) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
  gl_PointSize = clamp(420.0 / max(d, 1.0), 1.4, 5.0) * px;
}`;
const RETURN_FRAG = `
uniform float bright; varying vec3 vC;
void main() { vec2 q = gl_PointCoord - 0.5; if (dot(q, q) > 0.25) discard; gl_FragColor = vec4(vC * bright, 1.0); }`;
const SOLID_VERT = `
attribute float shade; uniform vec3 eye; uniform float curve; varying float vS; varying vec3 vN;
void main() { vec3 p = position; float d = distance(p.xy, eye.xy); p.z -= d * d * curve; vN = normal; vS = shade; gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0); }`;
const SOLID_FRAG = `
uniform vec3 colour, sun; uniform float ambient, bright; varying vec3 vN; varying float vS;
void main() { float s = ambient + (1.0 - ambient) * max(dot(normalize(vN), sun), 0.0); gl_FragColor = vec4(colour * s * bright, 1.0); }`;
// Leaf cards and wood (eyelevel-trees.js). A card faces the lens, whichever way the picture looks.
const CARD_VERT = `
attribute vec4 iC, iS; attribute vec3 iN; uniform vec3 eye, crown[7], wood[5]; uniform float curve, bare; varying vec2 vQ; varying vec3 vC, vN; varying float vSeed, vTwig;
void main() {
  vec3 to = eye - iC.xyz, f = normalize(to), rt = normalize(cross(vec3(0.0, 0.0, 1.0), f)), up = cross(f, rt), p = iC.xyz + rt * position.x * iS.x + up * position.y * iS.y;
  int k = int(iS.z + 0.5); vTwig = bare > 0.5 && k != 1 && k != 2 && k != ${GRASS} ? 1.0 : 0.0;
  vQ = position.xy; vSeed = iC.w; vN = normalize(iN + 0.35 * f); vC = (vTwig > 0.5 ? mix(wood[k < 3 ? k : 0], vec3(0.55, 0.51, 0.45), 0.4) : crown[k]) * iS.w;
  float d = length(to.xy); p.z -= d * d * curve; gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0);
}`;
const CARD_FRAG = `
uniform sampler2D leaves; uniform vec3 sun; uniform float ambient, bright; varying vec2 vQ; varying vec3 vC, vN; varying float vSeed, vTwig;
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7)) + vSeed * 57.0) * 43758.5453); }
void main() {
  float r = length(vQ); if (r > 1.0) discard;
  float a = vSeed * 6.2832, px = max(length(dFdx(vQ)), length(dFdy(vQ)));         // px: one pixel as a share of the card
  vec2 q = mat2(cos(a), sin(a), -sin(a), cos(a)) * vQ * 0.5 + 0.5, cell = vec2(floor(fract(vSeed * 7.0) * 2.0), vTwig);
  vec4 t = texture2D(leaves, (cell + clamp(q, 0.01, 0.99)) * 0.5); float cover = t.g, shade = t.r / max(t.g, 0.05);
  float far = smoothstep(0.05, 0.12, px);                                           // too small for leaves: an even spread of the same cover
  if (vTwig > 0.5) { float g = exp2(floor(log2(1.0 / max(px, 1e-4)))); cover = mix(cover * 1.6, step(hash(floor(vQ * g)), 0.3) , far); } else { float th = atan(vQ.y, vQ.x) + a; cover = mix(cover, step(r, 0.76 + 0.13 * sin(3.0 * th) * cos(5.0 * th + a) + 0.08 * sin(11.0 * th)), far); }
  if (cover < 0.5) discard;
  float s = ambient + (1.0 - ambient) * max(0.35 + 0.65 * dot(normalize(vN), sun), 0.0);
  gl_FragColor = vec4(vC * mix(shade, 0.95, far) * min(s, 1.1) * bright, 1.0);
}`;
const WOOD_VERT = `
attribute vec4 iA, iB; attribute float iK; uniform vec3 eye, wood[5]; uniform float curve, onePx; varying float vX; varying vec3 vC;
void main() {
  vec3 p = mix(iA.xyz, iB.xyz, position.y), f = normalize(eye - p), side = normalize(cross(iB.xyz - iA.xyz, f)); float d = distance(p.xy, eye.xy), w = max(mix(iA.w, iB.w, position.y), 0.45 * onePx * d);
  p += side * position.x * w; vX = position.x; vC = wood[int(iK + 0.5)]; p.z -= d * d * curve; gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0);
}`;
const WOOD_FRAG = `uniform float bright; varying float vX; varying vec3 vC; void main() { gl_FragColor = vec4(vC * (0.62 + 0.3 * sqrt(max(0.0, 1.0 - vX * vX))) * bright, 1.0); }`;
// Four small pictures, drawn once: two sprays of leaves above two of twigs. Red: light and shade; green: cover.
function leafCanvas() {
  const N = 256, c = document.createElement('canvas'), g = c.getContext('2d'), R = seeded(11, 7); c.width = c.height = 2 * N; g.fillStyle = '#000'; g.fillRect(0, 0, 2 * N, 2 * N); g.lineCap = 'round';
  for (let v = 0; v < 2; v++) {
    g.save(); g.translate((v + 0.5) * N, 1.5 * N);
    for (let i = 0; i < 150; i++) { const a = R() * 6.283, q = Math.sqrt(R()) * 0.42 * N, s = (0.045 + 0.035 * R()) * N, k = Math.round(190 + 65 * R()); g.fillStyle = `rgb(${k},255,0)`; g.beginPath(); g.ellipse(Math.cos(a) * q, Math.sin(a) * q, s, s * 0.55, R() * 3.14, 0, 6.283); g.fill(); }
    g.restore(); g.save(); g.translate((v + 0.5) * N, 0.5 * N); g.strokeStyle = 'rgb(235,255,0)';
    const grow = (x, y, a, l, w, n) => { const x1 = x + Math.cos(a) * l, y1 = y + Math.sin(a) * l; if (Math.hypot(x1, y1) > 0.48 * N) return; g.lineWidth = w; g.beginPath(); g.moveTo(x, y); g.lineTo(x1, y1); g.stroke(); if (n) for (let i = 0; i < 3; i++) grow(x1, y1, a + (R() - 0.5) * 1.9, l * (0.6 + 0.3 * R()), w * 0.72, n - 1); };
    for (let i = 0; i < 7; i++) grow(0, 0, i * 0.9 + R(), 0.15 * N, 5.5, 4);
    g.restore();
  }
  return c;
}
// Colours are worked in display values, as the palettes are written.
const vec = hex => new THREE.Vector3(...[1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255));

// Walls and roof of polygons ([[outer, ...holes], ...], metres) from z0 to z1.
function solids(list) {
  const pos = [], nor = [];
  for (const { polys, z0, z1 } of list) for (const rings of polys) {
    const R = rings.map((r, i) => { const q = r.map(p => new THREE.Vector2(p[0], p[1])); return THREE.ShapeUtils.isClockWise(q) === (i === 0) ? q.reverse() : q; });
    for (const r of R) for (let i = 0; i < r.length; i++) {
      const a = r[i], b = r[(i + 1) % r.length], l = Math.hypot(b.x - a.x, b.y - a.y); if (!l) continue;
      const nx = (b.y - a.y) / l, ny = -(b.x - a.x) / l;
      pos.push(a.x, a.y, z0, b.x, b.y, z0, b.x, b.y, z1, a.x, a.y, z0, b.x, b.y, z1, a.x, a.y, z1);
      for (let k = 0; k < 6; k++) nor.push(nx, ny, 0);
    }
    const flat = R.flat();
    for (const t of THREE.ShapeUtils.triangulateShape(R[0], R.slice(1))) for (const i of t) { pos.push(flat[i].x, flat[i].y, z1); nor.push(0, 0, 1); }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  g.setAttribute('shade', new THREE.Float32BufferAttribute(new Float32Array(pos.length / 3), 1));
  return g;
}

// The land's own colours, roads, water and railways at their real widths, north
// up. No symbols: nothing schematic stands or lies in an eye-level view.
const ROAD_M = { motorway: 22, trunk: 12, primary: 9, secondary: 7.5, tertiary: 6.5, unclassified: 5, residential: 6, living_street: 5, service: 3.5, track: 3, cycleway: 2.5, footway: 1.8, path: 1.5, pedestrian: 4, steps: 1.5, bridleway: 2 };
function paintGround(canvas, box, V, C, { base = null, whole = null, edge = 0.5 } = {}) {
  const g = canvas.getContext('2d', { willReadFrequently: true }), k = canvas.width / (box[2] - box[0]);
  g.fillStyle = C.land; g.fillRect(0, 0, canvas.width, canvas.height);
  if (base && !C.pc) { const sx = base.width / whole[0], sy = base.height / whole[1]; g.imageSmoothingQuality = 'high'; g.drawImage(base, box[0] * sx, (whole[1] - box[3]) * sy, (box[2] - box[0]) * sx, (box[3] - box[1]) * sy, 0, 0, canvas.width, canvas.height); }
  g.setTransform(k, 0, 0, -k, -box[0] * k, box[3] * k); g.lineCap = g.lineJoin = 'round';
  const line = p => { g.beginPath(); for (let i = 0; i < p.length; i += 2) i ? g.lineTo(p[i], p[i + 1]) : g.moveTo(p[i], p[i + 1]); };
  g.fillStyle = g.strokeStyle = C.waterC;
  for (const l of V?.lakes || []) { g.beginPath(); for (const r of l.rings) { for (let i = 0; i < r.length; i += 2) i ? g.lineTo(r[i], r[i + 1]) : g.moveTo(r[i], r[i + 1]); g.closePath(); } g.fill('evenodd'); }
  for (const w of V?.waterways || []) { g.lineWidth = /^(river|canal)$/.test(w.k) ? 8 : 2; line(w.p); g.stroke(); }
  const width = r => ROAD_M[String(r.k).replace(/_link$/, '')] || 4;
  g.strokeStyle = C.casing; for (const r of V?.roads || []) { g.lineWidth = width(r) + 2 * edge; line(r.p); g.stroke(); }
  g.strokeStyle = C.road; for (const r of V?.roads || []) { g.lineWidth = width(r); line(r.p); g.stroke(); }
  g.strokeStyle = C.rail; for (const r of V?.rail || []) { g.lineWidth = 3; line(r.p); g.stroke(); }
  g.setTransform(1, 0, 0, 1, 0, 0);
}

// host: { container, land, base (land-cover canvas or image, north up), recolour(look) -> canvas => canvas }
export function createEyeLevel({ container, land, base = null, recolour = null, look = 'guthrie' }) {
  const { pack, W, H } = land;
  const root = document.createElement('div'); root.className = 'eyelevel'; root.tabIndex = 0;
  const canvas = document.createElement('canvas'), over = document.createElement('canvas');
  root.append(canvas, over); container.append(root);
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(1); renderer.autoClear = false; renderer.outputColorSpace = THREE.LinearSRGBColorSpace;   // colours pass through as written
  const maxTex = renderer.capabilities.maxTextureSize, aniso = renderer.capabilities.getMaxAnisotropy();
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(); camera.up.set(0, 0, 1); camera.matrixAutoUpdate = false;
  scene.matrixWorldAutoUpdate = true;

  const shared = { eye: { value: new THREE.Vector3() }, curve: { value: curvatureDrop(1) }, sun: { value: new THREE.Vector3(0, 0, 1) }, ambient: { value: 0.6 }, bright: { value: 1 },
    surfOn: { value: 1 }, vegUp: { value: 1 }, propOn: { value: 1 }, nearClear: { value: NEAR_CLEAR_M }, land: { value: vec('#bba886') }, veg: { value: vec('#5d5e3f') }, building: { value: vec('#d9d1bd') }, water: { value: vec('#8a98a0') },
    nearMap: { value: null }, nearBox: { value: new THREE.Vector4() }, hasNear: { value: 0 } };
  const material = (o, defines = {}) => new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader: FRAG, side: THREE.DoubleSide, defines,
    uniforms: { ...shared, map: { value: null }, hasMap: { value: 0 }, sea: { value: 0 }, uvBox: { value: new THREE.Vector4(0, 0, W, H) }, hole: { value: new THREE.Vector4() }, hasHole: { value: 0 }, ...o } });

  // ---- terrain, in chunks so that a narrow strip draws only what it sees ----
  const chunks = [], groups = { model: new THREE.Group(), points: new THREE.Group(), context: new THREE.Group(), horizon: new THREE.Group(), curtain: new THREE.Group() };
  scene.add(...Object.values(groups));
  function gridMesh(group, mat, { nx, ny, x, y, z, extra = null, skip = null, pointMat = null }) {
    for (let r0 = 0; r0 < ny - 1; r0 += CHUNK) for (let c0 = 0; c0 < nx - 1; c0 += CHUNK) {
      const w = Math.min(CHUNK, nx - 1 - c0) + 1, h = Math.min(CHUNK, ny - 1 - r0) + 1, n = w * h;
      const pos = new Float32Array(3 * n), slope = new Float32Array(2 * n), up = new Float32Array(n), kind = new Float32Array(n), masked = new Float32Array(n), idx = [];
      let lo = Infinity, hi = -Infinity;
      for (let r = 0, i = 0; r < h; r++) for (let c = 0; c < w; c++, i++) {
        const cc = c0 + c, rr = r0 + r, zz = z(cc, rr); pos[3 * i] = x(cc); pos[3 * i + 1] = y(rr); pos[3 * i + 2] = zz;
        const a = Math.max(0, cc - 1), b = Math.min(nx - 1, cc + 1), s = Math.max(0, rr - 1), t = Math.min(ny - 1, rr + 1);
        slope[2 * i] = (z(b, rr) - z(a, rr)) / (x(b) - x(a)); slope[2 * i + 1] = (z(cc, t) - z(cc, s)) / (y(t) - y(s));
        if (extra) { const e = extra(cc, rr); up[i] = e[0]; kind[i] = e[1]; masked[i] = e[2]; }
        lo = Math.min(lo, zz); hi = Math.max(hi, zz + up[i]);
      }
      for (let r = 0; r < h - 1; r++) for (let c = 0; c < w - 1; c++) {
        if (skip && skip(c0 + c, r0 + r)) continue;
        const i = r * w + c; idx.push(i, i + w, i + 1, i + 1, i + w, i + w + 1);
      }
      if (!idx.length) continue;
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('slope', new THREE.BufferAttribute(slope, 2));
      g.setAttribute('above', new THREE.BufferAttribute(up, 1)); g.setAttribute('kind', new THREE.BufferAttribute(kind, 1)); g.setAttribute('masked', new THREE.BufferAttribute(masked, 1));
      g.setIndex(idx);
      const cx = (pos[0] + pos[3 * (n - 1)]) / 2, cy = (pos[1] + pos[3 * (n - 1) + 1]) / 2;
      g.boundingSphere = new THREE.Sphere(new THREE.Vector3(cx, cy, (lo + hi) / 2), Math.hypot(pos[0] - cx, pos[1] - cy, (hi - lo) / 2) + 16);
      const m = new THREE.Mesh(g, mat); group.add(m); chunks.push(m);
      if (pointMat) { const p = new THREE.BufferGeometry(); for (const k of ['position', 'slope', 'above', 'kind', 'masked']) p.setAttribute(k, g.attributes[k]); p.boundingSphere = g.boundingSphere; groups.points.add(new THREE.Points(p, pointMat)); }
    }
  }
  const tex = c => { const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.NoColorSpace; t.anisotropy = aniso; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; return t; };
  const long = Math.min(4096, maxTex), modelCanvas = document.createElement('canvas'); modelCanvas.width = W >= H ? long : Math.round(long * W / H); modelCanvas.height = W >= H ? Math.round(long * H / W) : long;
  const matModel = material({ hasMap: { value: 1 }, sea: { value: 1 } }); matModel.uniforms.map.value = tex(modelCanvas);
  const matPoints = material({ hasMap: { value: 1 }, bright: { value: 2.1 } }, { POINTS: 1 }); matPoints.uniforms.map = matModel.uniforms.map;
  // the model: a vertex at the middle of every 2 m cell (and along the model's edge), on the 4 m ground, carrying what stands there
  {
    const { A, drawn, kind, masked } = land, nx = A.w + 2, ny = A.h + 2, z = new Float32Array(nx * ny);
    const at_ = (i, n, cells, L) => (i === 0 ? 0 : i === n - 1 ? L : (i - 0.5) / cells * L), X = c => at_(c, nx, A.w, W), Y = r => H - at_(r, ny, A.h, H);
    for (let r = 0; r < ny; r++) for (let c = 0; c < nx; c++) z[r * nx + c] = land.dtm(X(c), Y(r));
    const cell = (c, r) => Math.min(A.h - 1, Math.max(0, r - 1)) * A.w + Math.min(A.w - 1, Math.max(0, c - 1));
    // buildings are drawn as solids below, not as raised cells
    gridMesh(groups.model, matModel, { nx, ny, x: X, y: Y, z: (c, r) => z[r * nx + c], extra: land.dsm ? (c, r) => { const i = cell(c, r); return [drawn[i], kind[i], masked[i]]; } : null, pointMat: matPoints });
  }
  let ctxCanvas = null, matCtx = null;
  const curtain = (edge, a, b) => {                  // closes the join between two terrains
    const pos = [], up = [];
    for (let i = 0; i + 1 < edge.length; i++) {
      const [x0, y0] = edge[i], [x1, y1] = edge[i + 1], lo = (x, y) => Math.min(a(x, y), b(x, y)) - 1, hi = (x, y) => Math.max(a(x, y), b(x, y));
      const A0 = lo(x0, y0), B0 = hi(x0, y0), A1 = lo(x1, y1), B1 = hi(x1, y1);
      pos.push(x0, y0, A0, x1, y1, A1, x1, y1, B1, x0, y0, A0, x1, y1, B1, x0, y0, B0); up.push(0, 0, 0, 0, 0, 0);
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('slope', new THREE.Float32BufferAttribute(new Float32Array(pos.length / 3 * 2), 2));
    for (const k of ['above', 'kind', 'masked']) g.setAttribute(k, new THREE.Float32BufferAttribute(new Float32Array(up.length), 1));
    const m = new THREE.Mesh(g, matCurtain); m.frustumCulled = false; groups.curtain.add(m);
  };
  const matCurtain = material({ sea: { value: 1 } });
  const ringOf = (x0, y0, x1, y1, step) => { const o = [], run = (ax, ay, bx, by) => { const n = Math.ceil(Math.hypot(bx - ax, by - ay) / step); for (let i = 0; i < n; i++) o.push([ax + (bx - ax) * i / n, ay + (by - ay) * i / n]); }; run(x0, y0, x1, y0); run(x1, y0, x1, y1); run(x1, y1, x0, y1); run(x0, y1, x0, y0); o.push(o[0]); return o; };
  const at = G => (z => (c, r) => z[r * G.w + c]);
  if (land.C) {
    const C = land.C, e = land.ce, X = c => C.x0_m + c * C.dx_m, Y = r => C.y_top_m - r * C.dy_m;
    const cl = Math.min(3072, maxTex), sx = e.x1 - e.x0, sy = e.y1 - e.y0; ctxCanvas = document.createElement('canvas'); ctxCanvas.width = sx >= sy ? cl : Math.round(cl * sx / sy); ctxCanvas.height = sx >= sy ? Math.round(cl * sy / sx) : cl;
    matCtx = material({ hasMap: { value: 1 }, sea: { value: 1 }, uvBox: { value: new THREE.Vector4(e.x0, e.y0, sx, sy) }, hole: { value: new THREE.Vector4(0, 0, W, H) }, hasHole: { value: 1 } }); matCtx.uniforms.map.value = tex(ctxCanvas);
    gridMesh(groups.context, matCtx, { nx: C.w, ny: C.h, x: X, y: Y, z: at(C)(land.zC), skip: (c, r) => X(c) >= 0 && X(c + 1) <= W && Y(r) <= H && Y(r + 1) >= 0 });
    const cz = (x, y) => land.bare(Math.min(e.x1, Math.max(e.x0, x)), Math.min(e.y1, Math.max(e.y0, y)));
    curtain(ringOf(0, 0, W, H, 4), (x, y) => land.dtm(x, y), (x, y) => cz(x + (x <= 0 ? -0.01 : x >= W ? 0.01 : 0), y + (y <= 0 ? -0.01 : y >= H ? 0.01 : 0)));
    if (land.Hz) {
      const Z = land.Hz, X2 = c => Z.x0_m + c * Z.dx_m, Y2 = r => Z.y_top_m - r * Z.dy_m;
      const matH = material({ sea: { value: 1 }, hole: { value: new THREE.Vector4(e.x0, e.y0, e.x1, e.y1) }, hasHole: { value: 1 } });
      gridMesh(groups.horizon, matH, { nx: Z.w, ny: Z.h, x: X2, y: Y2, z: at(Z)(land.zH), skip: (c, r) => X2(c) >= e.x0 && X2(c + 1) <= e.x1 && Y2(r) <= e.y1 && Y2(r + 1) >= e.y0 });
      const out = (v, a, b) => v + (v <= a + 1e-6 ? -0.01 : v >= b - 1e-6 ? 0.01 : 0);
      curtain(ringOf(e.x0, e.y0, e.x1, e.y1, 20), cz, (x, y) => land.bare(out(x, e.x0, e.x1), out(y, e.y0, e.y1)) ?? cz(x, y));
    }
  }
  // ---- solids: the proposal, and the buildings standing now ----
  const solidMat = colour => new THREE.ShaderMaterial({ vertexShader: SOLID_VERT, fragmentShader: SOLID_FRAG, side: THREE.DoubleSide, uniforms: { eye: shared.eye, curve: shared.curve, sun: shared.sun, ambient: shared.ambient, bright: shared.bright, colour } });
  const propColour = { value: vec('#d9d1bd') };
  const prop = pack.items?.length ? new THREE.Mesh(solids(pack.items.map(it => ({ polys: it.polys, z0: Math.min(it.low, it.level) - 1, z1: it.top }))), solidMat(propColour)) : null;
  if (prop) { prop.frustumCulled = false; scene.add(prop); }
  const blocks = list => { if (!list.length) return null; const m = new THREE.Mesh(solids(list.map(b => ({ polys: [b.rings], z0: b.top - b.h - 12, z1: b.top }))), solidMat(shared.building)); m.frustumCulled = false; scene.add(m); return m; };
  const standing = (land.blocks && pack.buildings || []).filter(b => b.top != null), built = blocks(standing.filter(b => !b.under)), under = blocks(standing.filter(b => b.under));   // under: inside a proposed footprint

  // ---- trees, hedges and scrub one by one, where the survey has been divided into them ----
  const quad = (x0, y0) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute([x0, y0, 0, 1, y0, 0, 1, 1, 0, x0, y0, 0, 1, 1, 0, x0, 1, 0], 3)); return g; };
  const crownsU = { value: Array.from({ length: 7 }, () => new THREE.Vector3()) }, woodU = { value: Array.from({ length: 5 }, () => new THREE.Vector3()) }, onePx = { value: 0.001 }, bareU = { value: 0 };
  const treeMat = !land.trees ? null : { card: new THREE.ShaderMaterial({ vertexShader: CARD_VERT, fragmentShader: CARD_FRAG, side: THREE.DoubleSide, uniforms: { eye: shared.eye, curve: shared.curve, sun: shared.sun, ambient: shared.ambient, bright: shared.bright, crown: crownsU, wood: woodU, bare: bareU, leaves: { value: tex(leafCanvas()) } } }),
    wood: new THREE.ShaderMaterial({ vertexShader: WOOD_VERT, fragmentShader: WOOD_FRAG, side: THREE.DoubleSide, uniforms: { eye: shared.eye, curve: shared.curve, bright: shared.bright, wood: woodU, onePx } }) };
  const growth = new THREE.Group(); scene.add(growth); let grown = null;
  function grow(v, P) {
    const separate = !!treeMat && v.surf === 'dsm' && v.veg !== 'surface', bare = v.leaf === 'bare'; shared.vegUp.value = separate ? 0 : 1; growth.visible = separate; bareU.value = bare ? 1 : 0;
    if (plantReturns(v)) { growth.visible = false; return; }
    if (!separate) return;
    const proposal = v.dc !== false && pack.items?.length > 0, key = [v.x, v.y, proposal, bare].join(); if (grown === key) return;
    for (const m of growth.children) m.geometry.dispose(); growth.clear(); grown = key;
    const G = plant(land, P.eye, { proposal, bare }); api.growth = { trees: G.trees, hidden: G.hidden, low: G.low, cards: G.cards.n, wood: G.wood.n };
    for (const [part, mat, shape, names] of [[G.cards, treeMat.card, [-1, -1], [['iC', 'C', 4], ['iS', 'S', 4], ['iN', 'N', 3]]], [G.wood, treeMat.wood, [-1, 0], [['iA', 'A', 4], ['iB', 'B', 4], ['iK', 'K', 1]]]]) for (let s = 0; s <= SECTORS; s++) {
      const a = part.first[s], b = part.first[s + 1]; if (a === b) continue;
      const g = new THREE.InstancedBufferGeometry(); g.setAttribute('position', quad(...shape).attributes.position); g.instanceCount = b - a;
      for (const [n, k, w] of names) g.setAttribute(n, new THREE.InstancedBufferAttribute(part[k].subarray(a * w, b * w), w));
      const m = new THREE.Mesh(g, mat); m.frustumCulled = false; m.userData.sector = s; growth.add(m);
    }
  }

  // ---- Point Cloud: the real survey returns above the ground, in place of drawn trees (setSurvey) ----
  let survey = null, returns = null, returnsAt = null;
  const returnsMat = new THREE.ShaderMaterial({ vertexShader: RETURN_VERT, fragmentShader: RETURN_FRAG, uniforms: { eye: shared.eye, curve: shared.curve, bright: shared.bright, px: { value: 1 }, low: { value: new THREE.Vector3() }, high: { value: new THREE.Vector3() }, other: shared.building } });
  function setSurvey(S) { survey = S; returnsAt = null; land.surveyDrawn = !!S && C?.pc; }
  function plantReturns(v) {
    const on = !!survey && C.pc && v.surf === 'dsm' && v.veg !== 'surface'; land.surveyDrawn = on;
    if (returns) returns.visible = on; if (!on) return false;
    shared.vegUp.value = 0;
    const proposal = v.dc !== false && pack.items?.length > 0; if (returnsAt === proposal) return true;
    if (returns) { scene.remove(returns); returns.geometry.dispose(); }
    const pos = [], up = [], kind = [];
    for (let i = 0; i < survey.count; i++) {
      const k = survey.cls[i], x = survey.x[i], y = survey.y[i]; if (k !== 1 && k !== 3) continue;      // ground is drawn already, and buildings as solids
      if (proposal && land.masked[Math.min(land.A.h - 1, Math.floor((H - y) / H * land.A.h)) * land.A.w + Math.min(land.A.w - 1, Math.floor(x / W * land.A.w))]) continue;
      pos.push(x, y, land.dtm(x, y) + survey.up[i]); up.push(survey.up[i]); kind.push(k);
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('up', new THREE.Float32BufferAttribute(up, 1)); g.setAttribute('kind', new THREE.Float32BufferAttribute(kind, 1));
    returns = new THREE.Points(g, returnsMat); returns.frustumCulled = false; scene.add(returns); returnsAt = proposal; api.returns = kind.length;
    return true;
  }

  let C = null, ground = null, nearAt = null;
  // The 100 m round the lens, painted at about 2.5 cm a pixel (the whole model's canvas is about 80 cm).
  const NEAR_BOX = 100, NEAR_PX = Math.min(4096, maxTex), nearCanvas = document.createElement('canvas'); nearCanvas.width = nearCanvas.height = NEAR_PX; shared.nearMap.value = tex(nearCanvas);
  function paintNear(x, y) {
    if (!land.inModel(x, y)) { shared.hasNear.value = 0; return; }
    if (nearAt && nearAt[0] === x && nearAt[1] === y) return;
    const b = [x - NEAR_BOX / 2, y - NEAR_BOX / 2, x + NEAR_BOX / 2, y + NEAR_BOX / 2]; nearAt = [x, y];
    paintGround(nearCanvas, b, pack.vectors, C, { base: ground, whole: [W, H], edge: 0.12 });   // a thin kerb: a half-metre one is a dark band from 1.6 m up
    shared.nearMap.value.needsUpdate = true; shared.nearBox.value.set(b[0], b[1], NEAR_BOX, NEAR_BOX); shared.hasNear.value = 1;
  }
  function setLook(name) {
    look = name; C = eyePalette(name);
    shared.land.value.copy(vec(C.land)); shared.veg.value.copy(vec(C.veg)); shared.building.value.copy(vec(C.building)); shared.water.value.copy(vec(C.waterC)); propColour.value.copy(vec(C.proposal));
    crownsU.value.forEach((u, i) => u.copy(vec(C.crowns[i]))); woodU.value.forEach((u, i) => u.copy(vec(C.trunks[i])));
    ground = base && recolour ? recolour(base, name) : base; paintGround(modelCanvas, [0, 0, W, H], pack.vectors, C, { base: ground, whole: [W, H] }); nearAt = null; matModel.uniforms.map.value.needsUpdate = true;
    if (ctxCanvas) { const e = land.ce; paintGround(ctxCanvas, [e.x0, e.y0, e.x1, e.y1], pack.ctxVectors, C); matCtx.uniforms.map.value.needsUpdate = true; }
    groups.points.visible = C.pc; returnsMat.uniforms.low.value.copy(vec(C.returnLow)); returnsMat.uniforms.high.value.copy(vec(C.returnHigh));
  }

  // ---- what depends only on where the lens is ----
  const cache = new Map();
  function place(v) {
    const cam = placeCamera({ x: v.x, y: v.y, h: v.h, reason: v.reason }, land.ground);
    const withProp = v.dc !== false && pack.items?.length > 0, key = [v.x, v.y, cam.z, v.surf, withProp].join();
    if (cache.has(key)) return cache.get(key);
    const eye = [v.x, v.y, cam.z], surface = land.surface(v.surf, { proposal: withProp, eye });
    const see = p => lineOfSight(eye, p, surface, { start: 2, stop: 2.5 });
    const P = { cam, eye, surface, lines: [], ridges: null };
    // a line in space, sampled every 2 m; hidden is tested every 6 m
    const add = (pts, o) => {
      const out = []; let s = 0, hid = false, own = false, next = 0;
      for (let i = 0; i + 1 < pts.length; i++) {
        const a = pts[i], b = pts[i + 1], L = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]), n = Math.max(1, Math.ceil(L / 2));
        for (let k = i ? 1 : 0; k <= n; k++) {
          const t = k / n, p = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, 0]; p[2] = o.drape ? land.bare(p[0], p[1]) + 0.15 : a[2] + (b[2] - a[2]) * t;
          const q = s + L * t; if (q >= next || k === n) { hid = !see(p); own = o.own ? hiddenByItems(eye, p, pack.items) : false; next = q + 6; }
          out.push({ x: p[0], y: p[1], z: p[2], s: q, hid, own });
        }
        s += L;
      }
      P.lines.push({ ...o, pts: out });
    };
    const close = r => [...r, r[0]], at0 = r => r.map(([x, y]) => [x, y, 0]);
    for (const r of pack.red || []) add(at0(close(r)), { role: 'red', drape: true, style: 'solid' });
    if (withProp || (v.dc !== false && pack.zones?.length)) {
      for (const it of pack.items || []) for (const rings of it.polys) for (const r of rings) {
        add(at0(close(r)), { role: 'foot', drape: true, style: it.style });
        add(close(r).map(([x, y]) => [x, y, it.top]), { role: 'edge', style: it.style, own: true });
        add(close(r).map(([x, y]) => [x, y, Math.max(it.level, land.bare(x, y))]), { role: 'edge', style: it.style, own: true });
        r.forEach(([x, y], i) => {
          const a = r[(i + r.length - 1) % r.length], b = r[(i + 1) % r.length], turn = Math.abs(((bearingTo(a, [x, y]) - bearingTo([x, y], b) + 540) % 360) - 180);
          if (turn > 12) add([[x, y, Math.max(it.level, land.bare(x, y))], [x, y, it.top]], { role: 'edge', style: it.style, own: true });
        });
      }
      for (const z of pack.zones || []) for (const rings of z.polys) for (const r of rings) add(at0(close(r)), { role: 'zone', drape: true, style: z.style });
    }
    P.sight = withProp ? visibility(eye, proposalPoints(pack.items), surface) : null;
    P.ridges = ridges(eye, surface, land.maxAt(eye), { stepDeg: 0.12 });
    if (built && v.surf === 'dsm') {
      const tops = blockTops(eye, withProp ? standing.filter(b => !b.under) : standing, P.ridges.length);
      P.ridges.forEach((r, i) => {
        const at = p => land.onBlock(v.x + Math.sin(rad(r.az)) * p[0], v.y + Math.cos(rad(r.az)) * p[0]) || behindBlock(tops[i], p);
        r.skyBlock = at(r.sky); r.pts = r.pts.filter(p => !at(p));
      });
    }
    // the survey surface's own treetops: no line there where the trees are drawn one by one
    if (land.trees && v.surf === 'dsm') for (const r of P.ridges) { const on = p => land.onGrowth(v.x + Math.sin(rad(r.az)) * p[0], v.y + Math.cos(rad(r.az)) * p[0]); r.skyVeg = on(r.sky); r.veg = r.pts.map(on); }
    if (withProp) for (const r of P.ridges) {          // which ridge points the proposal's buildings stand in front of
      const back = ([d, t]) => hiddenByItems(eye, [v.x + Math.sin(rad(r.az)) * d, v.y + Math.cos(rad(r.az)) * d, eye[2] + t * d], pack.items);
      r.skyBack = back(r.sky); r.back = r.pts.map(back);
    }
    P.toRed = pack.red?.length ? distanceToPolygons(v.x, v.y, pack.red.map(r => [r])) : null;
    P.toBuilding = withProp ? distanceToPolygons(v.x, v.y, pack.items.flatMap(i => i.polys)) : null;
    if (cache.size > 7) cache.delete(cache.keys().next().value);
    cache.set(key, P);
    return P;
  }

  // ---- drawing ----
  const dirV = new THREE.Vector3(), target = new THREE.Vector3();
  function lens(P, az, tilt, l, r, t, b) {          // a planar lens looking along az, its frustum given by tangents
    if (growth.visible) { const half = Math.atan(Math.max(Math.abs(l), Math.abs(r))) * 180 / Math.PI + 180 / SECTORS + 5 + Math.abs(tilt); for (const m of growth.children) { const s = m.userData.sector; m.visible = s === SECTORS || Math.abs(((s + 0.5) * 360 / SECTORS - az + 900) % 360 - 180) <= half; } }
    camera.position.set(...P.eye);
    dirV.set(Math.sin(rad(az)) * Math.cos(rad(tilt)), Math.cos(rad(az)) * Math.cos(rad(tilt)), Math.sin(rad(tilt)));
    target.copy(camera.position).add(dirV); camera.updateMatrix(); camera.lookAt(target); camera.updateMatrix(); camera.updateMatrixWorld(true);
    camera.projectionMatrix.makePerspective(l * NEAR, r * NEAR, t * NEAR, b * NEAR, NEAR, FAR, camera.coordinateSystem); camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
    renderer.render(scene, camera);
  }
  function fills(v, P, w, h, stripDeg) {
    renderer.setSize(w, h, false); renderer.setScissorTest(false); renderer.setViewport(0, 0, w, h); renderer.setClearColor(0, 0); renderer.clear();
    const T = Math.tan(rad(v.tilt || 0));
    if (v.proj !== 'cyl') { const x = Math.tan(rad(v.hfov) / 2), y = x * h / w; onePx.value = 2 * x / w; lens(P, v.dir, v.tilt || 0, -x, x, y, -y); return 1; }
    const f = w / rad(v.hfov), n = Math.max(1, Math.ceil(v.hfov / stripDeg)), t = T + h / 2 / f, b = T - h / 2 / f; onePx.value = 1 / f;
    renderer.setScissorTest(true);
    for (let i = 0; i < n; i++) {
      const x0 = Math.round(i * w / n), x1 = Math.round((i + 1) * w / n), mid = ((x0 + x1) / 2 - w / 2) / f, half = Math.tan((x1 - x0) / 2 / f);
      renderer.setViewport(x0, 0, x1 - x0, h); renderer.setScissor(x0, 0, x1 - x0, h);
      lens(P, v.dir + mid * 180 / Math.PI, 0, -half, half, t, b);
    }
    renderer.setScissorTest(false);
    return n;
  }
  function sky(g, w, h) { const lg = g.createLinearGradient(0, 0, 0, h); for (const [o, c] of C.skyStops) lg.addColorStop(o, c); g.fillStyle = lg; g.fillRect(0, 0, w, h); }

  // The lines, on a 2D context w x h; u: line-width unit in px.
  function linework(g, v, P, w, h, u, { labels = false } = {}) {
    const to = projector({ x: v.x, y: v.y, z: P.eye[2], dir: v.dir, tilt: v.tilt || 0, proj: v.proj, hfov: v.hfov }, w, h);
    g.save(); g.beginPath(); g.rect(0, 0, w, h); g.clip(); g.lineJoin = 'round'; g.lineCap = 'butt';
    const world = (az, [d, tan]) => [v.x + Math.sin(rad(az)) * d, v.y + Math.cos(rad(az)) * d, P.eye[2] + tan * d + curvatureDrop(d)];
    // ridges and the skyline, each azimuth joined to the next where the distance is alike
    const R = P.ridges, half = v.proj === 'cyl' ? v.hfov / 2 : v.hfov / 2 + 3, run = (pairs, width, alpha, dash = null) => { g.globalAlpha = alpha; g.lineWidth = width * u; g.strokeStyle = C.ridge; g.setLineDash(dash || []); g.beginPath(); for (const [a, b] of pairs) { g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); } g.stroke(); g.setLineDash([]); };
    const separate = growth.visible, solid = v.avr !== 0 && !v.wire, near = [], skyl = [], edge = []; let was = null;
    for (let k = 0; k < R.length; k++) {
      const a = R[k], b = R[(k + 1) % R.length], off = Math.abs(((a.az - v.dir + 540) % 360) - 180); if (off > half + 0.3) { was = null; continue; }
      const sa = to(...world(a.az, a.sky)), sb = to(...world(b.az, b.sky));
      if (sa.ok && sb.ok && !a.skyBlock && !b.skyBlock && !(separate && (a.skyVeg || b.skyVeg)) && !(solid && a.skyBack)) { if (a.edge && b.edge) { if (was && Math.hypot(was.x - sa.x, was.y - sa.y) < 1) edge.at(-1).push(sb); else edge.push([sa, sb]); was = sb; } else { was = null; if (Math.abs(a.sky[0] - b.sky[0]) < a.sky[0] * 0.25 || Math.abs(sa.y - sb.y) < 3 * u) skyl.push([sa, sb]); } }
      for (const [n, p] of a.pts.entries()) {
        if (p[0] < 120 || (solid && a.back?.[n]) || (separate && a.veg?.[n])) continue;
        let q = null, best = 0.07; for (const [m, c] of b.pts.entries()) { if (separate && b.veg?.[m]) continue; const e = Math.abs(c[0] - p[0]) / p[0]; if (e < best) { best = e; q = c; } }
        if (!q) continue; const pa = to(...world(a.az, p)), pb = to(...world(b.az, q)); if (pa.ok && pb.ok) near.push([pa, pb]);
      }
    }
    run(near, 0.55, 0.45); run(skyl, 0.9, 0.85);
    g.globalAlpha = 1; g.lineWidth = 0.9 * u; g.strokeStyle = C.ridge; g.setLineDash([7 * u, 5 * u]);
    for (const e of edge) { g.beginPath(); e.forEach((p, i) => (i ? g.lineTo(p.x, p.y) : g.moveTo(p.x, p.y))); g.stroke(); }
    g.setLineDash([]);
    // the proposal
    const style = v.avr === 0 ? 'outline' : v.wire ? 'wire' : 'massing';
    for (const L of P.lines) {
      if (L.role === 'foot' && style !== 'outline') continue;
      if (L.role === 'edge' && style === 'outline') continue;
      const colour = L.role === 'red' ? EVIDENCE.redLine : C.line, vis = new Path2D(), hid = new Path2D(); let any = [false, false];
      for (let i = 1; i < L.pts.length; i++) {
        const a = L.pts[i - 1], b = L.pts[i]; if (a.own && b.own && style === 'massing') continue;
        const h_ = a.hid || a.own; if (!h_ && L.style === 'dashed' && a.s % (DASH_M + GAP_M) >= DASH_M) continue;
        const pa = to(a.x, a.y, a.z), pb = to(b.x, b.y, b.z); if (!pa.ok || !pb.ok || Math.min(pa.depth, pb.depth) < 1) continue;
        const path = h_ ? hid : vis; path.moveTo(pa.x, pa.y); path.lineTo(pb.x, pb.y); any[+h_] = true;
      }
      g.strokeStyle = colour; g.lineCap = 'round';
      if (any[0]) { g.lineWidth = (L.role === 'red' ? 1.5 : L.role === 'zone' ? 1 : 1.4) * u; g.stroke(vis); }
      if (any[1]) { g.lineWidth = 0.9 * u; dots(g, L, to, style, u, colour); }
    }
    if (labels) label(g, v, P, to, w, h, u);
    g.restore();
  }
  // Hidden parts: dots at an even spacing on the picture.
  function dots(g, L, to, style, u, colour) {
    const gap = 4.2 * u, r = 0.62 * u; let since = 0, last = null; g.fillStyle = colour; g.beginPath();   // since: length drawn since the last dot
    for (const p of L.pts) {
      const h = (p.hid || p.own) && !(p.own && style === 'massing'), q = h ? to(p.x, p.y, p.z) : null;
      if (!q?.ok) { last = null; since = 0; continue; }
      const d = last ? Math.hypot(q.x - last.x, q.y - last.y) : 0;
      if (last && d > 0) { const at = dotsAlong(d, since, gap); for (const s of at.dots) { const x = last.x + (q.x - last.x) * s / d, y = last.y + (q.y - last.y) * s / d; g.moveTo(x + r, y); g.arc(x, y, r, 0, 7); } since = at.since; }
      last = q;
    }
    g.fill();
  }

  // Named places and the site, at the foot of what they name; one that is out of sight gets no label.
  function label(g, v, P, to, w, h, u) {
    const sc = siteCentre(pack), list = [{ name: pack.name, x: sc[0], y: sc[1], site: true }, ...(pack.places || [])], put = [];
    g.font = `600 ${11 * u}px Inter, "Helvetica Neue", Arial, sans-serif`; g.textAlign = 'center'; g.textBaseline = 'top';
    for (const n of list) {
      const z = land.bare(n.x, n.y); if (z == null) continue;
      const q = to(n.x, n.y, z); if (!q.ok || q.x < 0 || q.x > w || q.y < 0 || q.y > h - 16 * u) continue;
      if (!n.site && !lineOfSight(P.eye, [n.x, n.y, z + 12], P.surface)) continue;
      const tw = g.measureText(n.name).width, x = Math.min(w - tw / 2 - 4, Math.max(tw / 2 + 4, q.x)), b = [x - tw / 2 - 4, q.y, x + tw / 2 + 4, q.y + 16 * u];
      if (put.some(c => b[0] < c[2] && c[0] < b[2] && b[1] < c[3] && c[1] < b[3])) continue;
      put.push(b); g.lineWidth = 3 * u; g.lineJoin = 'round'; g.strokeStyle = C.pc ? '#000' : 'rgba(255,255,255,0.9)'; g.strokeText(n.name, x, q.y + 3 * u); g.fillStyle = C.pc ? '#e9fbff' : '#111'; g.fillText(n.name, x, q.y + 3 * u);
    }
  }

  function setSun(sun) {                            // { azimuth, altitude } in the app's frame
    const up = sun && sun.altitude > 0, a = rad(sun?.azimuth || 0), e = rad(Math.max(3, sun?.altitude || 0));
    if (up) shared.sun.value.set(Math.sin(a) * Math.cos(e), Math.cos(a) * Math.cos(e), Math.sin(e)); else shared.sun.value.set(0, 0, 1);
    shared.ambient.value = up ? 0.62 : 0.8;          // sun below the horizon: even light, and the caption says so
  }
  function apply(v, P) {
    shared.eye.value.set(...P.eye); shared.surfOn.value = v.surf === 'dsm' ? 1 : 0; shared.propOn.value = v.dc !== false && pack.items?.length ? 1 : 0;
    paintNear(v.x, v.y);
    if (prop) prop.visible = v.dc !== false && v.avr !== 0 && !v.wire;
    if (built) built.visible = v.surf === 'dsm';
    grow(v, P);
    if (under) under.visible = v.surf === 'dsm' && (v.dc === false || !pack.items?.length);
    setSun(v.sun);
  }
  const drawTo = (g, v, P, w, h, u, o) => { sky(g, w, h); g.drawImage(canvas, 0, 0); linework(g, v, P, w, h, u, o); };

  let current = null, queued = 0, settle = 0;
  const px = { w: 0, h: 0 };
  function size(v) {                                 // the frame at its true shape, inside the view
    const cw = root.clientWidth || container.clientWidth, ch = root.clientHeight || container.clientHeight, a = pictureAspect(v), w = Math.min(cw, ch / a), pr = Math.min(devicePixelRatio, 2);
    root.style.setProperty('--ew', `${w}px`); root.style.setProperty('--eh', `${w * a}px`);
    px.w = Math.max(2, Math.round(w * pr)); px.h = Math.max(2, Math.round(w * a * pr)); return pr;
  }
  function paint(fast) {
    if (!current) return;
    const v = current, P = place(v), pr = size(v), t0 = performance.now(); apply(v, P);
    over.width = px.w; over.height = px.h;
    fills(v, P, px.w, px.h, fast ? STRIP_FAST : STRIP); drawTo(over.getContext('2d'), v, P, px.w, px.h, pr, { labels: v.labels });
    api.frameMs = performance.now() - t0;
  }
  // show(view): draws now, coarse strips while turning and fine ones once still.
  function show(v, { moving = false } = {}) {
    current = v; clearTimeout(settle);
    if (!queued) queued = requestAnimationFrame(() => { queued = 0; paint(moving); });
    if (moving) settle = setTimeout(() => paint(false), 140);
    return place(v);
  }
  // The view at exactly w px wide, on a new canvas (exports). mmPerPx sets the line weights: u = px in 0.25 mm.
  function renderAt(v, w, { u = w / 1100, h = Math.round(w * pictureAspect(v)) } = {}) {
    const P = place(v), out = document.createElement('canvas'); out.width = w; out.height = h; apply(v, P);
    const step = Math.min(8192, renderer.getContext().getParameter(renderer.getContext().MAX_RENDERBUFFER_SIZE)); if (Math.max(w, h) > step) throw new Error(`This picture is larger than this device can draw (${step} px)`);
    fills(v, P, w, h, STRIP); drawTo(out.getContext('2d'), v, P, w, h, u, { labels: v.labels });
    return out;
  }
  const ro = new ResizeObserver(() => current && show(current)); ro.observe(root);
  function dispose() {
    ro.disconnect(); clearTimeout(settle); cancelAnimationFrame(queued); current = null;
    treeMat?.card.uniforms.leaves.value.dispose(); scene.traverse(o => o.geometry?.dispose()); for (const m of [matModel, matCtx]) m?.uniforms.map.value.dispose();
    renderer.dispose(); renderer.forceContextLoss(); root.remove();
  }
  setLook(look);
  const api = { root, over, renderer, show, place, renderAt, setLook, setSurvey, dispose, land, frameMs: 0, get look() { return look; }, get colours() { return C; }, get view() { return current; } };
  return api;
}
export { PLANAR };
