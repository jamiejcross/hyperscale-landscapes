// The site layers' rows in the layer list (shared by the web app and the
// offline viewer): a tick box, then, while it is on, its legend, any opacity
// slider and the table of nearest places. All off by default. A class drape
// switches off any other drape (surface water, emissions, another site layer).
// legendSlots: { row id: element }, a place outside the list for a row's legend as
// well (the web app's Legends panel); onLegend(id, on) says when it has something.
// Returns { setRing(on) }: the legends also name what is drawn on the detail ring.
import { nearestHTML, rowCount, setYear, siteLegend, siteLegendHTML, swatchCSS, yearOf, esc } from './site-layers-math.js';
import { panelHTML } from './site-layers-panels.js';

export function mountSiteLayers(ul, scene, rows, { grid, heights, shown = [], opacity = {}, whyButton, whyBox, text, legendSlots = {}, onLegend = () => {}, onChange = () => {} }) {
  const legends = []; let ring = false;
  for (const [id, slot] of Object.entries(legendSlots)) if (!rows.some(r => r.id === id)) { slot.textContent = ''; onLegend(id, false); }
  ul.querySelectorAll('[data-site-layer]').forEach(b => b.closest('li').remove());
  scene.setSiteLayers(rows, { grid, heights, shown });
  for (const [id, v] of Object.entries(opacity)) scene.setSiteOpacity(id, v);
  for (const row of rows) {
    const li = document.createElement('li'), on = scene.siteShown.has(row.id), drape = row.kind === 'drape';
    li.dataset.group = row.group;
    const G = row.data?.grid;
    if (G) setYear(row.data, yearOf(row.data), grid.Wmm / grid.mmPerM, grid.Hmm / grid.mmPerM);
    const image = row.data?.image, first = !drape ? null : image ? [{ colour: '#cbb994' }] : row.classes || row.data.legend;
    const swatch = drape ? `background:linear-gradient(90deg,${first.map((c, i) => `${c.colour} ${i / first.length * 100}% ${(i + 1) / first.length * 100}%`).join(',')})` : swatchCSS({ colour: row.types[0].colour, hatch: row.types[0].pins ? null : row.types[0].hatch });
    const op = scene.siteOpacity?.[row.id];
    li.innerHTML = `<label class="check"><input type="checkbox"${on ? ' checked' : ''} data-site-layer="${row.id}"${drape ? ' data-drape' : ''}><span class="swatch" style="${swatch}"></span>${row.name}${rowCount(row)}${whyButton(text('preview.why'))}</label>
      <div class="site-detail"${on ? '' : ' hidden'}><div data-site-legend>${siteLegendHTML(row)}</div>
        ${drape && (image || row.data.classes.length) ? `<label class="range">Opacity<input type="range" min="0.2" max="1" step="0.05" value="${op}" data-site-opacity><output>${Math.round(op * 100)}%</output></label>` : ''}
        ${panelHTML(row)}${drape ? '' : nearestHTML(row)}</div>
      ${whyBox(`<p>${row.why}</p><p class="hint">${row.label}. Retrieved ${row.sec.fetched}.${row.sec.caveat && !drape ? ` ${row.sec.caveat}` : ''}</p>`)}`;
    li.dataset.siteLabel = row.label;
    if (drape) li.dataset.assumed = `${row.name}: class colours and opacity.`;
    else li.dataset.assumed = `${row.name}: outlines simplified to ${row.sec.tolerances_m?.clip ?? 2} m on the model.`;
    ul.append(li);
    const slot = legendSlots[row.id];
    const legend = () => {
      li.querySelector('[data-site-legend]').innerHTML = siteLegendHTML(row, { ring });
      li.dataset.legend = JSON.stringify(siteLegend(row, { ring }));     // for the key drawn into saved images
      if (!slot) return;
      const on = li.querySelector('[data-site-layer]').checked;
      slot.innerHTML = on ? `<h4>${esc(row.name)}${G ? `, ${yearOf(row.data)}` : ''}</h4>${siteLegendHTML(row, { ring })}<p class="leg-note">${esc(row.label)}. ${esc(row.data?.note || '')}</p>` : '';
      onLegend(row.id, on);
    };
    legends.push(legend); legend();
    const box = li.querySelector('[data-site-layer]'), det = li.querySelector('.site-detail');
    box.onchange = () => { det.hidden = !box.checked; legend(); if (box.checked && drape) clearOthers(box); scene.showSiteLayer(row.id, box.checked); onChange(); };
    const o = li.querySelector('[data-site-opacity]');
    if (o) { o.oninput = () => { scene.setSiteOpacity(row.id, +o.value); o.nextElementSibling.textContent = `${Math.round(o.value * 100)}%`; }; o.onchange = () => onChange(); }
  }
  // One class drape at a time: the others' boxes go off, and say so to their own rows.
  const others = () => [...ul.querySelectorAll('[data-drape], [data-water="runoff"], [data-pollution="naei"]')];
  function clearOthers(box) { for (const b of others()) if (b !== box && b.checked) { b.checked = false; b.dispatchEvent(new Event('change')); } }
  for (const b of ul.querySelectorAll('[data-water="runoff"], [data-pollution="naei"]')) b.addEventListener('change', () => {
    if (!b.checked) return;
    for (const d of ul.querySelectorAll('[data-drape]')) if (d.checked) { d.checked = false; d.closest('li').querySelector('.site-detail').hidden = true; for (const f of legends) f(); onChange(); }
  });
  return { setRing(on) { if (ring !== !!on) { ring = !!on; for (const f of legends) f(); } } };
}
