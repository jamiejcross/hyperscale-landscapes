// Richer light: sunlight, shade and water reflections worked out from the
// model already on screen (nothing extra to download; screen only, never printed).
//
// 1. The model's top surface is drawn once from above: a height map and a small
//    colour map.
// 2. For each sun position a few passes find, for every map cell, the height
//    below which a point there is in shadow, and how far away the thing casting
//    it is. The distance sets how soft the shadow's edge is.
// 3. "Rich" light adds: open sky seen from each spot (once per model), sunlight
//    bounced off nearby ground (once per sun position), and reflections in water,
//    found by following each reflected ray across the height map.
// Heights are kept in scene units from the middle of the model's range, so half
// floats hold them to about 0.1 m. Everything counts as solid down to the ground,
// so the shade under trees is slightly too large; turbine rotors are left out.
// Materials are changed one by one (attach), so other renderers keep three's own shaders.
import * as THREE from 'three';

const VERT = 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';
const HEAD = 'precision highp float; precision highp sampler2D; varying vec2 vUv;\n';
const HEIGHT_VERT = `uniform float mid; varying float vY; void main(){ vec4 p = vec4(position, 1.0);
#ifdef USE_INSTANCING
  p = instanceMatrix * p;
#endif
  p = modelMatrix * p; vY = p.y - mid; gl_Position = projectionMatrix * viewMatrix * p; }`;

// r: shadow height, g: distance to what casts it
const SHADOW = HEAD + `uniform sampler2D src; uniform vec2 stepUv; uniform float drop, stride; uniform int first;
void main(){ vec2 m = first == 1 ? vec2(-1e3, 0.0) : texture2D(src, vUv).rg;
  for (int i = 1; i < 16; i++) { float k = float(i); vec2 q = vUv + stepUv * k;
    if (q.x < 0.0 || q.y < 0.0 || q.x > 1.0 || q.y > 1.0) break;
    vec2 s = texture2D(src, q).rg; float h = s.r - drop * k;
    if (h > m.r) m = vec2(h, (first == 1 ? 0.0 : s.g) + stride * k); }
  gl_FragColor = vec4(m, 0.0, 1.0); }`;
// r: share of the sky open above this spot, g: typical height of what closes it in
const SKY = HEAD + `uniform sampler2D src; uniform vec2 metre; uniform float unit;
void main(){ float h0 = texture2D(src, vUv).r, open = 0.0, tall = 0.0;
  for (int a = 0; a < 12; a++) { float t = (float(a) + 0.5) * 0.5235988, sn = 0.0, top = h0; vec2 d = vec2(cos(t), sin(t)) * metre;
    float r = 2.0;
    for (int i = 0; i < 9; i++) { float h = texture2D(src, vUv + d * r).r, dh = h - h0, e = dh / sqrt(dh * dh + r * r * unit * unit);
      if (e > sn) { sn = e; top = h; } r *= 1.6; }
    open += 1.0 - sn * sn; tall += top; }
  gl_FragColor = vec4(open / 12.0, tall / 12.0, 0.0, 1.0); }`;
// sunlight leaving the ground and roofs, averaged over the surroundings
const BOUNCE = HEAD + `uniform sampler2D src, shadow, colour; uniform vec2 metre; uniform float bias, up;
void main(){ vec3 c = vec3(0.0);
  for (int i = 0; i < 24; i++) { float k = float(i) + 0.5, r = 16.0 * sqrt(k / 24.0), t = k * 2.3999632;
    vec2 q = vUv + vec2(cos(t), sin(t)) * r * metre;
    c += texture2D(colour, q).rgb * step(texture2D(shadow, q).r, texture2D(src, q).r + bias); }
  gl_FragColor = vec4(c / 24.0 * up, 1.0); }`;

const FN = `
uniform highp sampler2D stMap, stHeight, stSky, stBounce, stColour, stWet;
uniform vec4 stBox; uniform vec2 stSize; uniform float stOn, stBias, stUnit, stSoft, stMid;
vec3 stWorld(vec3 viewPos){ return (inverse(viewMatrix) * vec4(viewPos, 1.0)).xyz; }
vec2 stUv(vec3 w){ return vec2((w.x - stBox.x) / stBox.z, (stBox.y + stBox.w - w.z) / stBox.w); }
bool stIn(vec2 uv){ return uv.x > 0.0 && uv.y > 0.0 && uv.x < 1.0 && uv.y < 1.0; }
vec3 stOff(vec3 w, vec3 nView, float cells){ w.xz += (vec4(nView, 0.0) * viewMatrix).xz * cells * stBox.z / stSize.x; return w; }   // clear of the surface's own cell
float stLit(vec3 viewPos, vec3 n){
  vec3 w = stOff(stWorld(viewPos), n, 1.5); vec2 uv = stUv(w), o = 1.0 / stSize; w.y += stBias - stMid;
  if (!stIn(uv)) return 1.0;
  // how far off is whatever shades this neighbourhood?
  float d = 0.0, c = 0.0;
  for (int i = 0; i < 9; i++) { float k = float(i), t = k * 2.3999632; vec2 s = texture2D(stMap, uv + vec2(cos(t), sin(t)) * sqrt(k / 8.0) * 5.0 * o).rg;
    float in_ = step(w.y, s.r); d += in_ * s.g; c += in_; }
  if (c < 0.5) return 1.0;
  d /= c;
  float cell = stBox.z / stSize.x, r = clamp(d * stSoft / cell, 0.8, 6.0), lit = 0.0;
  for (int i = 0; i < 16; i++) { float k = float(i) + 0.5, t = k * 2.3999632; vec2 s = texture2D(stMap, uv + vec2(cos(t), sin(t)) * sqrt(k / 16.0) * r * o).rg;
    float m = max(s.g * stSoft, stBias * 0.5); lit += smoothstep(-m, m, w.y - s.r); }
  return lit / 16.0;
}
// sky light held back by the surroundings, plus sunlight bounced up on to walls
vec3 stAmbient(vec3 sky, vec3 viewPos, vec3 n){
  float ny = (vec4(n, 0.0) * viewMatrix).y; vec3 w = stOff(stWorld(viewPos), n, 2.5); vec2 uv = stUv(w); w.y -= stMid;
  if (!stIn(uv)) return sky;
  vec2 s = texture2D(stSky, uv).rg; float g = texture2D(stHeight, uv).r;
  float open = mix(s.r, 1.0, clamp((w.y - g) / max(s.g - g, 3.0 * stUnit), 0.0, 1.0));
  return sky * mix(0.35, 1.05, open) + texture2D(stBounce, uv).rgb * (0.5 - 0.5 * ny) * 1.5;
}
float stN(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  #define STH(q) fract(sin(dot(q, vec2(127.1, 311.7))) * 43758.5453)
  return mix(mix(STH(i), STH(i + vec2(1, 0)), f.x), mix(STH(i + vec2(0, 1)), STH(i + vec2(1, 1)), f.x), f.y); }
vec3 stWater(vec3 base, vec3 viewPos){
  vec3 w = stWorld(viewPos), v = normalize(w - cameraPosition); vec2 q = w.xz / stUnit;
  float a = stN(q * vec2(0.22, 0.6)) - 0.5, b = stN(q * vec2(0.5, 0.17) + 9.0) - 0.5;      // broad strokes, not photographic ripples
  vec3 r = reflect(v, normalize(vec3(a * 0.10, 1.0, b * 0.10))); r.y = max(r.y, 0.02);
  vec3 c = mix(vec3(0.34, 0.42, 0.46), vec3(0.11, 0.21, 0.32), smoothstep(0.0, 0.6, r.y));
  float t = 2.5 * stUnit;
  for (int i = 0; i < 30; i++) { vec3 p = w + r * t; vec2 uv = stUv(p); if (!stIn(uv)) break;
    if (texture2D(stHeight, uv).r > p.y - stMid + 0.5 * stUnit) { c = texture2D(stColour, uv).rgb * 0.36; break; } t *= 1.17; }
  float f = mix(0.35, 0.85, pow(1.0 - clamp(-v.y, 0.0, 1.0), 2.0));
  return mix(base, c * (0.75 + 0.6 * dot(base, vec3(0.6))), f);
}
`;

// three's own light loop with our shade in place of the shadow map (which stays for when richer light is off).
let chunk = null;
function lightChunk() {
  if (chunk) return chunk;
  const was = THREE.ShaderChunk.lights_fragment_begin, own = /directLight\.color \*= \( directLight\.visible && receiveShadow \) \? getShadow\( directionalShadowMap[^;]*;/;
  if (!own.test(was)) throw new Error('richer light: three.js shader text not found');
  return chunk = was.replace(own, all => `if (stOn > 0.5) { if (receiveShadow) directLight.color *= stLit(-vViewPosition, geometryNormal) * smoothstep(-0.04, 0.12, dot(geometryNormal, directLight.direction)); } else { ${all} }`)
    + '\n#if defined( RE_IndirectDiffuse )\nif (receiveShadow && stOn > 0.5) irradiance = stAmbient(irradiance, -vViewPosition, geometryNormal);\n#endif\n';
}

// unit: scene units per metre. soft: how fast shadow edges widen with distance (the real sun: 0.0047).
export function createSunTrace(renderer, { cellsAcross = 3200, soft = 0.0145 } = {}) {
  if (!renderer.extensions.has('EXT_color_buffer_float') && !renderer.extensions.has('EXT_color_buffer_half_float')) return null;   // too old: the shadow map stays
  const tex = () => ({ value: null });
  const U = { stMap: tex(), stHeight: tex(), stSky: tex(), stBounce: tex(), stColour: tex(), stWet: tex(), stBox: { value: new THREE.Vector4() }, stSize: { value: new THREE.Vector2(1, 1) },
    stOn: { value: 0 }, stBias: { value: 0 }, stUnit: { value: 1 }, stSoft: { value: soft }, stMid: { value: 0 } };
  const heightMat = new THREE.ShaderMaterial({ vertexShader: HEIGHT_VERT, side: THREE.DoubleSide, uniforms: { mid: U.stMid },
    fragmentShader: 'varying float vY; void main(){ gl_FragColor = vec4(vY, 0.0, 0.0, 1.0); }' });
  const flat = (fragmentShader, u) => new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader, depthTest: false, depthWrite: false, uniforms: Object.fromEntries(Object.entries(u).map(([k, value]) => [k, { value }])) });
  const shadow = flat(SHADOW, { src: null, stepUv: new THREE.Vector2(), drop: 0, stride: 0, first: 0 });
  const sky = flat(SKY, { src: null, metre: new THREE.Vector2(), unit: 1 });
  const bounce = flat(BOUNCE, { src: null, shadow: null, colour: null, metre: new THREE.Vector2(), bias: 0, up: 1 });
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), shadow); quad.frustumCulled = false;
  const qs = new THREE.Scene(); qs.add(quad); const qc = new THREE.Camera();
  let height = null, a = null, b = null, skyT = null, bounceT = null, colourT = null, W = 0, H = 0, box = null, cell = 0, unit = 1, key = '', stats = {}, cam = null;
  const rt = (w, h, format, linear, depthBuffer = false) => { const f = linear ? THREE.LinearFilter : THREE.NearestFilter;
    return new THREE.WebGLRenderTarget(w, h, { type: THREE.HalfFloatType, format, minFilter: f, magFilter: f, depthBuffer, generateMipmaps: false }); };
  function run(mat, to) { const keep = renderer.getRenderTarget(), ac = renderer.autoClear; renderer.autoClear = false; quad.material = mat;
    renderer.setRenderTarget(to); renderer.render(qs, qc); renderer.setRenderTarget(keep); renderer.autoClear = ac; }

  // What casts shade: everything drawn that casts a shadow, less what turns (rotors).
  const casts = o => o.isMesh && o.castShadow && !o.userData.noTrace;
  // Draw only what casts, from above, with everything put back afterwards.
  function fromAbove(scene, target, override, clear) {
    const off = [];
    scene.traverse(o => { if ((o.isMesh || o.isLine || o.isPoints || o.isSprite) && !casts(o)) { off.push([o, o.layers.mask]); o.layers.mask = 0; } });
    const keep = [renderer.getRenderTarget(), scene.background, scene.overrideMaterial, renderer.getClearAlpha(), renderer.autoClear, scene.fog, renderer.shadowMap.autoUpdate, renderer.shadowMap.needsUpdate], col = renderer.getClearColor(new THREE.Color()).clone();
    scene.background = null; scene.fog = null; renderer.autoClear = true; renderer.shadowMap.autoUpdate = renderer.shadowMap.needsUpdate = false;
    renderer.setRenderTarget(target); renderer.setClearColor(clear, 1); scene.overrideMaterial = override; renderer.clear(); renderer.render(scene, cam);
    renderer.setRenderTarget(keep[0]); scene.background = keep[1]; scene.overrideMaterial = keep[2]; renderer.setClearColor(col, keep[3]); renderer.autoClear = keep[4]; scene.fog = keep[5];
    renderer.shadowMap.autoUpdate = keep[6]; renderer.shadowMap.needsUpdate = keep[7];
    off.forEach(([o, m]) => { o.layers.mask = m; });
  }
  // The heights. w, d: the model's size in scene units, centred on the origin; u: scene units per metre.
  function setModel(scene, root, { w, d, u }) {
    scene.updateMatrixWorld(true);
    box = new THREE.Box3(); const b1 = new THREE.Box3();
    root.traverseVisible(o => { if (!casts(o)) return; if (o.isInstancedMesh) { o.computeBoundingBox(); b1.copy(o.boundingBox); } else { o.geometry.computeBoundingBox(); b1.copy(o.geometry.boundingBox); } box.union(b1.applyMatrix4(o.matrixWorld)); });
    if (box.isEmpty()) return false;
    unit = u; cell = Math.max(w, d) / Math.min(cellsAcross, renderer.capabilities.maxTextureSize);
    const nw = Math.round(w / cell), nh = Math.round(d / cell);
    if (!height || nw !== W || nh !== H) {
      free(); W = nw; H = nh;
      height = rt(W, H, THREE.RedFormat, false, true); a = rt(W, H, THREE.RGFormat); b = rt(W, H, THREE.RGFormat);
      const q = k => [Math.round(W * k), Math.round(H * k)];
      skyT = rt(...q(0.4), THREE.RGFormat, true); bounceT = rt(...q(0.2), THREE.RGBAFormat, true); colourT = rt(...q(0.4), THREE.RGBAFormat, true, true);
    }
    const hi = box.max.y + 10, lo = Math.min(box.min.y, 0);
    cam = new THREE.OrthographicCamera(-w / 2, w / 2, d / 2, -d / 2, 1, hi - lo + 20);
    cam.position.set(0, hi, 0); cam.up.set(0, 0, -1); cam.lookAt(0, 0, 0); cam.layers.enableAll(); cam.updateMatrixWorld(true);
    U.stMid.value = (lo + box.max.y) / 2; U.stUnit.value = u; U.stBias.value = 0.3 * u; sky.uniforms.unit.value = u; bounce.uniforms.bias.value = 0.3 * u;
    fromAbove(scene, height, heightMat, new THREE.Color().setRGB(lo - U.stMid.value, 0, 0));
    sky.uniforms.src.value = height.texture; sky.uniforms.metre.value.set(u / w, u / d); run(sky, skyT);
    U.stBox.value.set(-w / 2, -d / 2, w, d); U.stSize.value.set(W, H); key = '';
    U.stHeight.value = height.texture; U.stSky.value = skyT.texture; U.stBounce.value = bounceT.texture; U.stColour.value = colourT.texture;
    return true;
  }
  // Plain colours from above, in even light with no sun, for the bounced light and the reflections.
  function setColours(scene) {
    const lights = [], on = U.stOn.value; U.stOn.value = 0;
    scene.traverse(o => { if (o.isMesh && o.receiveShadow) for (const m of [].concat(o.material)) attach(m);
      if (o.isHemisphereLight || o.isDirectionalLight) lights.push([o, o.intensity, o.color.clone(), o.groundColor?.clone()]); });
    lights.forEach(([l]) => { if (l.isHemisphereLight) { l.intensity = Math.PI; l.color.set(1, 1, 1); l.groundColor.set(1, 1, 1); } else l.intensity = 0; });
    U.stColour.value = null;             // a material cannot read the picture it is being drawn into
    fromAbove(scene, colourT, null, new THREE.Color(0));
    U.stColour.value = colourT.texture;
    lights.forEach(([l, i, c, g]) => { l.intensity = i; l.color.copy(c); if (g) l.groundColor.copy(g); });
    U.stOn.value = on; key = '';
  }
  function free() { [height, a, b, skyT, bounceT, colourT].forEach(t => t?.dispose()); height = a = b = skyT = bounceT = colourT = null; W = H = 0; U.stOn.value = 0; }
  // userData.flat: each face takes its own direction (the toon material has no flatShading, and shared normals make flat roofs look rounded).
  // The land's materials (userData.water) have reflections wherever the water map (U.stWet) says so.
  function attach(m) {
    if (m.userData.st || !(m.isMeshToonMaterial || m.isMeshLambertMaterial)) return; m.userData.st = true;
    const prev = m.onBeforeCompile, own = Object.prototype.hasOwnProperty.call(m, 'customProgramCacheKey') ? m.customProgramCacheKey() : prev.toString(), water = !!m.userData.water, flat = !!m.userData.flat;
    m.onBeforeCompile = (sh, r) => { prev.call(m, sh, r); Object.assign(sh.uniforms, U);
      sh.fragmentShader = sh.fragmentShader.replace('#include <lights_pars_begin>', `${FN}\n#include <lights_pars_begin>`).replace('#include <lights_fragment_begin>', lightChunk);
      if (flat) sh.fragmentShader = sh.fragmentShader.replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\nif (stOn > 0.5) normal = normalize(cross(dFdx(vViewPosition), dFdy(vViewPosition)));');
      if (water) sh.fragmentShader = sh.fragmentShader.replace('#include <opaque_fragment>', `
        float wet = stOn > 0.5 ? texture2D(stWet, stUv(stWorld(-vViewPosition))).r : 0.0;
        if (wet > 0.0) outgoingLight = mix(outgoingLight, stWater(outgoingLight, -vViewPosition), wet);
        #include <opaque_fragment>`); };
    m.customProgramCacheKey = () => `st-${water}-${flat}-${own}`; m.needsUpdate = true;
  }
  // sun: unit vector towards the sun. A few short passes, only when it moves.
  function setSun(sun) {
    if (!height) return false;
    const k = sun.toArray().map(v => v.toFixed(4)).join(); if (k === key) return false; key = k;
    const hz = Math.hypot(sun.x, sun.z);
    if (sun.y <= 0.005 || hz < 1e-4) { U.stOn.value = 0; return true; }
    const dx = sun.x / hz, dz = sun.z / hz, tan = sun.y / hz, w = U.stBox.value.z, d = U.stBox.value.w;
    const reach = Math.min((box.max.y - Math.min(box.min.y, 0)) / tan / cell, Math.hypot(W, H));
    let src = height, dst = a, n = 0, span = 1; const P = shadow.uniforms;
    for (;;) {
      P.src.value = src.texture; P.first.value = n === 0 ? 1 : 0; P.stepUv.value.set(dx * cell * span / w, -dz * cell * span / d);
      P.drop.value = tan * cell * span; P.stride.value = cell * span * Math.hypot(1, tan); run(shadow, dst); n++;
      src = dst; dst = dst === a ? b : a; span *= n === 1 ? 15 : 16;
      if (span >= reach || n > 4) break;
    }
    U.stMap.value = src.texture; U.stOn.value = 1; stats = { W, H, passes: n, reach: Math.round(reach) };
    { const B = bounce.uniforms; B.src.value = height.texture; B.shadow.value = src.texture; B.colour.value = colourT.texture; B.up.value = Math.min(1, 0.35 + sun.y); B.metre.value.set(unit / w, unit / d); run(bounce, bounceT); }
    return true;
  }
  return { attach, setModel, setColours, setSun, free, uniforms: U, casts, get on() { return U.stOn.value > 0.5; }, set on(v) { U.stOn.value = v && height ? 1 : 0; key = ''; },
    get stats() { return stats; }, get target() { return U.stMap.value === a?.texture ? a : b; }, get bounce() { return bounceT; } };
}
