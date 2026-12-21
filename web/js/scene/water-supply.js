// Scottish Water public supply catchments on the model (water brief, Stage 2).
// Each catchment that reaches the model is painted into the land drape: a
// very light tint inside and an ink boundary, dashed where the slab edge cuts
// it. A catchment that goes on beyond the slab gets an arrow at the slab edge
// on the bearing to its centroid (SCHEMATIC). One floating label per
// catchment, laid out like the pit labels (no overlaps, a thread down to the
// catchment, kept out of the ink pass). Screen only: the print never reads it.
import { heightSampler } from './props-math.js';
import { createFloatingLabels, edgeArrow } from './floating-labels.js';
import { anchorPoint, continuation, labelLines, ringsMm, splitEdgeRuns } from './water-supply-math.js';

export const SUPPLY_STYLE = {
  line: 2,            // boundary width, px on a 1024 px drape (scaled with the drape)
  dash: [7, 5],       // where the slab edge clips the catchment
  tintAlpha: 0.14,    // the light fill inside
  arrow: 22,          // edge arrow length, px on a 1024 px drape (SCHEMATIC)
};

// section: the bundle's water.supply_catchments; grid, heights: from buildModel;
// terrain: the terrain mesh's position array (for the screen silhouette);
// ink: the label and line colour.
export function createWaterSupply({ section, grid, heights, terrain, ink = '#221d18' }) {
  const cs = section?.catchments || [];
  if (!cs.length) return null;
  const mmPerM = grid.mmPerM, zAt = heightSampler(grid, heights);
  const parts = cs.map(c => ringsMm(c, mmPerM));
  const anchors = parts.map(anchorPoint);
  const conts = cs.map((c, k) => continuation(c, grid.Wmm, grid.Hmm, mmPerM, anchors[k]));
  const labels = createFloatingLabels({ name: 'water-supply', terrain, ink, items: cs.map((c, k) => {
    const [x, y] = anchors[k];
    return { x, y, z: zAt(x, y), ...labelLines(c, conts[k].bearing) };
  }) });

  // Tint, boundary and edge arrows, painted into a drape canvas covering the W x H mm plate.
  // tint: the fill colour (the look's water colour).
  function paint(g, { Wmm, Hmm }, { tint = '#5b8fb0' } = {}) {
    const W = g.canvas.width, H = g.canvas.height, px = W / 1024;
    const X = x => x / Wmm * W, Y = y => (1 - y / Hmm) * H;
    g.save();
    g.lineCap = 'round'; g.lineJoin = 'round';
    for (const rings of parts) {           // tint: one path per part, holes by even-odd
      for (const part of rings) {
        g.beginPath();
        for (const r of part) { g.moveTo(X(r[0]), Y(r[1])); for (let i = 2; i < r.length; i += 2) g.lineTo(X(r[i]), Y(r[i + 1])); g.closePath(); }
        g.globalAlpha = SUPPLY_STYLE.tintAlpha; g.fillStyle = tint; g.fill('evenodd');
      }
    }
    g.globalAlpha = 1; g.strokeStyle = ink; g.lineWidth = SUPPLY_STYLE.line * px;
    for (const rings of parts) for (const part of rings) for (const r of part) {
      for (const run of splitEdgeRuns(r, Wmm, Hmm)) {
        g.setLineDash(run.edge ? SUPPLY_STYLE.dash.map(v => v * px) : []);
        g.beginPath(); g.moveTo(X(run.p[0]), Y(run.p[1]));
        for (let i = 2; i < run.p.length; i += 2) g.lineTo(X(run.p[i]), Y(run.p[i + 1]));
        g.stroke();
      }
    }
    g.setLineDash([]);
    const drawn = [];                       // one arrow where several would overlap
    cs.forEach((c, k) => {
      if (!c.extends_beyond) return;
      const { edge: [ex, ey], bearing } = conts[k], at = [X(ex), Y(ey)];
      if (drawn.some(([x, y, b]) => Math.hypot(x - at[0], y - at[1]) < SUPPLY_STYLE.arrow * px && Math.abs(((b - bearing + 540) % 360) - 180) < 30)) return;
      drawn.push([...at, bearing]);
      edgeArrow(g, at[0], at[1], bearing, px, { length: SUPPLY_STYLE.arrow, colour: ink });
    });
    g.restore();
  }
  return { group: labels.group, paint, layout: labels.layout, setVisible: labels.setVisible, dispose: labels.dispose, count: cs.length };
}
