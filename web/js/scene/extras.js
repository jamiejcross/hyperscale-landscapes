// The site extras in the layer key, shared by the web app and the offline
// viewer so both show and behave the same: 3D props (trees, turbines,
// pylons and lines), the geology walls and the pits on the surface, all
// from the site bundle and all screen only.
import { mountSiteLayers } from './site-layers-ui.js';
import { EVIDENCE } from './palettes.js';
import { SW_COLOURS, legendRows } from './surface-water-math.js';
import { SHAPES } from './record-pins-math.js';
import { envKeyItems, envLegend, envLegendHTML, isEnv } from './env-quality-math.js';
import { ALL, MEDIUM_COLOURS, NONE_COLOUR, PIN, mediaOptions, pinLegend, pollutantOptions, scaleNote } from './pollution-pins-math.js';
import { RAMP, legendRows as emissionLegend, unitLabel } from './emissions-drape-math.js';

// Strings the extras use (keys of data/i18n); the offline viewer carries them resolved.
export const EXTRAS_KEYS = ['preview.why', 'context.layer', 'context.layer.why', 'energy.layer', 'energy.layer.why', 'detail.layer', 'detail.layer.why', 'detail.3d', 'detail.3d.why', 'detail.3d.why.closed', 'detail.3d.why.fallback', 'geology.view', 'screening.view', 'screening.why', 'screening.legend', 'screening.loading', 'screening.error',
  'views.title', 'layer.labels', 'layer.labels.why', 'pits.quarries', 'pits.quarries.why', 'layer.scale', 'layer.scale.why', 'layer.generation', 'layer.generation.why', 'layer.substations', 'layer.substations.why', 'layer.transmission', 'layer.transmission.why', 'layer.power.print', 'props.trees', 'props.trees.why', 'props.trees.why.closed', 'props.trees.height', 'props.turbines', 'props.turbines.why',
  'props.pylons', 'props.pylons.why', 'pits.coal', 'pits.coal.why', 'pits.unknown', 'pits.unknown.why', 'pits.quarry', 'pits.quarry.why'];

// ul: the layer list; props / subsurface: the bundle's sections (or null);
// grid, heights, zExag: from the model; seed: the site's stable id;
// text(key, vars): the interface strings; onChange(): after a pit toggle.
// Each layer row's explanation: a small ▾ button after the name (inside the
// label, but with no text of its own, so the label's text stays the name)
// opens the note below. wireWhy(root) is safe to call more than once.
// Context views on at first: Terrain and Electricity Grid together (JC, 26 Nov 2026),
// and the Detail ring where the site has one (detail-ring brief, Dec 2026).
export const DEFAULT_CONTEXT = 'landscape,energy,detail';
// The views to show for a request `v`, of those this site has (`views`):
// Geological stands alone; one view is always on.
export function contextViews(v, views) {
  let on = views.filter(k => String(v || '').split(',').includes(k));
  for (const k of ['geology', 'screening']) if (on.includes(k)) on = [k];
  if (!on.length) on = views.filter(k => DEFAULT_CONTEXT.split(',').includes(k));
  return on.length ? on : views.slice(0, 1);
}
// The context views ticked, in the order of urlstate.js CONTEXT_VIEWS; null if none.
export const contextViewValue = () => [...document.querySelectorAll('[data-context-view]:checked')].map(r => r.value).join(',') || null;
export const whyButton = label => `<button type="button" class="why-btn" aria-expanded="false" aria-label="${label}" title="${label}"></button>`;
export const whyBox = html => `<div class="why" hidden>${html}</div>`;
export function wireWhy(root) {
  for (const b of root.querySelectorAll('.why-btn')) {
    b.onclick = e => {
      e.preventDefault(); e.stopPropagation();          // do not toggle the row's checkbox
      const box = b.closest('li, [data-why-root]')?.querySelector('.why'); if (!box) return;
      box.hidden = !box.hidden; b.setAttribute('aria-expanded', String(!box.hidden));
    };
  }
}

// treeSlot: where the tree-height slider goes (the studio's Model fieldset), else the Trees row.
export function mountExtras(ul, scene, { props, subsurface, grid, heights, zExag, seed, text, onChange = () => {}, treeSlot = null, context = null, bbox = null, relief = null,
  contextSlot = null, contextView = null, onContextView = () => {}, labels = false, onLabels = () => {},
  water = null, waterLayers = null, supplyOn = false, runoffOn = false, runoffOpacity = null, onWater = () => {},
  pollution = null, pollutionLayers = null, spriOn = false, spriSelection = null, spriLabels = true, onPollution = () => {},
  naeiOn = false, naeiView = null, naeiBreaks = null, legendSlot = null, onLegend = () => {},
  records = [], bundle = null, recordsOn = [], onRecords = () => {}, envLegendSlot = null, onEnvLegend = () => {},
  detail = null, ring3d = null, screening = null, osm = null, siteLayers = [], siteOn = [], siteOpacity = {}, onSiteLayers = () => {} }) {
  treeSlot?.querySelector('[data-tree-factor]')?.parentElement.remove();   // a rebuild: drop the last model's slider
  const pc = scene.setProps(props, { grid, heights, zExag, seed });
  // Turbines, pylons and lines have no rows of their own: the electricity
  // rows switch them (scene.setVisible: turbines with Generation; pylons,
  // poles and lines with Transmission), and their notes are added to that
  // row's explanation.
  const elec = [['turbines', 'generation', pc?.turbines], ['pylons', 'transmission', (pc?.towers || 0) + (pc?.poles || 0) + (pc?.lineSegments || 0)]].filter(([, , n]) => n);
  for (const [kind, group] of elec) {
    let row = ul.querySelector(`input[data-layer="${group}"]`)?.closest('li');
    if (!row) {          // a site with props but no such features in the model
      row = document.createElement('li');
      row.innerHTML = `<label class="check"><input type="checkbox" checked data-layer="${group}"><span class="swatch" data-swatch="power" data-screen="#E69F00" style="background:#E69F00"></span>${text(`layer.${group}`)}${whyButton(text('preview.why'))}</label>
        ${whyBox(`<p>${text(`layer.${group}.why`)} ${text('layer.power.print')}</p>`)}`;
      const after = group === 'generation' ? null : [...ul.querySelectorAll('input[data-layer="generation"], input[data-layer="storage"], input[data-layer="substations"]')].at(-1)?.closest('li');
      const before = ul.querySelector('input[data-layer="storage"], input[data-layer="substations"], input[data-layer="transmission"], input[data-layer="residues"]')?.closest('li');
      if (after) after.after(row); else if (before) before.before(row); else ul.append(row);
      row.querySelector('input').onchange = e => scene.setVisible(group, e.target.checked);
    }
    const det = row.querySelector('.why');
    const p = document.createElement('p'); p.textContent = `${text(`props.${kind}`)}: ${text(`props.${kind}.why`)}`; det.append(p);
  }
  const propRows = [['trees', pc?.trees]];
  for (const [kind, n] of propRows) {
    if (!n) continue;
    const li = document.createElement('li');
    const input = `<input type="range" min="1" max="4" step="0.5" value="${zExag}" data-tree-factor>`;
    const slider = kind !== 'trees' ? ''
      : treeSlot   // the studio's rows: name, slider, value
        ? `<label class="range" data-hide-looks="anthropogenic">${text('props.trees.height', { x: '' }).replace(/[\s×]+$/, '')}${input}<output data-x="×">×${zExag}</output></label>`
        : `<label class="range" data-hide-looks="anthropogenic">${text('props.trees.height', { x: `<output>${zExag}</output>` })}${input}</label>`;
    li.innerHTML = `<label class="check"><input type="checkbox" checked data-prop="${kind}">${text(`props.${kind}`)}${whyButton(text('preview.why'))}</label>${treeSlot ? '' : slider}
      ${whyBox(`<p>${text(kind === 'trees' && ring3d?.every && ring3d.full?.model_trees ? 'props.trees.why.closed' : `props.${kind}.why`)}</p>`)}`;
    ul.append(li);
    if (treeSlot && slider) treeSlot.insertAdjacentHTML('beforeend', slider);
  }
  ul.querySelectorAll('input[data-prop]').forEach(i => { i.onchange = () => scene.setPropsVisible(i.dataset.prop, i.checked); });
  const tf = (treeSlot || ul).querySelector('[data-tree-factor]');
  if (tf) tf.oninput = () => { scene.setTreeFactor(+tf.value); const o = tf.parentElement.querySelector('output'); o.textContent = `${o.dataset.x || ''}${tf.value}`; };

  // Geology walls (on by default where there are samples), then the pits:
  // Coal mines, then Quarries (BritPits quarries and the records whose type is
  // not given, each still drawn with its own square), each row with its own toggle.
  scene.setGeology(subsurface, { grid, zExag, on: true });
  const pitCounts = scene.setPits(subsurface, { grid, heights, on: true });
  const PIT_ROWS = [['coal', ['coal'], `background:${EVIDENCE.coal}`],
    ['quarries', ['quarry', 'unknown'], `background:#fffaec;outline:1.5px solid ${EVIDENCE.coal};outline-offset:-1.5px`]];
  for (const [row, classes, swatch] of PIT_ROWS) {
    const n = classes.reduce((t, c) => t + (pitCounts?.[c] || 0), 0);
    if (!n) continue;
    const li = document.createElement('li');
    li.innerHTML = `<label class="check"><input type="checkbox" checked data-pits="${row}"><span class="swatch" style="${swatch}"></span>${text(`pits.${row}`)} (${n})${whyButton(text('preview.why'))}</label>
      ${whyBox(`<p>${text(`pits.${row}.why`)}</p>`)}`;
    ul.append(li);
    const set = on => { for (const c of classes) if (pitCounts[c]) scene.showPitClass(c, on); };
    set(true);
    li.querySelector('[data-pits]').onchange = e => { set(e.target.checked); onChange(); };
  }
  // Water supply catchments (Scottish Water; screen only, off by default). The
  // row is there for every site with a water section, so a site in no
  // catchment can say so in the caption.
  ul.querySelector('[data-water="supply"]')?.closest('li').remove();
  const waterValue = () => [...ul.querySelectorAll('[data-water]:checked')].map(i => i.dataset.water).join(',');
  const ws = water?.supply_catchments, wsL = (waterLayers || []).find(l => l.id === 'supply_catchments');
  let supply = null;
  if (ws && wsL) {
    supply = scene.setWaterSupply(ws, { grid, heights, on: !!supplyOn });
    const n = ws.catchments.length, li = document.createElement('li');
    if (ws.catchments.some(c => c.extends_beyond)) li.dataset.arrows = '1';
    li.dataset.assumed = `Catchment boundaries simplified to ${ws.tolerances_m?.clip ?? 4} m on the model (${ws.tolerances_m?.full ?? 25} m for whole catchments); tint and line weight.`;
    li.innerHTML = `<label class="check"><input type="checkbox"${supplyOn ? ' checked' : ''} data-water="supply"><span class="swatch" style="background:rgba(91,143,176,0.25);outline:2px solid ${EVIDENCE.coal};outline-offset:-2px"></span>${wsL.name} (${n || 'none here'})${whyButton(text('preview.why'))}</label>
      ${whyBox(`<p>${wsL.why}</p>`)}`;
    ul.append(li);
    li.querySelector('[data-water]').onchange = e => { scene.showWaterSupply(e.target.checked); onWater(waterValue()); onChange(); };
  }
  // SEPA surface-water flood extents (MODELLED; screen only, off by default),
  // with an opacity slider. Painted over the land, under the water lines.
  ul.querySelector('[data-water="runoff"]')?.closest('li').remove();
  const sw = water?.surface_water, swL = (waterLayers || []).find(l => l.id === 'surface_water');
  let runoff = null;
  if (sw && swL) {
    runoff = scene.setSurfaceWater(sw, { on: !!runoffOn });
    if (runoffOpacity != null) scene.setSurfaceWaterOpacity(runoffOpacity);
    const op = scene.runoffOpacity ?? 0.75, li = document.createElement('li');
    li.dataset.legend = JSON.stringify(legendRows(sw));
    li.dataset.assumed = `Surface water sampled to a ${sw.assumptions?.cell_m ?? 4} m grid at cell centres; band colours and opacity.`;
    const swatch = `background:linear-gradient(90deg,${SW_COLOURS.low} 0 33%,${SW_COLOURS.medium} 33% 66%,${SW_COLOURS.high} 66%)`;
    li.innerHTML = `<label class="check"><input type="checkbox"${runoffOn ? ' checked' : ''} data-water="runoff"><span class="swatch" style="${swatch}"></span>${swL.name}${whyButton(text('preview.why'))}</label>
      <label class="range">${swL.opacity_label || 'Opacity'}<input type="range" min="0.2" max="1" step="0.05" value="${op}" data-runoff-opacity><output>${Math.round(op * 100)}%</output></label>
      ${whyBox(`<p>${swL.why}</p>`)}`;
    ul.append(li);
    li.querySelector('[data-water]').onchange = e => { scene.showSurfaceWater(e.target.checked); onWater(waterValue()); onChange(); };
    const r = li.querySelector('[data-runoff-opacity]');
    r.oninput = () => { scene.setSurfaceWaterOpacity(+r.value); r.nextElementSibling.textContent = `${Math.round(r.value * 100)}%`; };
  }
  // SPRI pins (REPORTED; screen only, off by default), with a year, pollutant
  // and medium picker and a labels toggle. Every site with a pollution section
  // has the row, so a site with no SPRI site near it can say so in the caption.
  ul.querySelector('[data-pollution="spri"]')?.closest('li').remove();
  // Their legends go to the Legends panel (legendSlot) where there is one, else under the controls.
  legendSlot?.querySelectorAll('[data-legend-part]').forEach(e => e.remove());
  const legendPart = key => {
    if (!legendSlot) return null;
    const el = document.createElement('div'); el.className = 'pol-legend'; el.dataset.legendPart = key; el.hidden = true;
    legendSlot.append(el); return el;
  };
  const sp = pollution?.spri, spL = (pollutionLayers || []).find(l => l.id === 'spri');
  let spri = null;
  if (sp && spL) {
    const colours = { ...MEDIUM_COLOURS, ...(spL.medium_colours || {}) };
    spri = scene.setPollutionPins(sp, { grid, heights, on: !!spriOn, colours, selection: spriSelection || undefined });
    const li = document.createElement('li'), n = sp.sites?.length || 0;
    const swatch = `background:radial-gradient(circle at 50% 50%,${colours.Air} 0 45%,transparent 46%);outline:1.5px solid ${EVIDENCE.coal};outline-offset:-1.5px`;
    li.innerHTML = `<label class="check"><input type="checkbox"${spriOn ? ' checked' : ''} data-pollution="spri"><span class="swatch" style="${swatch}"></span>${spL.name} (${n || 'none near'})${whyButton(text('preview.why'))}</label>
      ${spri ? `<div class="spri-controls" data-spri-controls${spriOn ? '' : ' hidden'}>
        <label for="spri-year">Year</label><select id="spri-year" data-spri-year>${spri.years.map(y => `<option value="${y}">${y}</option>`).join('')}</select>
        <label for="spri-pollutant">Pollutant</label><select id="spri-pollutant" data-spri-pollutant></select>
        <div class="spri-media" role="radiogroup" aria-label="Medium" data-spri-media></div>
        <label class="check" style="grid-column:1/-1"><input type="checkbox"${spriLabels ? ' checked' : ''} data-spri-labels>Pollutant labels</label>
        ${legendSlot ? '' : '<div class="spri-scale" data-spri-scale></div>'}</div>` : ''}
      ${whyBox(`<p>${spL.why}</p>`)}`;
    ul.append(li);
    li.dataset.sites = String(n); li.dataset.regulated = String(spri?.regulated ?? 0);
    if ((sp.sites || []).some(s => !s.in_bbox)) li.dataset.edge = '1';
    if ((sp.sites || []).some(s => s.location?.label === 'ASSUMED')) li.dataset.assumedPositions = '1';
    li.dataset.join = `Permit numbers: ${sp.join?.method || 'joined by name'} (within ${sp.join?.radius_m ?? 500} m).`;
    const box = li.querySelector('[data-pollution]'), ctl = li.querySelector('[data-spri-controls]');
    const pinLeg = spri ? legendPart('spri') : null;
    if (pinLeg) pinLeg.hidden = !spriOn;
    box.onchange = e => { scene.showPollutionPins(e.target.checked); if (ctl) ctl.hidden = !e.target.checked; if (pinLeg) { pinLeg.hidden = !e.target.checked; syncLegend(); } onPollution(); onChange(); };
    if (spri && ctl) {
      const yEl = ctl.querySelector('[data-spri-year]'), pEl = ctl.querySelector('[data-spri-pollutant]'), mEl = ctl.querySelector('[data-spri-media]');
      let sel = { ...spri.selection };
      const fill = () => {
        if (!spri.years.includes(sel.year)) sel.year = spri.years[0];
        yEl.value = String(sel.year);
        const media = mediaOptions(sp, sel.year);
        if (sel.medium !== ALL && !media.includes(sel.medium)) sel.medium = ALL;
        mEl.innerHTML = [ALL, ...media].map(m => `<label class="check"><input type="radio" name="spri-medium" value="${m}"${m === sel.medium ? ' checked' : ''}>${m === ALL ? 'All media' : `<span class="dot" style="background:${colours[m]}"></span>${m}`}</label>`).join('');
        const opts = pollutantOptions(sp, sel.year, sel.medium);
        if (sel.pollutant !== ALL && !opts.some(o => o.pollutant === sel.pollutant)) sel.pollutant = ALL;
        pEl.innerHTML = `<option value="${ALL}">All pollutants (number reported)</option>` + opts.map(o => `<option value="${o.pollutant.replace(/"/g, '&quot;')}">${o.pollutant} (${o.sites} site${o.sites === 1 ? '' : 's'})</option>`).join('');
        pEl.value = sel.pollutant;
        if (pinLeg) pinLeg.innerHTML = pinLegendHTML(sel, { colours, media: mediaOptions(sp, sel.year).filter(m => sel.medium === ALL || m === sel.medium), li });
        else ctl.querySelector('[data-spri-scale]').textContent = scaleNote(sel);
        li.dataset.media = JSON.stringify(mediaOptions(sp, sel.year).filter(m => sel.medium === ALL || m === sel.medium));
        li.dataset.sel = `SPRI ${sel.year}, ${sel.pollutant === ALL ? 'all pollutants' : sel.pollutant}${sel.medium === ALL ? '' : ` to ${sel.medium.toLowerCase()}`}: ${sp.sites.length} sites (${sp.counts?.in_bbox ?? 0} on the model).`;
        li.dataset.assumed = `${scaleNote(sel)} Buffer: ${+(sp.buffer_m / 1000).toFixed(1)} km beyond the model edge; sites beyond the model are drawn at the edge on the bearing to the site.`;
        for (const r of mEl.querySelectorAll('input')) r.onchange = () => apply({ medium: r.value });
      };
      const apply = next => { sel = { ...sel, ...next }; fill(); scene.selectPollution(sel); onPollution(); onChange(); };
      yEl.onchange = () => apply({ year: +yEl.value });
      pEl.onchange = () => apply({ pollutant: pEl.value });
      ctl.querySelector('[data-spri-labels]').onchange = e => { scene.setPollutionLabels(e.target.checked); onPollution(); };
      scene.setPollutionLabels(spriLabels);
      fill(); scene.selectPollution(sel);
    }
  }
  // NAEI emissions drape (MODELLED; screen only, off by default): a pollutant
  // picker, class breaks across all curated sites or this site only, opacity,
  // and the class legend. It and the surface-water drape exclude each other.
  ul.querySelector('[data-pollution="naei"]')?.closest('li').remove();
  const na = pollution?.naei, naL = (pollutionLayers || []).find(l => l.id === 'naei');
  let naei = null;
  if (na && naL) {
    naei = scene.setEmissions(na, { on: !!naeiOn, shared: naeiBreaks, ...(naeiView || {}) });
    if (naei) {
      const li = document.createElement('li');
      const swatch = `background:linear-gradient(90deg,${RAMP.map((c, i) => `${c} ${i * 20}% ${(i + 1) * 20}%`).join(',')});outline:1px solid ${EVIDENCE.coal};outline-offset:-1px`;
      const op = naei.opacity;
      li.innerHTML = `<label class="check"><input type="checkbox"${naeiOn ? ' checked' : ''} data-pollution="naei"><span class="swatch" style="${swatch}"></span>${naL.name}${whyButton(text('preview.why'))}</label>
        <div class="spri-controls" data-naei-controls${naeiOn ? '' : ' hidden'}>
          <label for="naei-pollutant">Pollutant</label><select id="naei-pollutant" data-naei-pollutant>${naei.codes.map(c => `<option value="${c}">${na.pollutants[c].pollutant}</option>`).join('')}</select>
          <div class="spri-media" role="radiogroup" aria-label="Colour classes">
            <label class="check"><input type="radio" name="naei-mode" value="sites"${naei.mode === 'sites' ? ' checked' : ''}>Classes across all sites</label>
            <label class="check"><input type="radio" name="naei-mode" value="site"${naei.mode === 'site' ? ' checked' : ''}>This site only</label></div>
          <label class="range" style="grid-column:1/-1">${naL.opacity_label || 'Opacity'}<input type="range" min="0.2" max="1" step="0.05" value="${op}" data-naei-opacity><output>${Math.round(op * 100)}%</output></label>
          ${legendSlot ? '' : '<div class="spri-scale" data-naei-legend style="grid-column:1/-1"></div>'}</div>
        ${whyBox(`<p>${naL.why}</p>`)}`;
      ul.append(li);
      const box = li.querySelector('[data-pollution="naei"]'), ctl = li.querySelector('[data-naei-controls]');
      const pEl = ctl.querySelector('[data-naei-pollutant]'), legEl = legendPart('naei') || ctl.querySelector('[data-naei-legend]');
      if (legendSlot) legEl.hidden = !naeiOn;
      const runoffBox = ul.querySelector('[data-water="runoff"]');
      const legend = cur => {
        const p = cur.pollutant;
        const breaksNote = `Class breaks: quantiles ${cur.mode === 'site' ? 'of this model\'s cells' : 'across all curated sites'} (ASSUMED). ${na.caveat}`;
        legEl.innerHTML = legendSlot
          ? `<h4>Estimated atmospheric emissions (NAEI, 1 km): ${p.pollutant}, ${p.year}</h4><div class="leg-unit">${unitLabel(p)}</div>`
            + emissionLegend(cur.breaks, p.unit).map(r => `<div class="leg-row"><span class="leg-key"><span class="sq" style="background:${r.colour}"></span></span>${r.text}</div>`).join('')
            + `<p class="leg-note">One square per 1 km NAEI grid cell. ${breaksNote}</p>` + (/^co2$/.test(cur.code) && p.unit_note ? `<p class="leg-note">${p.unit_note}</p>` : '')
          : `<div>${unitLabel(p)}</div>` + emissionLegend(cur.breaks, p.unit).map(r => `<div><span class="dot" style="border-radius:0;background:${r.colour}"></span>${r.text}</div>`).join('')
            + `<div>${breaksNote}</div>` + (/^co2$/.test(cur.code) && p.unit_note ? `<div>${p.unit_note}</div>` : '');
        li.dataset.legend = JSON.stringify(emissionLegend(cur.breaks, p.unit).map(r => ({ colour: r.colour, text: `${r.text} (MODELLED)` })));
        li.dataset.unit = `${p.pollutant}, ${unitLabel(p)}: one square per 1 km NAEI grid cell.`; li.dataset.caveat = na.caveat;
        li.dataset.assumed = `NAEI colour classes: quantiles ${cur.mode === 'site' ? 'of this model\'s cells' : 'across all curated sites'}; ramp and opacity.`;
      };
      pEl.value = naei.code; legend(naei);
      const update = v => { legend(scene.setEmissionsView(v)); onPollution(); onChange(); };
      pEl.onchange = () => update({ pollutant: pEl.value });
      for (const r of ctl.querySelectorAll('[name=naei-mode]')) r.onchange = () => update({ mode: r.value });
      const o = ctl.querySelector('[data-naei-opacity]');
      o.oninput = () => { scene.setEmissionsView({ opacity: +o.value }); o.nextElementSibling.textContent = `${Math.round(o.value * 100)}%`; };
      o.onchange = () => onPollution();
      box.onchange = e => {
        scene.showEmissions(e.target.checked); ctl.hidden = !e.target.checked;
        if (legendSlot) { legEl.hidden = !e.target.checked; syncLegend(); }
        if (e.target.checked && runoffBox?.checked) { runoffBox.checked = false; onWater(waterValue()); }
        onPollution(); onChange();
      };
      runoffBox?.addEventListener('change', e => { if (e.target.checked && box.checked) { box.checked = false; ctl.hidden = true; if (legendSlot) { legEl.hidden = true; syncLegend(); } scene.showSurfaceWater(true); onPollution(); } });
      if (naeiOn && runoffBox?.checked) runoffBox.checked = false;
    }
  }
  // New York record pins (record-pins-math.js): one row per source with
  // something within 2 km, each off by default and kept to its own evidence
  // class (the head's shape).
  ul.querySelectorAll('[data-pollution^="us-"]').forEach(b => b.closest('li').remove());
  const rec = scene.setRecordPins(records, bundle, { grid, heights, shown: recordsOn });
  if (rec) {
    for (const L of records.filter(x => !isEnv(x))) {
      const li = document.createElement('li'), on = recordsOn.includes(L.id);
      const shape = SHAPES[L.evidence], r = shape === 'circle' ? '50%' : '0';
      const swatch = `background:${L.colour};border-radius:${r};outline:1.5px solid ${EVIDENCE.coal};outline-offset:-1.5px;${shape === 'diamond' ? 'transform:rotate(45deg) scale(.8);' : ''}`;
      const inside = L.records.filter(x => x.in_bbox).length;
      li.innerHTML = `<label class="check"><input type="checkbox"${on ? ' checked' : ''} data-pollution="us-${L.id}"><span class="swatch" style="${swatch}"></span>${L.name} (${inside} on the model, ${L.records.length - inside} within 2 km)${whyButton(text('preview.why'))}</label>
        ${whyBox(`<p>${L.why}</p><p class="hint">${L.evidence}. ${L.section?.attribution || ''}</p>`)}`;
      ul.append(li);
      li.querySelector('input').onchange = e => { scene.showRecordLayer(L.id, e.target.checked); onRecords(); onChange(); };
    }
  }
  // Environmental quality (NYS DEC): one category row that switches every group
  // on or off, with a row per group under it while it is on, and a legend of
  // the kinds of record shown (the Legends panel, or under the rows in the offline viewer).
  const envs = rec ? records.filter(isEnv) : [];
  if (envLegendSlot) envLegendSlot.textContent = '';
  if (envs.length) {
    const li = document.createElement('li'), S = envs[0].section, on0 = envs.some(L => recordsOn.includes(L.id));
    const n = envs.reduce((s, L) => s + L.records.length, 0);
    const square = c => `background:${c};outline:1.5px solid ${EVIDENCE.coal};outline-offset:-1.5px`;
    li.innerHTML = `<label class="check"><input type="checkbox" data-pollution="us-env"><span class="swatch" style="${square(`conic-gradient(${envs.map((L, i) => `${L.colour} ${i / envs.length}turn ${(i + 1) / envs.length}turn`).join(',')})`)}"></span>Environmental quality (NYS DEC) (${n} on the model)${whyButton(text('preview.why'))}</label>
      ${whyBox(`<p>Records from the Environmental Quality Layers of New York State's DECinfo Locator map that lie inside the model area: permits, registrations, listings, plans and assessments, not measurements. Screen only.</p>
        ${envs.map(L => `<p><strong>${L.short}.</strong> ${L.why}</p>`).join('')}
        <p class="hint">REGULATORY. ${S.attribution}. <a href="${S.portal}" rel="noopener" target="_blank">DECinfo Locator</a>, retrieved ${S.fetched}.</p>`)}
      <div data-env-groups role="group" aria-label="Environmental quality groups" style="margin-left:1.4rem" hidden>${envs.map(L =>
        `<label class="check"><input type="checkbox" data-env="${L.id}"><span class="swatch" style="${square(L.colour)}"></span>${L.short} (${L.records.length})</label>`).join('')}</div>
      ${envLegendSlot ? '' : '<div data-env-legend style="margin:.4rem 0 .2rem 1.4rem" hidden></div>'}`;
    ul.append(li);
    const all = li.querySelector('[data-pollution]'), subs = [...li.querySelectorAll('[data-env]')], legEl = envLegendSlot || li.querySelector('[data-env-legend]');
    const sync = () => {
      const shown = new Set(subs.filter(b => b.checked).map(b => b.dataset.env));
      all.checked = shown.size > 0; all.indeterminate = shown.size > 0 && shown.size < subs.length;
      li.querySelector('[data-env-groups]').hidden = !shown.size;
      for (const b of subs) scene.showRecordLayer(b.dataset.env, b.checked);
      const leg = envLegend(envs, shown);
      legEl.innerHTML = envLegendHTML(leg);
      legEl.hidden = !leg.length;
      li.dataset.legend = JSON.stringify(envKeyItems(leg));          // for the key drawn into saved images
      onEnvLegend(leg.length > 0);
    };
    for (const b of subs) { b.checked = recordsOn.includes(b.dataset.env); b.onchange = () => { sync(); onRecords(); onChange(); }; }
    all.onchange = () => { const v = all.checked; for (const b of subs) b.checked = v; sync(); onRecords(); onChange(); };
    all.checked = on0; sync();
  } else onEnvLegend(false);
  // The site layers: designations, boundaries, facilities and class drapes (site-layers-ui.js).
  mountSiteLayers(ul, scene, siteLayers, { grid, heights, shown: siteOn, opacity: siteOpacity, whyButton, whyBox, text, onChange: () => { onSiteLayers(); onChange(); } });
  // The legend slot: hidden with no pollution layers; a note while none of them is on.
  function syncLegend() {
    if (!legendSlot) return;
    const parts = [...legendSlot.querySelectorAll('[data-legend-part]')];
    let empty = legendSlot.querySelector('[data-legend-empty]');
    if (!empty) { empty = document.createElement('p'); empty.className = 'hint'; empty.dataset.legendEmpty = ''; legendSlot.prepend(empty); }
    empty.textContent = 'Turn on Reported industrial releases (SPRI) or Estimated atmospheric emissions (NAEI) in Layers to see their legends here.';
    empty.hidden = parts.some(p => !p.hidden);
    legendSlot.hidden = !parts.length;
    onLegend(!legendSlot.hidden);
  }
  syncLegend();
  // Context views (never printed): one at a time, all three options visible.
  //   Terrain: the land, routes, water, buildings and names round the model;
  //   Electricity Grid: pylons, poles and lines only, the model's edge giving way to the background;
  //   both keep the camera above the terrain and switch Soil sides and Geology walls off.
  //   Geological: Soil sides and Geology walls on, nothing beyond the model.
  // Detail ring (bundles with a detail section): survey LiDAR and the full map
  //   round the model. If N/S/E/W cuts are ever added, they must slice the ring
  //   (ring.js) exactly as they slice the apron: that code belongs here.
  const ctx = scene.setContext(context, { bbox, grid, heights, relief, on: true, detail, osm, ring3d: ring3d && { ...ring3d, onReady: () => onChange() } });
  const VIEWS = [];
  if (ctx) VIEWS.push(['landscape', 'context.layer']);
  if (ctx?.supports) VIEWS.push(['energy', 'energy.layer']);
  if (ctx?.detail) VIEWS.push(['detail', 'detail.layer']);
  if (ctx && scene.geology?.walls) VIEWS.push(['geology', 'geology.view']);
  if (screening) VIEWS.push(['screening', 'screening.view']);          // the LiDAR surface and the visibility map, nothing else
  let setView = () => {};
  if (VIEWS.length) {
    const soil = treeSlot?.querySelector('[name=sides]'), geo = treeSlot?.querySelector('[name=geology]');
    const host = contextSlot || ul.appendChild(document.createElement('li'));
    host.innerHTML = `<h3>${text('views.title')}</h3>
      <div class="context-views" role="group" aria-label="${text('views.title')}">${VIEWS.map(([v, k]) =>
        `<label class="check"><input type="checkbox" name="context-view" value="${v}" data-context-view>${text(k)}${v === 'detail' ? whyButton(text('preview.why')) : ''}</label>`).join('')}</div>${screening ? '<div data-screening-key hidden></div>' : ''}${ctx?.detail?.ring3d ? `<label class="check" style="margin-left:1.4rem"><input type="checkbox" data-ring-3d${scene.ring3dOn ? ' checked' : ''}>${text('detail.3d')}</label>` : ''}<div class="inline" data-eye-slot></div>${ctx?.detail ? whyBox(`<p>${text('detail.layer.why', { km: (ctx.detail.pad_m / 1000).toLocaleString('en-GB', { maximumFractionDigits: 1 }) })}</p>${ctx.detail.ring3d ? `<p>${text(ctx.detail.ring3d.every ? (ring3d?.full?.model_trees ? 'detail.3d.why.closed' : 'detail.3d.why.every') : 'detail.3d.why')}${ring3d?.canopy_fallback_pct ? ' ' + text('detail.3d.why.fallback', { pct: ring3d.canopy_fallback_pct < 1 ? 'less than 1' : Math.round(ring3d.canopy_fallback_pct) }) : ''}</p>` : ''}`) : ''}`;
    host.dataset.whyRoot = '';
    wireWhy(host);
    const boxes = [...host.querySelectorAll('[data-context-view]')], solid = host.querySelector('[data-ring-3d]');
    if (solid) solid.onchange = () => { scene.showRing3d(solid.checked); onChange(); };
    // Terrain, Electricity Grid and Detail ring can be on together (JC, 26 Nov 2026);
    // Geological and Visual screening stand alone. One view is always on.
    const ALONE = ['geology', 'screening']; let before = '';
    setView = (v, { notify = true } = {}) => {
      const on = contextViews(v, VIEWS.map(([x]) => x));
      for (const r of boxes) r.checked = on.includes(r.value);
      scene.showContext(on.includes('landscape')); scene.showEnergy(on.includes('energy')); scene.showDetail(on.includes('detail'));
      if (solid) solid.disabled = !on.includes('detail');
      screening?.show(on.includes('screening'));
      const geoOn = on.includes('geology');
      if (soil) soil.checked = geoOn; if (geo) geo.checked = geoOn;
      soil?.dispatchEvent(new Event('change'));                 // the studio applies both
      if (notify) { onContextView(on.join(',')); onChange(); }
    };
    for (const r of boxes) r.onchange = () => {
      let on = boxes.filter(b => b.checked).map(b => b.value);
      if (r.checked) { if (r.value === 'screening') before = on.filter(k => k !== 'screening').join(','); on = ALONE.includes(r.value) ? [r.value] : on.filter(k => !ALONE.includes(k)); }
      else if (r.value === 'screening') on = [before];         // back to the views it took the place of
      else if (!on.length) { r.checked = true; return; }      // keep one view on
      setView(on.join(','));
    };
    setView(contextView, { notify: false });
  } else {
    scene.showContext(false); scene.showEnergy(false); scene.showDetail(false);
    if (contextSlot) contextSlot.textContent = '';
  }
  // Labels: the pits' names and the context's place names.
  ul.querySelector('[data-labels]')?.closest('li').remove();
  if ((pitCounts?.labels || 0) + (ctx?.labels || 0) > 0) {
    const li = document.createElement('li');
    li.innerHTML = `<label class="check"><input type="checkbox"${labels ? ' checked' : ''} data-labels>${text('layer.labels')}${whyButton(text('preview.why'))}</label>
      ${whyBox(`<p>${text('layer.labels.why')}</p>`)}`;
    ul.append(li);
    scene.showLabels(labels);
    li.querySelector('[data-labels]').onchange = e => { scene.showLabels(e.target.checked); onLabels(e.target.checked); onChange(); };
  }
  wireWhy(ul);
  return { props: pc, pits: pitCounts, context: ctx, supply, runoff, spri, naei, records: rec, setContextView: v => setView(v) };
}

// The scale bar's row in the layer list (on by default; screen only, as the bar).
// after: an element to put it after instead (the web app: the Mist option).
export function mountScaleRow(ul, scene, { text, after = null }) {
  (after?.parentElement || ul)?.querySelector('[data-scalebar]')?.closest('li, [data-why-root]').remove();
  const li = document.createElement(after ? 'div' : 'li');
  if (after) { li.className = 'scale-row'; li.dataset.whyRoot = ''; }
  li.innerHTML = `<label class="check"><input type="checkbox"${scene.scaleBarOn === false ? '' : ' checked'} data-scalebar>${text('layer.scale')}${whyButton(text('preview.why'))}</label>
    ${whyBox(`<p>${text('layer.scale.why')}</p>`)}`;
  if (after) after.after(li); else ul.append(li);
  li.querySelector('[data-scalebar]').onchange = e => scene.showScaleBar(e.target.checked);
  wireWhy(li);
  return li;
}


// The pin legend (Legends panel): sample pins at their heights, the head
// colours by medium, and the marks this model's pins use.
function pinLegendHTML(sel, { colours, media, li }) {
  const L = pinLegend(sel), k = 2, pad = 10, gap = 58, base = PIN.hMax * k + 14, w = pad * 2 + gap * (L.ticks.length - 1) + 40;
  const pins = L.ticks.map((t, i) => {
    const x = pad + 20 + i * gap, top = base - t.h * k;
    return `<line x1="${x}" y1="${base}" x2="${x}" y2="${top}" stroke="currentColor" stroke-width="1.5"/>`
      + `<circle cx="${x}" cy="${top}" r="5" fill="${NONE_COLOUR}" stroke="currentColor" stroke-width="1"/>`
      + `<text x="${x}" y="${base + 14}" text-anchor="middle" font-size="11" fill="currentColor">${t.label}</text>`;
  }).join('');
  const svg = `<svg class="pin-scale" width="${w}" height="${base + 20}" viewBox="0 0 ${w} ${base + 20}" role="img" aria-label="${L.title}: ${L.ticks.map(t => t.label).join(', ')}">`
    + `<line x1="${pad}" y1="${base}" x2="${w - pad}" y2="${base}" stroke="currentColor" stroke-opacity=".35"/>${pins}</svg>`;
  const row = (key, text) => `<div class="leg-row"><span class="leg-key">${key}</span>${text}</div>`;
  const dot = c => `<span class="dot" style="background:${c}"></span>`;
  const pinMark = ({ fill = NONE_COLOUR, stroke = 'currentColor', dash = '' } = {}) =>
    `<svg width="14" height="22" viewBox="0 0 14 22" aria-hidden="true"><line x1="7" y1="21" x2="7" y2="7" stroke="${stroke}" stroke-width="1.5"${dash ? ` stroke-dasharray="${dash}"` : ''}/><circle cx="7" cy="5" r="4" fill="${fill}" stroke="${stroke}"/></svg>`;
  return `<h4>Reported industrial releases (SPRI), ${sel.year}</h4>`
    + `<div class="leg-unit">${L.title}</div>${svg}<p class="leg-note">${L.scale}</p>`
    + `<div class="leg-unit" style="margin-top:.5rem">Head colour: where the release went</div>`
    + media.map(m => row(dot(colours[m]), m)).join('')
    + row(dot(NONE_COLOUR), 'Nothing above threshold for this selection')
    + (+li.dataset.regulated > 0 ? row(pinMark({ fill: 'transparent', stroke: '#9a948a' }), 'Permitted industrial site with no SPRI return (pale, hollow)') : '')
    + (li.dataset.assumedPositions ? row(pinMark({ dash: '2 2' }), 'Dashed stem: location ASSUMED') : '')
    + (li.dataset.edge ? row(pinMark(), 'Pin on the model edge: a site beyond the model, on the bearing to it') : '');
}

// Layer groups (JC, 2 Dec 2026): the rows of the layer list sorted under six
// headings. The rows stay direct children of the list (the legend reads them
// there); a heading is a row with no checkbox. Rows added later (the extras,
// the data centre rows) are sorted in as they arrive.
export const LAYER_GROUPS = [['land', 'Land and water'], ['energy', 'Energy'], ['transport', 'Transport'],
  ['nature', 'Nature and Heritage'], ['community', 'People and Community'], ['built', 'Built Environment'], ['dc', 'Data Centres'], ['industry', 'Industry and Pollution']];
const GROUP_OF_LAYER = { terrain: 'land', water: 'land', buildings: 'built', receptors: 'built', roads: 'transport', rail: 'transport',
  generation: 'energy', storage: 'energy', substations: 'energy', transmission: 'energy', power: 'energy', residues: 'industry' };
export function layerGroupOf(li) {
  if (li.dataset.dcRow !== undefined) return 'dc';
  if (li.dataset.group) return li.dataset.group;       // the site layers name their own
  const d = li.querySelector('label.check input')?.dataset || {};
  if (d.layer) return GROUP_OF_LAYER[d.layer] || 'land';
  if (d.prop) return d.prop === 'turbines' || d.prop === 'pylons' ? 'energy' : 'land';
  if (d.pits !== undefined || d.pollution !== undefined || d.labels !== undefined) return 'industry';
  return 'land';                                   // water rows, trees, anything new
}
export function groupLayers(ul) {
  if (!ul) return;
  if (ul.__regroup) { ul.__regroup(); return; }
  let queued = false;
  const obs = new MutationObserver(() => { if (!queued) { queued = true; queueMicrotask(() => { queued = false; regroup(); }); } });
  function regroup() {
    obs.disconnect();
    ul.querySelectorAll(':scope > li.layer-group').forEach(h => h.remove());
    const buckets = new Map(LAYER_GROUPS.map(([k]) => [k, []]));
    for (const li of [...ul.children]) buckets.get(layerGroupOf(li)).push(li);
    for (const [k, name] of LAYER_GROUPS) {
      const rows = buckets.get(k); if (!rows.length) continue;
      const h = document.createElement('li'); h.className = 'layer-group'; h.innerHTML = `<h4>${name}</h4>`;
      rows.forEach((li, i) => li.classList.toggle('grp-cont', i < rows.length - 1));    // keep a group in one column
      ul.append(h, ...rows);
    }
    obs.takeRecords(); obs.observe(ul, { childList: true });
  }
  ul.__regroup = regroup;
  regroup();
}
