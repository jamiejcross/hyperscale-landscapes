// A3 sheets for eye-level views (eye-level brief, stage 4; LI TGN 06/19).
// Landscape A3 at 300 dpi: the picture, and beneath it a location plan and a
// panel with every item TGN Appendix 10 asks for. A single frame is 390 x 260 mm,
// the TGN reference (100%). A panorama comes first as an overview on one sheet
// at a stated reduction, then in 45-degree sheets close to full size.
//
// The PDF is written here (one JPEG per page), so nothing is added to the app.
import { SHEET, pictureAspect, widthAt100 } from '../scene/eyelevel-math.js';
import { eyeFacts, metadataRows, toView } from '../scene/eyelevel-caption.js';
import { EVIDENCE } from '../scene/palettes.js';
import { scaleBar } from '../region.js';
import { spell } from '../spelling.js';

export const A3 = { w: 420, h: 297, margin: 15, top: 8 };
const MM = 25.4, FONT = 'Inter, "Helvetica Neue", Helvetica, Arial, sans-serif', TAU = Math.PI * 2;

// What each sheet shows: { view changes, widthMm, heightMm, scale, note }.
export function sheetPlan(S, { extra150 = false } = {}) {
  const W = SHEET.widthMm;
  if (S.proj !== 'cyl') {
    const out = [{ change: {}, widthMm: W, heightMm: SHEET.heightMm, scale: 1, hfov: S.hfov }];
    if (extra150) { const hfov = Math.atan(Math.tan(S.hfov * Math.PI / 360) / 1.5) * 360 / Math.PI; out.push({ change: { hfov }, widthMm: W, heightMm: SHEET.heightMm, scale: 1.5, hfov }); }
    return out;
  }
  const full = widthAt100(S), n = Math.max(1, Math.round(S.hfov / 45)), part = S.hfov / n, out = [{ change: {}, widthMm: W, heightMm: W * pictureAspect(S), scale: W / full, hfov: S.hfov, overview: true }];
  for (let i = 0; i < n; i++) { const hfov = part, a = pictureAspect({ proj: 'cyl', hfov }); out.push({ change: { hfov, turn: (i - (n - 1) / 2) * part }, widthMm: W, heightMm: W * a, scale: W / widthAt100({ proj: 'cyl', hfov }), hfov }); }
  return out;
}

const wrap = (g, text, w) => { const out = []; let line = ''; for (const word of String(text).split(' ')) { const s = line ? `${line} ${word}` : word; if (line && g.measureText(s).width > w) { out.push(line); line = word; } else line = s; } if (line) out.push(line); return out; };

// Rows of [label, value] in columns of the box, at the largest size that fits.
function panel(g, rows, x, y, w, h, k) {
  for (let fs = 2.5; fs >= 1.3; fs -= 0.05) {
    const cols = Math.max(1, Math.round(w / (fs * 34))), gap = 4, cw = (w - gap * (cols - 1)) / cols, lh = fs * 1.27, out = [];
    let col = 0, yy = 0, ok = true;
    for (const [a, b] of rows) {
      g.font = `700 ${fs * k}px ${FONT}`; const lw = g.measureText(`${a}: `).width; g.font = `400 ${fs * k}px ${FONT}`;
      const pad = '\u2009'.repeat(0), first = [], words = String(b).split(' '); let line = '', room = cw * k - lw; const lines = [];
      for (const word of words) { const s = line ? `${line} ${word}` : word; if (line && g.measureText(s).width > room) { lines.push(line); line = word; room = cw * k; } else line = s; } lines.push(pad + line); void first;
      if (yy > 0 && yy + lines.length * lh > h) { col++; yy = 0; }
      if (col >= cols || lines.length * lh > h) { ok = false; break; }
      out.push({ a, lines, lw, x: x + col * (cw + gap), y: y + yy }); yy += lines.length * lh + fs * 0.28;
    }
    if (!ok) continue;
    g.fillStyle = '#000'; g.textBaseline = 'top'; g.textAlign = 'left';
    for (const r of out) { g.font = `700 ${fs * k}px ${FONT}`; g.fillText(`${r.a}:`, r.x * k, r.y * k); g.font = `400 ${fs * k}px ${FONT}`; r.lines.forEach((l, i) => g.fillText(l, r.x * k + (i ? 0 : r.lw), (r.y + i * lh) * k)); }
    return fs;
  }
  throw new Error('The details do not fit on the sheet');
}

// The location plan: the model from above, north up, with the viewpoint, the
// view cone, the application boundary, a north arrow and a scale bar.
export function locationPlan(g, land, S, view, { x, y, w, h }, k) {
  const { W, H, pack } = land, R = pack.region, inside = land.inModel(view.x, view.y), pad = 60;
  const x0 = Math.min(0, view.x - (inside ? 0 : pad)), x1 = Math.max(W, view.x + (inside ? 0 : pad)), y0 = Math.min(0, view.y - (inside ? 0 : pad)), y1 = Math.max(H, view.y + (inside ? 0 : pad));
  const s = Math.min(w / (x1 - x0), h / (y1 - y0)) * k, X = v => x * k + (v - x0) * s, Y = v => y * k + (y1 - v) * s, bw = (x1 - x0) * s, bh = (y1 - y0) * s;
  g.save(); g.beginPath(); g.rect(x * k, y * k, bw, bh); g.clip(); g.fillStyle = '#fff'; g.fillRect(x * k, y * k, bw, bh); g.lineJoin = g.lineCap = 'round';
  const path = p => { g.beginPath(); for (let i = 0; i < p.length; i += 2) i ? g.lineTo(X(p[i]), Y(p[i + 1])) : g.moveTo(X(p[i]), Y(p[i + 1])); }, ring = r => { g.beginPath(); r.forEach((p, i) => (i ? g.lineTo(X(p[0]), Y(p[1])) : g.moveTo(X(p[0]), Y(p[1])))); g.closePath(); };
  g.fillStyle = '#cfd4d6'; g.strokeStyle = '#cfd4d6'; for (const l of pack.vectors.lakes) for (const r of l.rings) { path(r); g.fill(); } g.lineWidth = 0.18 * k; for (const l of pack.vectors.waterways) { path(l.p); g.stroke(); }
  g.fillStyle = '#b9b9b9'; for (const b of pack.buildings) { ring(b.rings[0]); g.fill(); }
  g.strokeStyle = '#8a8a8a'; for (const r of pack.vectors.roads) { if (/^(footway|path|service|track|steps|cycleway|bridleway)$/.test(r.k)) continue; g.lineWidth = (/^(motorway|trunk|primary|secondary)/.test(r.k) ? 0.3 : 0.14) * k; path(r.p); g.stroke(); }
  const c = [X(view.x), Y(view.y)], half = view.hfov / 2 * Math.PI / 180, d = view.dir * Math.PI / 180, far = 2 * Math.max(bw, bh);
  g.beginPath(); g.moveTo(...c); for (let i = 0; i <= 24; i++) { const a = d - half + i / 24 * 2 * half; g.lineTo(c[0] + Math.sin(a) * far, c[1] - Math.cos(a) * far); } g.closePath(); g.fillStyle = 'rgba(0,0,0,0.12)'; g.fill();
  g.lineWidth = 0.15 * k; g.strokeStyle = '#000'; g.beginPath(); for (const a of [d - half, d + half]) { g.moveTo(...c); g.lineTo(c[0] + Math.sin(a) * far, c[1] - Math.cos(a) * far); } g.stroke();
  if (S.dc) for (const it of pack.items || []) for (const rings of it.polys) { ring(rings[0]); g.fillStyle = '#000'; g.globalAlpha = 0.75; g.fill(); g.globalAlpha = 1; }
  g.strokeStyle = EVIDENCE.redLine; g.lineWidth = 0.4 * k; for (const r of pack.red || []) { ring(r); g.stroke(); }
  g.beginPath(); g.arc(...c, 0.9 * k, 0, TAU); g.fillStyle = '#000'; g.fill(); g.lineWidth = 0.35 * k; g.strokeStyle = '#fff'; g.stroke();
  // north arrow (grid and true north differ by under two degrees here) and scale bar
  const nx = x * k + bw - 2.6 * k, ny = y * k + 1.4 * k; g.fillStyle = 'rgba(255,255,255,0.85)'; g.fillRect(nx - 1.7 * k, ny - k, 3.4 * k, 6.6 * k); g.fillStyle = '#000'; g.beginPath(); g.moveTo(nx, ny - 0.4 * k); g.lineTo(nx + k, ny + 2.6 * k); g.lineTo(nx, ny + 1.9 * k); g.lineTo(nx - k, ny + 2.6 * k); g.closePath(); g.fill(); g.font = `700 ${2 * k}px ${FONT}`; g.textAlign = 'center'; g.textBaseline = 'top'; g.fillText('N', nx, ny + 3 * k);
  const mPerMm = k / s, bar = scaleBar(mPerMm, bw / k * 0.35, R), len = bar.metres * s, bx = x * k + 1.2 * k, by = y * k + bh - 1.4 * k; g.fillStyle = 'rgba(255,255,255,0.85)'; g.fillRect(bx - 0.7 * k, by - 3 * k, len + 1.4 * k, 4 * k); g.fillStyle = '#000'; g.fillRect(bx, by - 0.35 * k, len, 0.5 * k); g.font = `400 ${1.8 * k}px ${FONT}`; g.textAlign = 'left'; g.textBaseline = 'bottom'; g.fillText(bar.label, bx, by - 0.5 * k);
  g.restore(); g.strokeStyle = '#000'; g.lineWidth = 0.15 * k; g.strokeRect(x * k, y * k, bw, bh);
  return { w: bw / k, h: bh / k };
}

// One sheet on a canvas. eye: the scene (createEyeLevel); S: the state.
export function drawSheet(eye, S, sheet, { t, index = 0, count = 1, dpi = 300, footer = '' }) {
  const land = eye.land, k = dpi / MM, c = document.createElement('canvas'); c.width = Math.round(A3.w * k); c.height = Math.round(A3.h * k);
  const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height);
  const { turn = 0, ...change } = sheet.change, S1 = { ...S, dir: ((S.dir + turn) % 360 + 360) % 360 }, view = { ...toView(S1, land), ...change }, P = eye.place(view);
  const pw = Math.round(sheet.widthMm * k), ph = Math.round(sheet.heightMm * k), img = eye.renderAt(view, pw, { h: ph, u: 0.2 * k });
  const x = (A3.w - sheet.widthMm) / 2, y = A3.top; g.drawImage(img, Math.round(x * k), Math.round(y * k)); g.strokeStyle = '#000'; g.lineWidth = 0.1 * k; g.strokeRect(x * k, y * k, pw, ph);
  const f = eyeFacts({ ...S1, ...change }, land, P, t, { scale: sheet.scale, sheetHfov: sheet.hfov }), top = y + sheet.heightMm + 2, bottom = A3.h - 3.2, rows = metadataRows(f, t).map(r => r.map(spell));
  const head = `${land.pack.name}: ${f.viewpoint}`; g.fillStyle = '#000'; g.textAlign = 'left'; g.textBaseline = 'middle'; g.font = `700 ${3 * k}px ${FONT}`; g.fillText(head, x * k, 4.2 * k); const hw = g.measureText(head).width;
  g.font = `400 ${2.3 * k}px ${FONT}`; g.fillText(spell([f.type, count > 1 ? t('eye.sheet', { i: index + 1, n: count }) + '.' : ''].filter(Boolean).join(' ')), x * k + hw + 4 * k, 4.2 * k);
  const small = bottom - top < 40, plan = locationPlan(g, land, S1, view, { x, y: top, w: small ? 44 : 110, h: small ? bottom - top - 3 : Math.min(70, bottom - top - 3) }, k);
  const lines = [sheet.scale === 1 || S.proj !== 'cyl' ? t('eye.arm') : t('eye.arm.pano', { d: Math.round(54 * sheet.scale) }), t('eye.illus'), footer].filter(Boolean).map(spell).join(' ');
  panel(g, rows, x + plan.w + 4, top, sheet.widthMm - plan.w - 4, bottom - top - 3, k);
  g.font = `700 ${2 * k}px ${FONT}`; g.textBaseline = 'bottom'; g.fillStyle = '#000'; g.fillText(lines, (x + plan.w + 4) * k, bottom * k); g.font = `400 ${1.8 * k}px ${FONT}`; g.textBaseline = 'top'; g.fillText(t('eye.plan'), x * k, (top + plan.h + 0.8) * k);
  return c;
}

// ---- files ----
const blobOf = (c, type, q) => new Promise((ok, no) => c.toBlob(b => (b ? ok(b) : no(new Error('The picture could not be encoded'))), type, q));
// A PDF of whole-page JPEGs. pages: [{ jpeg (Uint8Array), pxW, pxH, wMm, hMm }].
export function pdfOf(pages, { title = '', date = new Date() } = {}) {
  const enc = new TextEncoder(), parts = [], offs = []; let at = 0;
  const put = d => { const b = typeof d === 'string' ? enc.encode(d) : d; parts.push(b); at += b.length; }, obj = (n, body) => { offs[n] = at; put(`${n} 0 obj\n`); for (const b of [].concat(body)) put(b); put('\nendobj\n'); };
  const pt = mm => +(mm * 72 / MM).toFixed(3), hex = s => `<FEFF${[...s].flatMap(ch => { const o = []; for (let i = 0; i < ch.length; i++) o.push(ch.charCodeAt(i).toString(16).padStart(4, '0')); return o; }).join('').toUpperCase()}>`, n = pages.length;
  put('%PDF-1.4\n'); put(new Uint8Array([37, 226, 227, 207, 211, 10]));
  obj(1, '<< /Type /Catalog /Pages 2 0 R >>'); obj(2, `<< /Type /Pages /Count ${n} /Kids [${pages.map((_, i) => `${4 + 3 * i} 0 R`).join(' ')}] >>`);
  obj(3, `<< /Title ${hex(title)} /Producer (Hyperscale Landscapes) /CreationDate (D:${date.toISOString().replace(/[-:T]/g, '').slice(0, 14)}Z) >>`);
  pages.forEach((p, i) => {
    const a = 4 + 3 * i, w = pt(p.wMm), h = pt(p.hMm), s = `q ${w} 0 0 ${h} 0 0 cm /I Do Q`;
    obj(a, `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${w} ${h}] /Resources << /XObject << /I ${a + 2} 0 R >> >> /Contents ${a + 1} 0 R >>`);
    obj(a + 1, `<< /Length ${s.length} >>\nstream\n${s}\nendstream`);
    obj(a + 2, [`<< /Type /XObject /Subtype /Image /Width ${p.pxW} /Height ${p.pxH} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${p.jpeg.length} >>\nstream\n`, p.jpeg, '\nendstream']);
  });
  const start = at; put(`xref\n0 ${offs.length}\n0000000000 65535 f \n${offs.slice(1).map(o => `${String(o).padStart(10, '0')} 00000 n \n`).join('')}trailer\n<< /Size ${offs.length} /Root 1 0 R /Info 3 0 R >>\nstartxref\n${start}\n%%EOF\n`);
  return new Blob(parts, { type: 'application/pdf' });
}
// Write the print resolution into a PNG (a pHYs chunk after IHDR).
export function pngWithDpi(png, dpi) {
  const b = new Uint8Array(21), v = new DataView(b.buffer), ppm = Math.round(dpi / 0.0254); v.setUint32(0, 9); b.set([112, 72, 89, 115], 4); v.setUint32(8, ppm); v.setUint32(12, ppm); b[16] = 1;
  let crc = -1; for (let i = 4; i < 17; i++) { crc ^= b[i]; for (let k = 0; k < 8; k++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0); } v.setUint32(17, ~crc >>> 0);
  const out = new Uint8Array(png.length + 21); out.set(png.subarray(0, 33)); out.set(b, 33); out.set(png.subarray(33), 54); return out;
}
export async function sheetPDF(eye, S, { t, extra150 = false, footer = '', date = new Date() }) {
  const plan = sheetPlan(S, { extra150 }), pages = [];
  for (const [i, s] of plan.entries()) { const c = drawSheet(eye, S, s, { t, index: i, count: plan.length, footer }), j = await blobOf(c, 'image/jpeg', 0.92); pages.push({ jpeg: new Uint8Array(await j.arrayBuffer()), pxW: c.width, pxH: c.height, wMm: A3.w, hMm: A3.h }); c.width = 0; }
  return pdfOf(pages, { title: `${eye.land.pack.name}: ${S.name || 'eye-level view'}`, date });
}
export async function sheetPNG(eye, S, { t, footer = '' }) {
  const plan = sheetPlan(S), c = drawSheet(eye, S, plan[0], { t, index: 0, count: plan.length, footer }), b = await blobOf(c, 'image/png');
  return new Blob([pngWithDpi(new Uint8Array(await b.arrayBuffer()), 300)], { type: 'image/png' });
}
