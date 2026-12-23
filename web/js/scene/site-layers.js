// The site layers on the model (rows from site-layers-math.js siteRows):
// outlines with a light hatch, class drapes, edge arrows, category pins and
// floating labels. Outlines and drapes are painted into the land drape, so
// they lie on the terrain in every look; the pins are record pins. Hatches,
// arrows and pins are symbols (SCHEMATIC). Screen only: never printed.
import * as THREE from 'three';
import { heightSampler } from './props-math.js';
import { anchorPoint, ringsMm, splitEdgeRuns } from './water-supply-math.js';
import { createFloatingLabels, edgeArrow } from './floating-labels.js';
import { createRecordPins } from './record-pins.js';
import { cellsOf, nearestEdges, siteLabels, sitePinLayers, yearOf } from './site-layers-math.js';

export const SITE_STYLE = { line: 3.4, dash: [9, 6], hatch: 17, hatchWidth: 1.8, hatchAlpha: 0.7, arrow: 22, drapeOpacity: 0.7 };   // px on a 1024 px drape

export function createSiteLayers({ rows, grid, heights, terrain, ink = '#221d18', onReady = () => {} }) {
  const mmPerM = grid.mmPerM, zAt = heightSampler(grid, heights);
  const group = new THREE.Group(); group.name = 'site-layers';
  const shown = new Set(), byId = Object.fromEntries(rows.map(r => [r.id, r])), opacity = {};
  const outlines = {}, drapes = {}, pictures = {}, cells = {};
  for (const row of rows) {
    if (row.data?.raster) { drapes[row.id] = []; pictures[row.id] = { rec: row.data.raster, img: null, crisp: true }; opacity[row.id] = row.opacity ?? SITE_STYLE.drapeOpacity; } else if (row.data?.image) { drapes[row.id] = []; pictures[row.id] = { rec: row.data.image, img: null }; opacity[row.id] = row.opacity ?? SITE_STYLE.drapeOpacity; } else if (row.data?.grid) {      // measured cells, drawn as the squares they are
      drapes[row.id] = []; cells[row.id] = { data: row.data, colour: Object.fromEntries(row.classes.map(c => [c.c, c.colour])) }; opacity[row.id] = SITE_STYLE.drapeOpacity;
    } else if (row.kind === 'drape') {
      const colour = Object.fromEntries((row.classes || row.data.legend).map(c => [c.c, c.colour]));
      drapes[row.id] = row.data.classes.map(c => ({ colour: colour[c.c], parts: ringsMm(c, mmPerM) }));
      opacity[row.id] = SITE_STYLE.drapeOpacity;
    } else outlines[row.id] = row.areas.filter(a => a.clip?.length).map(a => ({ a, t: row.types.find(t => t.id === a.type), parts: ringsMm(a, mmPerM) }));
  }
  // labels: one set for all rows, so none overlap across rows
  const items = rows.flatMap(row => siteLabels(row).map(L => {
    const [x, y] = L.area ? anchorPoint(ringsMm(L.area, mmPerM)) : L.app.map(v => v * mmPerM);
    return { x, y, z: zAt(x, y), title: L.title, note: L.note, colour: L.colour, row: row.id };
  }));
  const labels = createFloatingLabels({ items, terrain, ink, name: 'site-labels' });
  labels.filter(() => false); group.add(labels.group);
  const pinLayers = sitePinLayers(rows);
  const pins = pinLayers.length ? createRecordPins({ layers: pinLayers, bundle: null, grid, heights, ink }) : null;
  if (pins) group.add(pins.group);

  // A drape that is a picture (a historic map): loaded when first switched on.
  let gone = false;
  function loadPicture(id) {
    const p = pictures[id];
    if (!p || p.img || p.asked) return;
    p.asked = true;
    const img = new Image();
    img.onload = () => { if (!gone) { p.img = img; onReady(); } };
    img.onerror = () => { p.asked = false; console.warn(`The picture for ${id} could not be loaded.`); };
    img.src = p.rec.data || `data/sites/${p.rec.file}`;
  }

  const frame = (g, { Wmm, Hmm }) => ({ px: g.canvas.width / 1024, X: x => x / Wmm * g.canvas.width, Y: y => (1 - y / Hmm) * g.canvas.height });
  const trace = (g, part, X, Y) => { g.beginPath(); for (const r of part) { g.moveTo(X(r[0]), Y(r[1])); for (let i = 2; i < r.length; i += 2) g.lineTo(X(r[i]), Y(r[i + 1])); g.closePath(); } };

  function paintUnder(g, size) {
    for (const id of shown) {
      if (!drapes[id]) continue;
      const { X, Y } = frame(g, size);
      g.save(); g.globalAlpha = opacity[id];
      const p = pictures[id];
      if (p?.img) { const [x0, y0, x1, y1] = p.rec.app.map(v => v * mmPerM); g.imageSmoothingEnabled = !p.crisp; g.drawImage(p.img, X(x0), Y(y1), X(x1) - X(x0), Y(y0) - Y(y1)); g.imageSmoothingEnabled = true; }
      if (cells[id]) for (const k of cellsOf(cells[id].data)) {     // whole pixels, so neighbours neither overlap nor part
        const x0 = Math.round(X(k.x * mmPerM)), x1 = Math.round(X((k.x + k.w) * mmPerM)), y0 = Math.round(Y(k.y * mmPerM)), y1 = Math.round(Y((k.y - k.h) * mmPerM));
        g.fillStyle = cells[id].colour[k.c]; g.fillRect(x0, y0, x1 - x0, y1 - y0);
      }
      for (const { colour, parts } of drapes[id]) for (const part of parts) { trace(g, part, X, Y); g.fillStyle = colour; g.fill('evenodd'); }
      g.restore();
    }
  }
  // The pictures that reach past the model (visibility), on one tile of the detail ring: r, the tile in model mm; K, px per mm.
  function paintRing(g, r, K) {
    for (const id of shown) {
      const p = pictures[id]; if (!p?.crisp || !p.img) continue;
      const [x0, y0, x1, y1] = p.rec.app.map(v => v * mmPerM);
      g.save(); g.globalAlpha = opacity[id]; g.imageSmoothingEnabled = false; g.drawImage(p.img, (x0 - r.x0) * K, (r.y1 - y1) * K, (x1 - x0) * K, (y1 - y0) * K); g.restore();
    }
  }
  const ringKey = () => { const on = [...shown].filter(id => pictures[id]?.crisp && pictures[id].img).map(id => [id, opacity[id]]); return on.length ? on : null; };
  // The hatch inside a part: lines, a grid or dots across its box, clipped to it.
  function hatch(g, part, t, X, Y, px) {
    if (!t.hatch || t.hatch === 'none') return;
    const xs = [], ys = [];
    for (let i = 0; i < part[0].length; i += 2) { xs.push(X(part[0][i])); ys.push(Y(part[0][i + 1])); }
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys), s = SITE_STYLE.hatch * px;
    g.save(); trace(g, part, X, Y); g.clip('evenodd');
    g.globalAlpha = SITE_STYLE.hatchAlpha; g.strokeStyle = g.fillStyle = t.colour; g.lineWidth = SITE_STYLE.hatchWidth * px;
    const from = v => Math.floor(v / s) * s;        // on one lattice, so neighbours line up
    g.beginPath();
    const has = (...k) => k.includes(t.hatch), h = y1 - y0;
    if (has('horizontal', 'grid')) for (let y = from(y0); y <= y1; y += s) { g.moveTo(x0, y); g.lineTo(x1, y); }
    if (has('vertical', 'grid')) for (let x = from(x0); x <= x1; x += s) { g.moveTo(x, y0); g.lineTo(x, y1); }
    if (has('diag', 'cross')) for (let c = from(x0 + y0); c <= x1 + y1; c += s * 1.4) { g.moveTo(c - y0, y0); g.lineTo(c - y1, y1); }
    if (has('back', 'cross')) for (let c = from(x0 - y1); c <= x1 - y0; c += s * 1.4) { g.moveTo(c + y0, y0); g.lineTo(c + y0 + h, y1); }
    g.stroke();
    if (has('dots')) for (let y = from(y0), k = Math.round(y / s); y <= y1; y += s, k++) for (let x = from(x0) + (k % 2 ? s / 2 : 0); x <= x1; x += s) { g.beginPath(); g.arc(x, y, 2.4 * px, 0, 7); g.fill(); }
    g.restore();
  }
  function paintOver(g, size) {
    for (const row of rows) {
      if (!shown.has(row.id) || !outlines[row.id]) continue;
      const { X, Y, px } = frame(g, size);
      g.save(); g.lineJoin = g.lineCap = 'round';
      for (const { t, parts } of outlines[row.id]) for (const part of parts) {
        hatch(g, part, t, X, Y, px);
        g.strokeStyle = t.colour; g.lineWidth = SITE_STYLE.line * px;
        for (const r of part) for (const run of splitEdgeRuns(r, size.Wmm, size.Hmm)) {
          g.setLineDash(run.edge ? SITE_STYLE.dash.map(v => v * px) : []);
          g.beginPath(); g.moveTo(X(run.p[0]), Y(run.p[1])); for (let i = 2; i < run.p.length; i += 2) g.lineTo(X(run.p[i]), Y(run.p[i + 1])); g.stroke();
        }
      }
      g.setLineDash([]);
      const at = [], arrow = (app, bearing, colour) => {      // one arrow where several would overlap
        const x = X(app[0] * mmPerM), y = Y(app[1] * mmPerM);
        if (at.some(([a, b]) => Math.hypot(a - x, b - y) < SITE_STYLE.arrow * px)) return;
        at.push([x, y]); edgeArrow(g, x, y, bearing, px, { length: SITE_STYLE.arrow, colour });
      };
      for (const { a, t } of outlines[row.id]) if (a.continues) arrow(a.continues.app, a.continues.bearing, t.colour);
      for (const e of nearestEdges(row)) arrow(e.app, e.bearing, row.types.find(t => t.id === e.type).colour);
      g.restore();
    }
  }
  function setRow(id, on) {
    if (!byId[id]) return;
    if (on && drapes[id]) { clearDrape(); loadPicture(id); }
    if (on) shown.add(id); else shown.delete(id);
    labels.filter(i => shown.has(items[i].row)); pins?.setLayer(id, on);
  }
  function clearDrape() { for (const id of Object.keys(drapes)) shown.delete(id); }
  return { group, paintRing, ringKey, paintUnder, paintOver, setRow, clearDrape, layout: labels.layout,
    isDrape: id => !!drapes[id], get drapeOn() { return Object.keys(drapes).some(id => shown.has(id)); },
    setOpacity(id, v) { if (id in opacity) opacity[id] = Math.min(1, Math.max(0.1, +v)); }, opacity,
    shown: () => new Set(shown), key: () => [...shown].sort().map(id => [id, opacity[id], !!pictures[id]?.img, cells[id] ? yearOf(cells[id].data) : null]),
    pinsShown: () => !!pins && pins.shown().size > 0, pick: r => pins?.pick(r) || null,
    dispose() { gone = true; labels.dispose(); pins?.dispose(); group.removeFromParent(); } };
}
