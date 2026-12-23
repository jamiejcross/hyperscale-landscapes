// The Point Cloud look (brief: docs/pointcloud-style-prompt.md): the screen
// part, shared by the web app and the offline viewer. Built from what the
// scene already has (the model's height grid, the painted-route vectors, the
// bundle's props); nothing is fetched and nothing is printed.
//
//   terrain returns  points sampled from the heights, bright on slopes and ridges
//   filaments        contour lines on the surface (with the Contour lines option)
//   vegetation       green point clusters at the real trees (bundle props)
//   corridor         power lines, roads and rail as glowing lines (additive),
//                    with a soft sprite halo (no post-processing pass);
//                    pylons, poles and turbines as wireframe glyphs
//   markers          warm points along the site's application boundary
//   (no bounding box: JC, 2 Dec 2026)
//   strata           the slab walls' material (strataMaterial; used by scene.js)
//
// All colours, sizes and budgets come from PALETTES.pointcloud.pc (cfg).
import * as THREE from 'three';
import { samplePoints, surveyPoints, lodCount, niceStep, contourSegments, drapeLine, pointsAlong, latticeTower, poleGlyph, turbineGlyph,
  placeGlyph, tubeGlyph, treePoints, hexRGB } from './pointcloud-math.js';
import { spanPoints, clipSegment, yawForBearing } from './props-math.js';

const POINT_VS = `
  attribute vec3 pcol; attribute vec2 aux;
  uniform float dpr; uniform float sizeK;
  varying vec3 vCol; varying float vA;
  #include <fog_pars_vertex>
  void main() {
    vCol = pcol; vA = aux.y;
    vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
    gl_Position = projectionMatrix * mvPosition;
    gl_PointSize = max(1.0, aux.x * dpr * sizeK);
    #include <fog_vertex>
  }`;
const POINT_FS = `
  uniform float opacity; uniform float soft;
  varying vec3 vCol; varying float vA;
  #include <fog_pars_fragment>
  void main() {
    vec2 c = gl_PointCoord - 0.5; float r2 = dot(c, c);
    if (r2 > 0.25) discard;
    float a = soft > 0.5 ? exp(-r2 * 18.0) : 1.0;     // halo sprites: a gaussian; returns: crisp discs
    gl_FragColor = vec4(vCol, vA * a * opacity);
    #include <fog_fragment>
  }`;

function pointsMaterial({ soft = false, opacity = 1, sizeK = 1, additive = true } = {}) {
  return new THREE.ShaderMaterial({
    uniforms: THREE.UniformsUtils.merge([THREE.UniformsLib.fog, { dpr: { value: 1 }, sizeK: { value: sizeK }, opacity: { value: opacity }, soft: { value: soft ? 1 : 0 } }]),
    vertexShader: POINT_VS, fragmentShader: POINT_FS, fog: true,
    transparent: true, depthWrite: false, blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending,
  });
}
const glow = (colour, opacity) => new THREE.LineBasicMaterial({ color: colour, transparent: true, opacity, depthWrite: false, blending: THREE.AdditiveBlending, fog: true });
const segGeo = arr => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(arr, 3)); return g; };
function pointGeo(pos, col, aux) {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('pcol', new THREE.BufferAttribute(col, 3));
  g.setAttribute('aux', new THREE.BufferAttribute(aux, 2));
  return g;
}
// Points of one colour, size and alpha (halo sprites, markers).
function flatPoints(pos, colour, px, alpha, opts) {
  const n = pos.length / 3, c = hexRGB(colour), col = new Float32Array(n * 3), aux = new Float32Array(n * 2);
  for (let i = 0; i < n; i++) { col.set(c, 3 * i); aux[2 * i] = px; aux[2 * i + 1] = alpha; }
  return new THREE.Points(pointGeo(Float32Array.from(pos), col, aux), pointsMaterial(opts));
}

// grid, heights (mm, the model's height grid), zAt / waterAt (displayed ground
// and open water), vectors (painted-route vectors), props (bundle props
// section), trees (decodeTrees) or null, buildings: the buildings mesh's
// geometry or null, zTop: the model's highest point (mm).
export function createPointCloud({ grid, heights, zAt, waterAt = null, vectors = null, props = null, trees = null, survey = null, heightK = 1, buildings = null, zTop, cfg, budget = cfg.budget, seed = 1 }) {
  const t0 = performance.now();
  const group = new THREE.Group(); group.name = 'pointcloud';
  const { Wmm, Hmm, mmPerM } = grid, parts = {};
  const add = (k, o, order = 0) => { o.name = `pc-${k}`; o.renderOrder = order; o.frustumCulled = k !== 'terrain' && k !== 'trees'; group.add(o); parts[k] = o; return o; };

  // terrain returns (any prefix is an even sample: the LOD draws a prefix)
  // With the site's survey returns (decodeSurvey), those are the points, and the even scatter
  // is kept only for open water and for places the survey files leave out.
  const R = survey ? surveyPoints(survey, { grid, z: heights, zAt, mmPerM, heightK, cfg, max: budget, seed }) : null;
  const P = R ? R.ground : samplePoints({ grid, z: heights, zAt, waterAt, count: budget, seed, cfg });
  // (normal blending: dense returns must not add up to white; the glow is kept for the corridor)
  const terrain = add('terrain', new THREE.Points(pointGeo(P.pos, P.col, P.aux), pointsMaterial({ additive: false })), 2);

  if (R) {
    const rest = samplePoints({ grid, z: heights, zAt, waterAt, count: Math.min(budget, survey.count), seed, cfg, keep: (x, y) => survey.empty(x / mmPerM, y / mmPerM) });
    if (rest.pos.length) add('rest', new THREE.Points(pointGeo(rest.pos, rest.col, rest.aux), pointsMaterial({ additive: false })), 2);
    if (R.raised.pos.length) add('raised', new THREE.Points(pointGeo(R.raised.pos, R.raised.col, R.raised.aux), pointsMaterial({ additive: false })), 3);
  }

  // contour filaments
  const step = niceStep(Math.max(1e-3, zTop - Math.min(...sampleMin(heights))), cfg.contours);
  const cs = contourSegments(grid, heights, step, cfg.lift * 0.6);
  if (cs.length) add('contours', new THREE.LineSegments(segGeo(cs), glow(cfg.contour, cfg.contourAlpha)), 1);

  // vegetation
  let treeTotal = 0;
  if (R) {
    treeTotal = R.trees.pos.length / 3;
    if (treeTotal) add('trees', new THREE.Points(pointGeo(R.trees.pos, R.trees.col, R.trees.aux), pointsMaterial({ additive: false })), 3);
  } else if (trees?.count) {
    const T = treePoints(trees, { mmPerM, zAt, Wmm, Hmm, seed, cfg, max: Math.round(budget * cfg.treeShare) });
    treeTotal = T.pos.length / 3;
    if (treeTotal) {
      const aux = new Float32Array(treeTotal * 2);
      for (let i = 0; i < treeTotal; i++) { aux[2 * i] = cfg.treePx * (0.7 + 0.6 * ((i * 2654435761 >>> 0) % 1000) / 1000); aux[2 * i + 1] = cfg.treeAlpha; }
      add('trees', new THREE.Points(pointGeo(T.pos, T.col, aux), pointsMaterial({ additive: false })), 3);
    }
  }

  // corridor: roads (major brighter), rail, power lines
  const drape = (lines, filter = () => true) => { const out = []; for (const l of lines || []) if (filter(l)) out.push(...drapeLine(l.p, zAt, { step: 0.5, lift: cfg.lift * 2, Wmm, Hmm })); return out; };
  const major = /^(motorway|trunk|primary|secondary)/;
  const roadsMajor = drape(vectors?.roads, r => major.test(r.k || '')), roadsMinor = drape(vectors?.roads, r => !major.test(r.k || ''));
  if (roadsMajor.length) add('roadsMajor', new THREE.LineSegments(segGeo(roadsMajor), glow(cfg.majorRoad, cfg.majorRoadAlpha)), 4);
  if (roadsMinor.length) add('roadsMinor', new THREE.LineSegments(segGeo(roadsMinor), glow(cfg.minorRoad, cfg.minorRoadAlpha)), 4);
  const rail = drape(vectors?.rail);
  if (rail.length) add('rail', new THREE.LineSegments(segGeo(rail), glow(cfg.rail, cfg.railAlpha)), 4);
  // power: the wires between the supports where the bundle has them, else the OSM lines on the ground
  const sup = props?.supports || [];
  const at = new Map(sup.map(o => [`${Math.round(o.x * 2)},${Math.round(o.y * 2)}`, o]));
  const wires = [];
  for (const L of props?.lines || []) {
    const pts = L.xy.map(([xm, ym]) => {
      const o = at.get(`${Math.round(xm * 2)},${Math.round(ym * 2)}`), x = xm * mmPerM, y = ym * mmPerM;
      return [x, y, zAt(x, y) + (o ? o.height * 0.9 : 10) * mmPerM];
    });
    for (let k = 1; k < pts.length; k++) {
      const p = spanPoints(pts[k - 1], pts[k]);
      for (let j = 1; j < p.length; j++) { const c = clipSegment(p[j - 1], p[j], Wmm, Hmm); if (c) wires.push(...c[0], ...c[1]); }
    }
  }
  if (!wires.length) wires.push(...drape(vectors?.powerLines));
  if (wires.length) add('wires', new THREE.LineSegments(segGeo(wires), glow(cfg.wire, cfg.wireAlpha)), 6);
  // the soft halo: sprites along the wires and the major roads
  const haloPos = [...pointsAlong(wires, cfg.haloStepMm), ...(cfg.roadHalo ? pointsAlong(roadsMajor, cfg.haloStepMm * 2) : [])];
  if (haloPos.length) add('halo', flatPoints(haloPos, cfg.halo, cfg.haloPx, cfg.haloAlpha, { soft: true }), 5);
  const roadHaloFrom = pointsAlong(wires, cfg.haloStepMm).length / 3;     // halo points after this index belong to roads

  // wireframe glyphs: pylons, poles, turbines
  const tower = latticeTower(), pole = poleGlyph(), glyphs = { pylons: [], turbines: [] };
  const onPlate = (x, y) => x >= 0 && y >= 0 && x <= Wmm && y <= Hmm;
  for (const o of sup) {
    const x = o.x * mmPerM, y = o.y * mmPerM; if (!onPlate(x, y)) continue;
    glyphs.pylons.push(...placeGlyph(o.kind === 'pole' ? pole : tower, { x, y, z0: zAt(x, y), h: o.height * mmPerM, yaw: yawForBearing(o.bearing ?? 0) }));
  }
  for (const tb of props?.turbines || []) {
    const x = tb.x * mmPerM, y = tb.y * mmPerM; if (!onPlate(x, y)) continue;
    const hub = tb.hub_height * mmPerM;
    glyphs.turbines.push(...placeGlyph(tubeGlyph(turbineGlyph(tb.rotor_diameter / 2 / tb.hub_height), cfg.turbineTube), { x, y, z0: zAt(x, y), h: hub, yaw: yawForBearing(tb.bearing ?? 0) }));
  }
  if (glyphs.pylons.length) add('pylons', new THREE.LineSegments(segGeo(glyphs.pylons), glow(cfg.glyph, cfg.glyphAlpha)), 6);
  if (glyphs.turbines.length) add('turbines', new THREE.LineSegments(segGeo(glyphs.turbines), glow(cfg.glyph, cfg.glyphAlpha)), 6);

  // building edges (the bodies are dark, from the scene's materials, and hide the returns behind them)
  if (buildings) {
    const e = new THREE.EdgesGeometry(buildings, 25);
    add('buildingEdges', new THREE.LineSegments(e, glow(cfg.buildingEdge, cfg.buildingEdgeAlpha)), 4);
  }

  // site markers: warm points along the application boundary (setBoundary)
  let markers = null;
  function setBoundary(rings, on) {
    if (markers) { group.remove(markers); markers.geometry.dispose(); markers.material.dispose(); markers = null; parts.markers = null; }
    if (!on || !rings?.length) return;
    const pts = [];
    for (const r of rings) {
      const seg = [];
      for (let i = 0; i < r.length; i += 2) { const j = (i + 2) % r.length; seg.push(r[i], r[i + 1], zAt(r[i], r[i + 1]) + cfg.lift * 3, r[j], r[j + 1], zAt(r[j], r[j + 1]) + cfg.lift * 3); }
      pts.push(...pointsAlong(seg, cfg.markerStepMm));
    }
    if (pts.length) markers = add('markers', flatPoints(pts, cfg.marker, cfg.markerPx, 1, {}), 8);
  }

  // What is shown (the layer rows): terrain, trees, roads, rail, transmission, generation, buildings; contours (the option).
  let show = {};
  function setShown(s) {
    show = s;
    const v = (k, on) => { if (parts[k]) parts[k].visible = on; };
    v('terrain', s.terrain !== false); v('contours', s.terrain !== false && !!s.contours);
    v('trees', s.trees !== false); v('rest', s.terrain !== false); v('raised', s.buildings !== false);
    v('roadsMajor', s.roads !== false); v('roadsMinor', s.roads !== false); v('rail', s.rail !== false);
    v('wires', s.transmission !== false); v('pylons', s.transmission !== false && s.pylons !== false);
    v('turbines', s.generation !== false && s.turbines !== false);
    v('buildingEdges', s.buildings !== false);
    if (parts.halo) {   // the halo follows the wires and the roads it belongs to
      const n = parts.halo.geometry.attributes.position.count;
      const a = s.transmission !== false ? 0 : roadHaloFrom, b = s.roads !== false ? n : roadHaloFrom;
      parts.halo.geometry.setDrawRange(a, Math.max(0, b - a)); parts.halo.visible = b > a;
    }
  }

  // Per frame: the LOD (how many returns to draw) and the pixel ratio for point sizes.
  const tmp = new THREE.Vector2();
  let drawn = budget;
  function update(camera, renderer, target) {
    const dpr = renderer.getPixelRatio(), hPx = renderer.getDrawingBufferSize(tmp).y;
    const dist = camera.position.distanceTo(target) || 1;
    const pxPerMm = hPx / (2 * dist * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)));
    drawn = lodCount({ Wmm, Hmm, pxPerMm, spacingPx: cfg.spacingPx, min: cfg.minPoints, max: budget });
    const share = drawn / budget;
    if (R) for (const k of ['terrain', 'trees', 'rest', 'raised']) { if (parts[k]) parts[k].geometry.setDrawRange(0, Math.ceil(parts[k].geometry.attributes.position.count * share)); }
    else terrain.geometry.setDrawRange(0, drawn);
    if (parts.trees && !R) parts.trees.geometry.setDrawRange(0, Math.max(Math.min(treeTotal, 2000), Math.round(treeTotal * drawn / budget)));
    group.traverse(o => { if (o.material?.uniforms?.dpr) o.material.uniforms.dpr.value = dpr; });
  }

  function dispose() {
    group.traverse(o => { o.geometry?.dispose(); o.material?.dispose(); });
    group.removeFromParent();
  }
  const stats = { points: R ? Math.min(budget, survey.count) : budget, survey: !!R, trees: treeTotal, contourStepMm: step, wireSegments: wires.length / 6, pylonGlyphs: sup.length, buildMs: Math.round(performance.now() - t0) };
  return { group, parts, update, setShown, setBoundary, dispose, stats, get drawn() { return drawn; }, budget };
}
function sampleMin(z) { let m = Infinity; for (const v of z) if (v < m) m = v; return [m]; }

// The slab walls: thin, even strata, following the terrain profile at the top
// edge and flattening toward the base. topZ: a vertex attribute (the ground
// height above each wall vertex). map: the geology walls' texture or null:
// where given, its units vary the line spacing and tint (still monochrome).
export function strataMaterial(cfg, { zBase = 0, map = null } = {}) {
  return new THREE.ShaderMaterial({
    uniforms: THREE.UniformsUtils.merge([THREE.UniformsLib.fog, {
      N: { value: cfg.strata }, zBase: { value: zBase }, base: { value: new THREE.Color(cfg.strataBase) }, lineCol: { value: new THREE.Color(cfg.strataLine) },
      alpha: { value: cfg.strataAlpha }, map: { value: map }, useMap: { value: map ? 1 : 0 },
    }]),
    vertexShader: `
      attribute float topZ;
      varying float vZ; varying float vTop; varying vec2 vUv;
      #include <fog_pars_vertex>
      void main() {
        vZ = position.z; vTop = topZ; vUv = uv;
        vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
        gl_Position = projectionMatrix * mvPosition;
        #include <fog_vertex>
      }`,
    fragmentShader: `
      uniform float N; uniform float zBase; uniform vec3 base; uniform vec3 lineCol; uniform float alpha;
      uniform sampler2D map; uniform float useMap;
      varying float vZ; varying float vTop; varying vec2 vUv;
      #include <fog_pars_fragment>
      void main() {
        float f = clamp((vZ - zBase) / max(vTop - zBase, 0.001), 0.0, 1.0);
        float n = N, tint = 1.0;
        if (useMap > 0.5) {
          float l = dot(texture2D(map, vUv).rgb, vec3(0.299, 0.587, 0.114));
          n = N * (0.7 + 0.6 * l); tint = 0.65 + 0.7 * l;
        }
        float x = f * n, w = max(fwidth(x), 1e-4);
        float line = 1.0 - smoothstep(0.0, 1.3 * w, abs(fract(x + 0.5) - 0.5));
        vec3 c = mix(base, lineCol * tint * (0.35 + 0.65 * f), line * alpha);
        gl_FragColor = vec4(c, 1.0);
        #include <fog_fragment>
      }`,
    fog: true,
  });
}
