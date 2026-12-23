// The eye-level mode's controls (eye-level brief, stage 3), shared by the web
// app and the offline viewer. The model view is paused underneath and keeps
// its own settings, so leaving the mode puts everything back as it was.
import { createEyeLevel } from './eyelevel.js';
import { createLand, nearDwelling, siteCentre } from './eyelevel-land.js';
import { TILT_MAX, bearingTo, distanceToPolygons, parseGridRef, pictureAspect } from './eyelevel-math.js';
import { compass, eyeCaption, eyeFacts, eyeManifest, fullState, isPlaced, methodNote, toView } from './eyelevel-caption.js';
import { sheetPDF, sheetPNG } from '../export/eyelevel-sheet.js';
import { captionHeight, withCaption } from './caption.js';
import { spell } from '../spelling.js';

const esc = v => String(v ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const slugOf = s => String(s || 'view').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60) || 'view';
const download = (blob, name) => { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 10000); };
const SOCIAL = { square: [1080, 1080], portrait: [1080, 1350], slide: [1920, 1080] };

// host: { container (the view), panel (an empty element for the controls), scene (the model view), t,
//   getPack() -> Promise<pack | null>, base() -> land-cover canvas, recolour(canvas, look) -> canvas, look(),
//   onChange(), onToggle(on), filename(), footer(), version }
export function mountEyeLevel(host) {
  const { container, panel, scene, t } = host;
  let eye = null, S = null, land = null, facts = null, start0 = null, busy = null, picking = false, fallback = { labels: false, dc: true };
  panel.hidden = true; panel.classList.add('eye-panel');
  const q = n => panel.querySelector(`[name="${n}"]`);

  function build() {
    const us = land.us, surf = land.dsm ? 'eye.surf.dsm' : 'eye.surf.osm', V = land.pack.viewpoints, R = land.pack.receptors;
    panel.innerHTML = `
      <p class="hint">${t(isPlaced(land.pack) ? 'eye.intro.placed' : land.pack.items?.length ? 'eye.intro' : 'eye.intro.none')}</p>
      <div class="eye-grid">
        <fieldset><legend>${t('eye.stand')}</legend>
          <select name="stand" aria-label="${t('eye.stand')}">
            ${V.length ? `<optgroup label="${t('eye.from.curated')}">${V.map((v, i) => `<option value="v${i}">${esc(v.name)}</option>`).join('')}</optgroup>` : ''}
            ${R.length ? `<optgroup label="${t('eye.from.receptors')}">${R.map((r, i) => `<option value="r${i}">${esc(r.name)}</option>`).join('')}</optgroup>` : ''}
            ${start0 ? `<option value="d">${t('eye.from.default')}</option>` : ''}
            <option value="">${t('eye.from.placed')}</option>
          </select>
          <p class="hint" name="why"></p>
          <button type="button" name="pick">${t('eye.pick')}</button>
          <form name="gridForm" class="inline"><input name="gridref" aria-label="${t('eye.gridref')}" placeholder="${us ? '376000 E 4710000 N' : 'NT 2140 9210'}" size="16"><button>${t('eye.go')}</button></form>
          <label>${t('eye.lens')} <input type="number" name="h" min="0.5" max="30" step="0.05"></label>
          <label name="reasonRow" hidden>${t('eye.lens.reason')} <input name="reason" maxlength="80"><small class="hint">${t('eye.lens.need')}</small></label>
        </fieldset>
        <fieldset><legend>${t('eye.dir')}</legend>
          <label class="range"><input type="range" name="dir" min="0" max="359" step="1" aria-label="${t('eye.dir')}"><output name="dirV"></output></label>
          <button type="button" name="face">${t('eye.dir.site')}</button>
          <label class="range">${t('eye.tilt')} <input type="range" name="tilt" min="-${TILT_MAX}" max="${TILT_MAX}" step="0.5"><output name="tiltV"></output></label>
          <label>${t('eye.proj')} <select name="proj"><option value="planar">${t('eye.proj.planar')}</option><option value="cyl">${t('eye.proj.cyl')}</option></select></label>
          <label class="range" name="widthRow">${t('eye.width')} <input type="range" name="hfov" min="45" max="180" step="5"><output name="hfovV"></output></label>
        </fieldset>
        <fieldset><legend>${t('eye.surf')}</legend>
          <select name="surf" aria-label="${t('eye.surf')}">${land.hasSurface ? `<option value="dsm">${t(surf)}</option>` : ''}<option value="dtm">${t('eye.surf.dtm')}</option></select>
          ${land.trees ? `<label name="vegRow">${t('eye.veg')} <select name="veg"><option value="in">${t('eye.veg.in')}</option><option value="bare">${t('eye.veg.bare')}</option><option value="surface">${t('eye.veg.surface')}</option></select></label>` : ''}
          <label>${t('eye.style')} <select name="style"><option value="massing">${t('eye.style.massing')}</option><option value="wire">${t('eye.style.wire')}</option><option value="outline">${t('eye.style.outline')}</option></select></label>
          <label>${t('eye.when')} <input type="datetime-local" name="t"></label>
          <label class="check"><input type="checkbox" name="labels"> ${t('eye.labels')}</label>
        </fieldset>
        <fieldset><legend>${t('eye.save')}</legend>
          <div class="inline"><select name="size" aria-label="${t('eye.save.size')}">${['wide', 'square', 'portrait', 'slide'].map(k => `<option value="${k}">${t(`eye.save.${k}`)}</option>`).join('')}</select><button type="button" data-save="png">${t('eye.save.png')}</button></div>
          <div class="inline"><button type="button" data-save="pdf" class="primary">${t('eye.save.pdf')}</button><button type="button" data-save="a3png">${t('eye.save.a3png')}</button></div>
          <label class="check" name="extraRow"><input type="checkbox" name="extra"> ${t('eye.save.150')}</label>
          <div class="inline"><button type="button" data-save="method">${t('eye.save.method')}</button><button type="button" data-save="manifest">${t('eye.save.manifest')}</button></div>
          <p class="hint" name="info" aria-live="polite"></p>
        </fieldset>
      </div>
      <div name="private" class="eye-private" role="alert" hidden><p>${t('eye.private')} ${t('eye.private.link')}</p><div class="inline"><button type="button" name="roundIt" class="primary">${t('eye.private.round')}</button><button type="button" name="exact">${t('eye.private.exact')}</button></div></div>
      <p name="caption" class="hint eye-caption"></p>
      <p><button type="button" name="leave">${t('eye.leave')}</button></p>`;
    const V0 = () => V[+q('stand').value.slice(1)];
    q('stand').onchange = () => { const v = q('stand').value; if (v[0] === 'v') goCurated(V0()); else if (v === 'd') goDefault(); else if (v[0] === 'r') { const r = R[+v.slice(1)], [E, N] = land.frame.toGrid(...r.at); go({ E, N, dir: undefined, name: `${r.name} (nearest road, ${r.moved} m away)`, kind: 'receptor', id: null }); } };
    q('pick').onclick = () => pick(true);
    q('gridForm').onsubmit = e => { e.preventDefault(); const p = parseGridRef(q('gridref').value, land.frame.epsg); if (!p || !standable(...p)) { info(t('eye.gridref.bad')); return; } info(''); go({ E: p[0], N: p[1], dir: undefined, name: null, kind: 'typed', id: null }); };
    const on = (n, ev, fn) => q(n).addEventListener(ev, fn);
    on('h', 'change', () => { const h = +q('h').value, out = h < 1.5 || h > 1.65; q('reasonRow').hidden = !out; if (!out) set({ h, reason: null }); else if (q('reason').value.trim()) set({ h, reason: q('reason').value.trim() }); else q('reason').focus(); });
    on('reason', 'change', () => { const r = q('reason').value.trim(); if (r) set({ h: +q('h').value, reason: r }); });
    on('dir', 'input', () => set({ dir: +q('dir').value }, true)); on('tilt', 'input', () => set({ tilt: +q('tilt').value }, true));
    on('face', 'click', () => set({ dir: undefined }));
    on('proj', 'change', () => set({ proj: q('proj').value, hfov: undefined })); on('hfov', 'input', () => set({ hfov: +q('hfov').value }, true));
    on('surf', 'change', () => set({ surf: q('surf').value })); on('labels', 'change', () => set({ labels: q('labels').checked }));
    if (land.trees) on('veg', 'change', () => { const v = q('veg').value; set({ veg: v === 'surface' ? 'surface' : 'trees', leaf: v === 'bare' ? 'bare' : 'in' }); });
    on('style', 'change', () => { const s = q('style').value; set({ avr: s === 'outline' ? 0 : 1, wire: s === 'wire' }); });
    on('t', 'change', () => set({ t: q('t').value.slice(0, 16), leaf: undefined }));   // the leaves follow the new date
    on('leave', 'click', leave); on('roundIt', 'click', () => answer(true)); on('exact', 'click', () => answer(false));
    panel.querySelectorAll('[data-save]').forEach(b => { b.onclick = () => save(b.dataset.save); });
  }
  const info = s => { q('info').textContent = s; };
  const standable = (E, N) => { const p = land.frame.toApp(E, N); return !!land.ground(...p); };
  const goCurated = v => go({ E: v.coords[0], N: v.coords[1], dir: v.direction ?? undefined, name: v.name, kind: v.kind, id: v.id });

  const goDefault = () => go({ ...start0, dir: undefined, name: null, kind: 'default', id: null });

  // ---- state ----
  let asked = false;
  function go(o) { asked = false; set({ ...o, round: false }); }
  function set(o, moving = false) {
    S = fullState({ ...S, ...fallback, labels: S?.labels, ...o }, land);
    draw(moving); sync(); host.onChange?.();
  }
  // Point Cloud draws the site's real survey returns once they have loaded.
  function survey() {
    if (eye?.look !== 'pointcloud' || !host.scene.wantSurvey) return;
    const at = eye; host.scene.wantSurvey().then(R => { if (R && eye === at) { at.setSurvey(R); if (S) draw(); } });
  }
  function draw(moving = false) {
    const P = eye.show(toView(S, land), { moving });
    facts = eyeFacts(S, land, P, t);
    const c = eyeCaption(facts, { site: land.pack.name, t });
    q('caption').innerHTML = `<b>${esc(spell(c.title))}.</b> ${esc(spell(c.disclosure))}. ${esc(spell(c.legend))} ${esc(spell(c.sources))}${host.methodUrl ? ` <a href="${host.methodUrl}" target="_blank" rel="noopener">${esc(t('eye.method.link'))}</a>` : ''}`;
    eye.root.setAttribute('role', 'img'); eye.root.setAttribute('aria-label', spell(`${c.title}. ${facts.direction}. ${facts.visibility || facts.noSight || facts.proposal}`));
  }
  function sync() {
    const V = land.pack.viewpoints, R = land.pack.receptors, vi = V.findIndex(v => v.id && v.id === S.id), ri = S.kind === 'receptor' ? R.findIndex(r => S.name?.startsWith(r.name)) : -1;
    q('stand').value = vi >= 0 ? `v${vi}` : ri >= 0 ? `r${ri}` : S.kind === 'default' ? 'd' : ''; q('why').textContent = vi >= 0 ? `${spell(V[vi].why)} (${V[vi].source}${V[vi].why_status ? `; ${V[vi].why_status}` : ''})` : '';
    if (document.activeElement !== q('gridref')) q('gridref').value = facts.grid.replace(/ \(.*/, '');
    q('h').value = S.h; q('reasonRow').hidden = !S.reason; if (S.reason) q('reason').value = S.reason;
    q('dir').value = Math.round(S.dir) % 360; q('dirV').value = `${Math.round(S.dir) % 360}° ${compass(S.dir)}`; q('tilt').value = S.tilt; q('tiltV').value = `${S.tilt}°`;
    q('proj').value = S.proj; q('widthRow').hidden = S.proj !== 'cyl'; q('hfov').value = S.hfov; q('hfovV').value = `${S.hfov}°`; q('extraRow').hidden = S.proj === 'cyl';
    if (land.trees) { q('vegRow').hidden = S.surf !== 'dsm'; q('veg').value = S.veg === 'surface' ? 'surface' : S.leaf; }
    q('surf').value = S.surf; q('style').value = S.avr === 0 ? 'outline' : S.wire ? 'wire' : 'massing'; q('t').value = S.t; q('labels').checked = S.labels;
    q('private').hidden = true;
  }

  // ---- looking around: drag, or the arrow keys ----
  function wire(root) {
    let from = null;
    root.addEventListener('pointerdown', e => { from = { x: e.clientX, y: e.clientY, dir: S.dir, tilt: S.tilt }; root.setPointerCapture(e.pointerId); root.focus({ preventScroll: true }); });
    root.addEventListener('pointermove', e => {
      if (!from) return;
      const k = S.hfov / eye.over.clientWidth; set({ dir: from.dir - (e.clientX - from.x) * k, tilt: Math.round((from.tilt + (e.clientY - from.y) * k) * 2) / 2 }, true);
    });
    for (const n of ['pointerup', 'pointercancel']) root.addEventListener(n, () => { from = null; });
    root.addEventListener('keydown', e => {
      const a = { ArrowLeft: [-2, 0], ArrowRight: [2, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key]; if (!a) return;
      e.preventDefault(); e.stopPropagation(); set({ dir: S.dir + a[0], tilt: S.tilt + a[1] }, true);
    });
  }

  // ---- standing somewhere else: one click on the model ----
  function pick(on) {
    if (picking === on) return;
    picking = on; eye.root.hidden = on; container.classList.toggle('eye-picking', on); info(on ? t('eye.pick.help') : '');
    if (on) { scene.resume(); container.addEventListener('click', onPick, true); addEventListener('keydown', onEsc); container.scrollIntoView({ block: 'nearest' }); }
    else { scene.pause(); container.removeEventListener('click', onPick, true); removeEventListener('keydown', onEsc); }
  }
  let down = null; container.addEventListener('pointerdown', e => { down = [e.clientX, e.clientY]; }, true);
  const onEsc = e => { if (e.key === 'Escape') pick(false); };
  function onPick(e) {
    if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;    // a drag turns the model
    const p = scene.pickGround(e.clientX, e.clientY); if (!p) return;
    e.stopPropagation(); pick(false);
    const [E, N] = land.frame.toGrid(p.x, p.y); go({ E, N, dir: undefined, name: null, kind: 'placed', id: null });
  }

  // ---- saving ----
  let waiting = null;
  function answer(round) { asked = true; q('private').hidden = true; const k = waiting; waiting = null; set({ round }); if (k) save(k); }
  async function save(kind) {
    if (busy) return;
    if (nearDwelling(land.pack, toView(S, land).x, toView(S, land).y) && !asked) { waiting = kind; q('private').hidden = false; q('private').scrollIntoView({ block: 'nearest' }); return; }
    const name = `${host.filename()}-eye-${slugOf(S.id || S.name || facts.grid.replace(/ \(.*/, ''))}`, o = { t, footer: host.footer() };
    busy = kind; info(t('eye.save.making')); await new Promise(r => setTimeout(r, 30));
    try {
      const P = eye.place(toView(S, land)), link = S.round ? '' : location.protocol === 'file:' ? '' : location.href; let b, file;
      if (kind === 'png') { const c = image(q('size').value); b = await new Promise(r => c.toBlob(r, 'image/png')); file = `${name}.png`; }
      else if (kind === 'pdf') { b = await sheetPDF(eye, S, { ...o, extra150: q('extra').checked && S.proj !== 'cyl' }); file = `${name}-a3.pdf`; }
      else if (kind === 'a3png') { b = await sheetPNG(eye, S, o); file = `${name}-a3.png`; }
      else if (kind === 'method') { b = new Blob([spell(methodNote(S, land, P, t, { link, version: host.version }))], { type: 'text/markdown' }); file = `method_${land.pack.site || 'area'}_${slugOf(S.id || S.name || 'placed')}.md`; }
      else { b = new Blob([JSON.stringify({ ...eyeManifest(S, land, P, t, { link }), method_note: methodNote(S, land, P, t, { link, version: host.version }) }, null, 2)], { type: 'application/json' }); file = `${name}-manifest.json`; }
      download(b, file); info(t('eye.save.done', { f: file, mb: (b.size / 1e6).toFixed(b.size < 1e5 ? 3 : 1) }));
      return b;
    } catch (err) { info(t('eye.error', { message: err.message })); throw err; }
    finally { busy = null; draw(); }
  }
  const legendKey = () => {
    const L = land.pack, D = land.dsm && S.surf === 'dsm', it = [], e = new Set((L.items || []).map(i => i.style));
    if (S.dc && e.has('solid')) it.push({ mark: 'eyeDoc', text: t('eye.legend.doc') }); if (S.dc && e.has('dashed')) it.push({ mark: 'eyeInd', text: t('eye.legend.ind') });
    if (S.dc && e.size) it.push({ mark: 'eyeHid', text: t('eye.legend.hid') }); if (L.red?.length) it.push({ mark: 'eyeRed', text: t('eye.legend.red') });
    if (facts.edgeSeen) it.push({ mark: 'eyeEdge', text: t('eye.legend.edge') });
    if (D) it.push({ swatch: eye.colours.veg, text: t(land.trees && S.veg !== 'surface' ? 'eye.legend.trees' : 'eye.legend.veg') }); if (S.surf === 'dsm') it.push({ swatch: eye.colours.building, text: t('eye.legend.bld') });
    return it.map(i => ({ ...i, text: spell(i.text) }));
  };
  // The captioned picture. Social sizes: the frame is fitted whole, never cropped or stretched.
  function image(size = 'wide') {
    const v = toView(S, land), spec = SOCIAL[size], c = eyeCaption(facts, { site: land.pack.name, t, small: !!spec, footer: host.footer() }), dark = eye.look === 'pointcloud';
    for (const k of Object.keys(c)) c[k] = spell(c[k]); c.key = legendKey();
    if (!spec) return withCaption(eye.renderAt(v, 2400), c, { dark });
    const [W, H] = spec, capH = captionHeight(W, c), room = H - capH, a = pictureAspect(v), w = Math.max(320, Math.round(Math.min(W, room / a))), pic = eye.renderAt(v, w), box = document.createElement('canvas'); box.width = W; box.height = Math.max(room, pic.height);
    const g = box.getContext('2d'); g.fillStyle = dark ? '#000' : '#fff'; g.fillRect(0, 0, W, box.height); g.drawImage(pic, Math.round((W - w) / 2), Math.round((box.height - pic.height) / 2));
    return withCaption(box, c, { dark });
  }

  // ---- in and out ----
  async function enter(start = null) {
    if (eye || busy) return;
    busy = 'enter'; panel.hidden = false; panel.innerHTML = `<p class="status" role="status">${t('eye.loading')}</p>`;
    try {
      const pack = await host.getPack(); if (!pack) { panel.innerHTML = `<p class="hint">${t('eye.unavailable')}</p>`; return; }
      await new Promise(r => setTimeout(r, 20));
      land = createLand(pack); fallback.dc = host.showProposal?.() !== false;
      scene.pause(); eye = createEyeLevel({ container, land, base: host.base(), recolour: host.recolour, look: host.look() });
      if (!pack.viewpoints.length) { const [E, N] = land.frame.toGrid(...defaultPoint(land)); start0 = { E, N }; } else start0 = null;
      container.classList.add('eye-on'); build(); wire(eye.root); survey();
      const V = pack.viewpoints; S = null; busy = null;
      if (start && standable(start.E, start.N)) { const v = V.find(p => Math.hypot(p.coords[0] - start.E, p.coords[1] - start.N) < 1); go({ ...start, name: v?.name ?? null, id: v?.id ?? null, kind: v?.kind ?? (start0 && Math.hypot(start0.E - start.E, start0.N - start.N) < 1 ? 'default' : 'placed') }); }
      else if (V.length) goCurated(V[0]);
      else goDefault();
      host.onToggle?.(true); eye.root.focus({ preventScroll: true });
    } catch (err) { console.error(err); leave(); panel.hidden = false; panel.innerHTML = `<p class="status error">${esc(t('eye.error', { message: err.message }))}</p>`; }
    finally { busy = null; }
  }
  function leave() {
    if (picking) pick(false);
    const was = !!eye; eye?.dispose(); eye = null; S = null; land = null; panel.hidden = true; panel.innerHTML = ''; container.classList.remove('eye-on');
    if (was) { scene.resume(); host.onToggle?.(false); host.onChange?.(); }
  }
  return { enter, leave, set: o => set(o), save, image, get on() { return !!eye; }, get state() { return S && { ...S }; }, get facts() { return facts; }, get eye() { return eye; }, get land() { return land; },
    setLook: look => { if (eye) { eye.setLook(look); draw(); survey(); } }, setProposal: on => { fallback.dc = on; if (eye) set({ dc: on }); } };
}
// With no curated viewpoint: a point on a public road, about 500 m from the site.
function defaultPoint(land) {
  const { pack } = land, polys = pack.red?.length ? pack.red.map(r => [r]) : pack.items?.length ? pack.items.flatMap(i => i.polys) : [[[[pack.W / 2, pack.H / 2]]]];
  const c = siteCentre(pack), all = [];
  for (const r of pack.vectors.roads) if (!/^(motorway|trunk|service|track)/.test(r.k)) for (let i = 0; i < r.p.length; i += 2) {
    const p = [r.p[i], r.p[i + 1]]; if (!land.inModel(...p)) continue; const d = distanceToPolygons(...p, polys); if (!d || d.inside) continue;
    all.push({ s: Math.abs(d.distance - 500), p });
  }
  all.sort((a, b) => a.s - b.s);
  return (all.slice(0, 400).find(q => land.open(...q.p, bearingTo(q.p, c))) || all[0])?.p || [pack.W / 2, pack.H / 2];
}
