// The map legend: symbols and colours for what is shown in the current look,
// and the subsurface geology where the site has it (the same rows as the
// studio's geology panel, from export/walls.js legendItems). Used three ways:
//   - a band drawn into saved images and animation frames (caption.js), when
//     "Add a legend" is ticked;
//   - a standalone legend sheet, PNG (legendCanvas) or SVG (legendSVG).
// Screen artefacts only: nothing here touches the print files.
//
// Items: { head, big? } | { swatch: canvas | CSS colour, text } | { mark, text } | { note }.

import { MEDIA, MEDIUM_COLOURS, NONE_COLOUR } from './pollution-pins-math.js';

const INK = '#221d18', COAL = '#15110e', RED = '#8b0d06', LINE = '#ff4d1f', PAPER = '#fffaec';
// An SPRI pin: a stem and a round head (pollution brief).
const pinMark = (fill, { stroke = INK, dash = null, dot = false } = {}) => [{ path: 'M13 16 L13 7', stroke, w: 1.6, ...(dash ? { dash } : {}) },
  { circle: [13, 5, 4.5], fill, stroke, w: 1.3 }, ...(dot ? [{ circle: [13, 5, 1.5], fill: stroke }] : [])];

// Small symbols in a 26 x 16 box, as primitives both canvas and SVG can draw.
export const MARKS = {
  coal: [{ rect: [5, 0, 16, 16], fill: COAL, stroke: PAPER, w: 1.5 }],
  unknown: [{ rect: [5, 0, 16, 16], fill: PAPER, stroke: COAL, w: 1.5, dash: [3, 2] }],
  quarry: [{ rect: [5, 0, 16, 16], fill: PAPER, stroke: COAL, w: 1.5 }],
  borehole: [{ path: 'M13 -2 L13 13', stroke: RED, w: 3 }, { circle: [13, 14, 3.5], fill: RED }],
  panel: [{ rect: [0, 0, 26, 16], fill: COAL }, { rect: [4, 4, 12, 2], fill: '#fff7e3' }, { rect: [4, 9, 15, 2], fill: '#fff7e3' }],
  redLine: [{ rect: [2, 3, 22, 10], stroke: LINE, w: 2.5 }],
  catchment: [{ rect: [2, 3, 22, 10], fill: 'rgba(91,143,176,0.22)', stroke: INK, w: 1.6 }],
  catchmentEdge: [{ path: 'M2 8 L24 8', stroke: INK, w: 1.6, dash: [4, 3] }],
  ccOutline: [{ rect: [2, 3, 22, 10], stroke: '#cc79a7', w: 2 }],
  edgeArrow: [{ path: 'M4 2 L22 8 L4 14 Z', fill: INK, stroke: PAPER, w: 1 }],
  pylon: [{ path: 'M9 16 L13 0 L17 16 Z', fill: 'rgba(255,250,236,0.85)', stroke: INK, w: 1.3 },
    { path: 'M7 3 L19 3 M8.5 6 L17.5 6 M10.5 10 L15.5 13 M15.5 10 L10.5 13', stroke: INK, w: 1.1 }],
  wire: [{ path: 'M0 4 Q13 11 26 4', stroke: INK, w: 1.2 }],
  turbine: [{ path: 'M13 16 L13 6', stroke: INK, w: 1.6 },
    { path: 'M13 6 L13 -1 M13 6 L7 10 M13 6 L19 10', stroke: INK, w: 1.4 }, { circle: [13, 6, 1.6], fill: INK }],
  tree: [{ circle: [9, 9, 5.5], fill: '#5f6141', stroke: INK, w: 0.8 }, { circle: [17, 8, 5], fill: '#666842', stroke: INK, w: 0.8 }],
  ...Object.fromEntries(MEDIA.map(m => [`pin:${m}`, pinMark(MEDIUM_COLOURS[m])])),
  // eye-level views (eyelevel.js)
  eyeDoc: [{ path: 'M1 8 L25 8', stroke: INK, w: 2 }],
  eyeInd: [{ path: 'M1 8 L25 8', stroke: INK, w: 2, dash: [6, 4.5] }],
  eyeHid: [{ path: 'M2 8 L25 8', stroke: INK, w: 1.6, dash: [0.1, 4] }],
  eyeEdge: [{ path: 'M0 10 L26 6', stroke: INK, w: 1.1, dash: [7, 5] }],
  eyeRed: [{ path: 'M1 8 L25 8', stroke: LINE, w: 2.5 }],
  pinNone: pinMark(NONE_COLOUR),
  pinPale: pinMark('rgba(255,250,236,0.92)', { stroke: '#7d756a', dot: true }),
  pinDashed: pinMark(PAPER, { dash: [2, 1.6] }),
  pinEdge: [{ path: 'M2 15 L24 15', stroke: INK, w: 1 }, ...pinMark(PAPER).map(p => ({ ...p }))],
};

// Headings for the water layers' legend groups.
export const WATER_GROUPS = [['DATA', 'Water: DATA (as published)'], ['MODELLED', 'Water: MODELLED (model output, not observation)'],
  ['ASSUMED', 'Water: ASSUMED (display choices)'], ['SCHEMATIC', 'Water: SCHEMATIC (symbols, not data)']];

// Headings for the pollution layers' legend groups (pollution brief, Stage 4),
// apart from the water groups: SPRI and NAEI measure different things.
export const POLLUTION_GROUPS = [['REPORTED', 'Pollution: REPORTED (by operators to SEPA)'], ['MODELLED', 'Pollution: MODELLED (estimates, not measurements)'],
  ['ASSUMED', 'Pollution: ASSUMED (display choices)'], ['SCHEMATIC', 'Pollution: SCHEMATIC (symbols, not data)']];

// Draw a mark with its box's top-left at (x, y), `k` px per box unit.
export function drawMark(g, kind, x, y, k = 1) {
  for (const p of MARKS[kind] || []) {
    g.save(); g.translate(x, y); g.scale(k, k);
    g.beginPath();
    if (p.rect) g.rect(...p.rect);
    else if (p.circle) g.arc(p.circle[0], p.circle[1], p.circle[2], 0, Math.PI * 2);
    const path = p.path ? new Path2D(p.path) : null;
    if (p.fill) { g.fillStyle = p.fill; path ? g.fill(path) : g.fill(); }
    if (p.stroke) {
      g.strokeStyle = p.stroke; g.lineWidth = p.w || 1; g.lineCap = 'round'; g.lineJoin = 'round';
      if (p.dash) g.setLineDash(p.dash);
      path ? g.stroke(path) : g.stroke();
    }
    g.restore();
  }
}
export function markSVGOf(kind, x, y) {
  return (MARKS[kind] || []).map(p => {
    const st = `${p.fill ? ` fill="${p.fill}"` : ' fill="none"'}${p.stroke ? ` stroke="${p.stroke}" stroke-width="${p.w || 1}" stroke-linecap="round" stroke-linejoin="round"` : ''}${p.dash ? ` stroke-dasharray="${p.dash.join(' ')}"` : ''}`;
    const t = `transform="translate(${x} ${y})"`;
    if (p.rect) return `<rect ${t} x="${p.rect[0]}" y="${p.rect[1]}" width="${p.rect[2]}" height="${p.rect[3]}"${st}/>`;
    if (p.circle) return `<circle ${t} cx="${p.circle[0]}" cy="${p.circle[1]}" r="${p.circle[2]}"${st}/>`;
    return `<path ${t} d="${p.path}"${st}/>`;
  }).join('');
}

// The map part of the legend, read from the layer list on screen (the same
// rows, names and swatch colours, so the two always agree). Only ticked rows.
// elec: { pylons, turbines } counts; redLine: the caption's red-line text or null;
// geology: true when the geology part follows (it lists the pits itself).
// context: the context views shown (urlstate.js CONTEXT_VIEWS) or null; detailNote: the detail ring's sources.
export function mapKeyItems(list, { elec = {}, redLine = null, geology = false, context = null, detailNote = null } = {}) {
  const items = [{ head: 'On the map' }];
  const water = { DATA: [], MODELLED: [], ASSUMED: [], SCHEMATIC: [] };
  const pol = { REPORTED: [], MODELLED: [], ASSUMED: [], SCHEMATIC: [] };
  const site = {};                         // the site layers, by evidence label
  const env = [];                          // DEC environmental quality (New York)
  if (redLine) items.push({ mark: 'redLine', text: redLine.replace(/^Red line:\s*/, 'Red line: ').replace(/\.$/, '') });
  for (const li of list?.querySelectorAll(':scope > li') || []) {
    const input = li.querySelector('label.check input[type=checkbox]');
    if (!input?.checked) continue;
    const label = li.querySelector('label.check').textContent.trim().replace(/\s+/g, ' ');
    if (input.dataset.layer) {
      const sw = li.querySelector('.swatch');
      items.push({ swatch: sw ? getComputedStyle(sw).backgroundColor : INK, text: label });
      if (input.dataset.layer === 'transmission' || input.dataset.layer === 'power') {
        if (elec.pylons) items.push({ mark: 'pylon', text: 'Pylon or pole (at recorded height where known)' });
        if (elec.wires) items.push({ mark: 'wire', text: 'Overhead line between supports (sag drawn, not measured)' });
      }
      if ((input.dataset.layer === 'generation' || input.dataset.layer === 'power') && elec.turbines) items.push({ mark: 'turbine', text: 'Wind turbine' });
    } else if (input.dataset.pits === 'quarries' && !geology) {      // quarries, and records whose type is not given
      items.push({ mark: 'quarry', text: label }, { mark: 'unknown', text: 'Quarries, type not recorded (BritPits)' });
    } else if (input.dataset.pits && !geology) items.push({ mark: input.dataset.pits, text: label });
    else if (input.dataset.prop === 'trees') items.push({ mark: 'tree', text: label });
    else if (input.dataset.water === 'runoff') {
      water.MODELLED.push({ note: `${label}: SEPA v3.0. Not a prediction for any individual property.` });
      for (const r of JSON.parse(li.dataset.legend || '[]')) water.MODELLED.push(r.outline ? { mark: 'ccOutline', text: r.text } : { swatch: r.colour, text: r.text });
      if (li.dataset.assumed) water.ASSUMED.push({ note: li.dataset.assumed });
    }
    else if (input.dataset.pollution === 'spri') {
      const d = li.dataset, media = JSON.parse(d.media || '[]');
      if (d.sel) pol.REPORTED.push({ note: d.sel });
      for (const m of media) pol.REPORTED.push({ mark: `pin:${m}`, text: `Head colour: most of it ${m === 'Waste transfer' ? 'sent off site as waste' : `released to ${m.toLowerCase()}`} (SPRI)` });
      if (+d.sites) pol.REPORTED.push({ mark: 'pinNone', text: 'No return that year, or nothing above threshold for the selection (not a zero)' });
      if (+d.regulated) pol.REPORTED.push({ mark: 'pinPale', text: `Permitted industrial site on the model with no SPRI return (SEPA authorised sites): ${d.regulated}` });
      if (d.assumedPositions) pol.REPORTED.push({ mark: 'pinDashed', text: 'Position ASSUMED (dashed stem)' });
      if (d.assumed) pol.ASSUMED.push({ note: d.assumed });
      if (d.join) pol.ASSUMED.push({ note: d.join });
      pol.SCHEMATIC.push({ mark: `pin:Air`, text: 'Pin shape, stem and head size are symbols, not data' });
      if (d.edge) pol.SCHEMATIC.push({ mark: 'pinEdge', text: 'Site beyond the model: pin on the slab edge on the bearing to it; the label gives the distance' });
    }
    else if (input.dataset.siteLayer) {
      const rows = JSON.parse(li.dataset.legend || '[]'), L = site[li.dataset.siteLabel] ||= [];
      L.push({ note: `${label.replace(/\s*\([^)]*on the model\)$/, '')}:` }, ...rows.map(r => ({ swatch: r.colour, text: `${r.letter ? `${r.letter}: ` : ''}${r.text}` })));
      if (rows.some(r => r.arrow)) (site.SCHEMATIC ||= []).push({ mark: 'edgeArrow', text: `${label.split(' (')[0]}: arrow at the model edge towards a place beyond it` });
      if (li.dataset.assumed) (site.ASSUMED ||= []).push({ note: li.dataset.assumed });
    }
    else if (input.dataset.pollution === 'us-env') {
      for (const r of JSON.parse(li.dataset.legend || '[]')) env.push({ swatch: r.colour, text: r.text });
    }
    else if (input.dataset.pollution === 'naei') {
      const d = li.dataset;
      if (d.unit) pol.MODELLED.push({ note: d.unit });
      for (const r of JSON.parse(d.legend || '[]')) pol.MODELLED.push({ swatch: r.colour, text: r.text });
      if (d.caveat) pol.MODELLED.push({ note: d.caveat });
      if (d.assumed) pol.ASSUMED.push({ note: d.assumed });
      pol.SCHEMATIC.push({ swatch: 'rgba(34,29,24,0.35)', text: 'Faint lines: edges of the 1 km grid cells (the unit of the data)' });
    }
    else if (input.dataset.water === 'supply' && !/\(none here\)/.test(label)) {
      water.DATA.push({ mark: 'catchment', text: `${label.replace(/\s*\(\d+\)$/, '')}: boundary and plant code (Scottish Water)` },
        { mark: 'catchmentEdge', text: 'Where the model edge cuts a catchment' });
      if (li.dataset.assumed) water.ASSUMED.push({ note: li.dataset.assumed });
      if (li.dataset.arrows) water.SCHEMATIC.push({ mark: 'edgeArrow', text: 'Catchment continues off the model in this direction (glyph shape and length are not data)' });
    }
  }
  const ctxOn = String(context || '').split(',');
  if (ctxOn.includes('landscape')) items.push({ swatch: '#d9d4c8', text: 'CONTEXT (not printed): the land, routes, water and place names round the model, faded with distance' });
  if (ctxOn.includes('detail')) items.push({ swatch: '#a9b08a', text: `CONTEXT (not printed): 3km Detail, the land round the model, survey LiDAR and OpenStreetMap${detailNote ? ` (${detailNote})` : ''}` });
  if (ctxOn.includes('energy')) items.push({ mark: 'pylon', text: 'CONTEXT (not printed): pylons, poles and overhead lines round the model' });
  // The water layers last, grouped by what kind of statement each mark makes
  // (water brief, Stage 4), so no other rows fall under a water heading.
  for (const [k, head] of WATER_GROUPS) if (water[k].length) items.push({ head }, ...water[k]);
  for (const [k, head] of POLLUTION_GROUPS) if (pol[k].length) items.push({ head }, ...pol[k]);
  for (const k of ['DATA', 'REPORTED', 'MODELLED', 'ASSUMED', 'SCHEMATIC']) if (site[k]?.length) items.push({ head: `Site layers: ${k}` }, ...site[k]);
  if (env.length) items.push({ head: 'Environmental quality (NYS DEC): REGULATORY' }, ...env);
  return items.length > 1 ? items : [];
}

// ---- layout (shared by the image band, the PNG sheet and the SVG) ----
// Greedy word wrap with a measuring function.
export function wrapText(text, maxW, measure) {
  const out = []; let line = '';
  for (const w of String(text).split(' ')) {
    const t = line ? `${line} ${w}` : w;
    if (measure(t) > maxW && line) { out.push(line); line = w; } else line = t;
  }
  if (line) out.push(line);
  return out;
}
// Items into `cols` columns of about equal height, a heading kept with its
// first row. Returns [{ item, lines, col, y, h }] and the total height.
export function layoutKey(items, { cols, colW, fs, measure, measureBold = measure }) {
  const lh = Math.round(fs * 1.3), iw = Math.round(fs * 2.2), ih = Math.round(iw * 16 / 26), gap = Math.round(fs * 0.6);
  const sized = items.map(it => {
    if (it.head) { const lines = wrapText(it.head, colW, measureBold); return { item: it, lines, h: lines.length * lh + Math.round(fs * (it.big ? 0.8 : 0.5)) }; }
    if (it.note) { const lines = wrapText(it.note, colW, measure); return { item: it, lines, h: lines.length * lh + Math.round(fs * 0.3) }; }
    // geology rows (it.sign): the name in bold and a grey second line, as the signposts
    const lines = wrapText(it.text, colW - iw - gap, it.sign ? measureBold : measure);
    const subLines = it.sub ? wrapText(it.sub, colW - iw - gap, t => measure(t) * 0.92) : [];
    return { item: it, lines, subLines, h: Math.max(ih, (lines.length + subLines.length) * lh) + Math.round(fs * 0.35) };
  });
  const total = sized.reduce((s, r) => s + r.h, 0), target = total / cols;
  let col = 0, y = 0, maxY = 0;
  sized.forEach((r, i) => {
    const keep = r.item.head && sized[i + 1] ? sized[i + 1].h : 0;
    if (col < cols - 1 && y > 0 && y + r.h + keep > target + lh) { maxY = Math.max(maxY, y); col++; y = 0; }
    r.col = col; r.y = y; y += r.h;
  });
  return { rows: sized, height: Math.max(maxY, y), lh, iw, ih, gap };
}

const font = (px, weight = 400) => `${weight} ${px}px Inter, "Helvetica Neue", Helvetica, Arial, sans-serif`;

// The legend band for an image W px wide: { height, draw(g, x, y, { fg, muted }) }.
export function keyBand(items, W, { fs = Math.max(11, Math.round(W / 130)) } = {}) {
  const m = document.createElement('canvas').getContext('2d');
  const pad = Math.round(fs * 0.8), cols = W >= 1500 ? 3 : W >= 700 ? 2 : 1, colGap = Math.round(fs * 2);
  const colW = (W - 2 * pad - (cols - 1) * colGap) / cols;
  const measure = t => { m.font = font(fs); return m.measureText(t).width; };
  const measureBold = t => { m.font = font(fs, 700); return m.measureText(t).width; };
  const L = layoutKey(items, { cols, colW, fs, measure, measureBold });
  const titleH = Math.round(fs * 1.9);
  return {
    height: pad * 2 + titleH + L.height,
    draw(g, x0, y0, { fg = '#000', muted = '#5c5c5c' } = {}) {
      g.save();
      g.fillStyle = fg; g.font = font(Math.round(fs * 1.1), 700); g.textBaseline = 'alphabetic';
      g.fillText('Legend', x0 + pad, y0 + pad + Math.round(fs * 1.1));
      const top = y0 + pad + titleH;
      for (const r of L.rows) {
        const x = x0 + pad + r.col * (colW + colGap), y = top + r.y, it = r.item;
        if (it.head) {
          g.fillStyle = fg; g.font = font(fs, 700);
          r.lines.forEach((l, i) => g.fillText(l, x, y + fs + i * L.lh));
          continue;
        }
        if (it.note) {
          g.fillStyle = muted; g.font = font(Math.round(fs * 0.92));
          r.lines.forEach((l, i) => g.fillText(l, x, y + fs + i * L.lh));
          continue;
        }
        const iy = y + Math.max(0, Math.round((L.lh - L.ih) / 2) - 1);
        if (it.mark) drawMark(g, it.mark, x, iy, L.iw / 26);
        else if (typeof it.swatch === 'string') {
          g.fillStyle = it.swatch; g.fillRect(x, iy, L.iw, L.ih);
          g.strokeStyle = 'rgba(0,0,0,0.35)'; g.lineWidth = 1; g.strokeRect(x + 0.5, iy + 0.5, L.iw - 1, L.ih - 1);
        } else if (it.swatch) g.drawImage(it.swatch, x, iy, L.iw, L.ih);
        g.fillStyle = fg; g.font = font(fs, it.sign ? 700 : 400);
        r.lines.forEach((l, i) => g.fillText(l, x + L.iw + L.gap, y + fs + i * L.lh));
        g.fillStyle = muted; g.font = font(Math.round(fs * 0.92));
        r.subLines.forEach((l, i) => g.fillText(l, x + L.iw + L.gap, y + fs + (r.lines.length + i) * L.lh));
      }
      g.restore();
    },
  };
}

// A standalone legend sheet (the PNG export): the band on white, W px wide.
export function legendCanvas(items, W = 1600) {
  const band = keyBand(items, W, { fs: Math.round(W / 85) });
  const c = document.createElement('canvas'); c.width = W; c.height = band.height;
  const g = c.getContext('2d'); g.fillStyle = '#ffffff'; g.fillRect(0, 0, W, c.height);
  band.draw(g, 0, 0, {});
  return c;
}

// The same sheet as SVG, with its caption lines (title, notices, sources, footer).
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
export function legendSVG(items, { title, lines = [], fontCSS = '', width = 1200 }) {
  const fs = 13, pad = 40, cols = 2, colGap = 30, colW = (width - 2 * pad - colGap) / cols;
  const measure = t => String(t).length * 6.6, measureBold = t => String(t).length * 6.9;
  const L = layoutKey(items, { cols, colW, fs, measure, measureBold });
  const out = [], text = (x, y, s, a = '') => out.push(`<text x="${x.toFixed(1)}" y="${y.toFixed(1)}"${a}>${esc(s)}</text>`);
  text(pad, 34, title, ' font-size="20" font-weight="700"');
  const top = 60;
  for (const r of L.rows) {
    const x = pad + r.col * (colW + colGap), y = top + r.y, it = r.item;
    if (it.head) { r.lines.forEach((l, i) => text(x, y + fs + i * L.lh, l, ' font-weight="700"')); continue; }
    if (it.note) { r.lines.forEach((l, i) => text(x, y + fs + i * L.lh, l, ' fill="#5c5c5c" font-size="12"')); continue; }
    const iy = y + Math.max(0, Math.round((L.lh - L.ih) / 2) - 1), k = L.iw / 26;
    if (it.mark) out.push(`<g transform="translate(${x} ${iy}) scale(${k})">${markSVGOf(it.mark, 0, 0)}</g>`);
    else if (typeof it.swatch === 'string') out.push(`<rect x="${x}" y="${iy}" width="${L.iw}" height="${L.ih}" fill="${it.swatch}" stroke="rgba(0,0,0,0.35)"/>`);
    else if (it.swatch) out.push(`<image href="${it.swatch.toDataURL('image/png')}" x="${x}" y="${iy}" width="${L.iw}" height="${L.ih}"/>`);
    r.lines.forEach((l, i) => text(x + L.iw + L.gap, y + fs + i * L.lh, l, it.sign ? ' font-weight="700"' : ''));
    r.subLines.forEach((l, i) => text(x + L.iw + L.gap, y + fs + (r.lines.length + i) * L.lh, l, ' fill="#5c5c5c" font-size="12"'));
  }
  let y = top + L.height + 24;
  out.push(`<rect x="0" y="${y}" width="${width}" height="4" fill="#000"/>`);
  y += 24;
  for (const [l, bold] of lines) for (const w of wrapText(l, width - 2 * pad, measure)) { text(pad, y, w, bold ? ' font-weight="700"' : ' fill="#5c5c5c"'); y += 18; }
  const H = Math.ceil(y + 10);
  return [`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${H}" viewBox="0 0 ${width} ${H}" font-family="Inter, 'Helvetica Neue', Helvetica, Arial, sans-serif" font-size="${fs}" fill="#000">`,
    `<title>${esc(title)}</title>`, fontCSS ? `<style>${fontCSS}</style>` : '', '<rect width="100%" height="100%" fill="#ffffff"/>', ...out, '</svg>'].join('\n');
}
