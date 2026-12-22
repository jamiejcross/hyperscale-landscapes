// Extra tables for the site layers that carry more than places and distances.
// One function per registry `panel`; each reads the row's bundle section.
import { esc, km, people, where } from './site-layers-math.js';

const table = (caption, head, rows) => `<table class="site-table"><caption>${caption}</caption><thead><tr>${head.map(h => `<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
const n = v => Number(v).toLocaleString('en-GB');

// Who lives nearby, and the official ranks of the area the site stands in.
function community({ sec }) {
  const p = sec.population, d = sec.deprivation, z = d.site, moe = p.within.some(w => w.moe);
  let out = `<p>${esc(sec.statement)}</p>` + table(`People living near the site (MODELLED from ${esc(p.zones)}, ${esc(p.year)})`, ['Within', 'About', 'Between', ...(moe ? ['Survey margin'] : [])],
    p.within.map(w => [km(w.m), people(w.people), `${n(w.low)} and ${n(w.high)}`, ...(moe ? [`± ${n(w.moe ?? 0)}`] : [])]))
    + '<p class="hint">Each area\'s people are counted by the share of its land within the distance, as if they were spread evenly. "Between" gives the areas wholly inside, and every area touched.</p>';
  if (z?.ranks) out += table(`${esc(d.edition)}: the site\'s data zone, ${esc(z.name)} (rank 1 is the most deprived of ${n(d.of)})`, ['Measure', 'Rank'],
    [['Overall', `${n(z.rank)} (decile ${z.decile})`], ...Object.entries(z.ranks).map(([k, v]) => [k, n(v)])]);
  else if (z) out += `<p>The site is in ${esc(z.name)}: ${z.designated ? 'designated' : 'not designated'} as a disadvantaged community in Version 1.0 (2023).</p>`;
  return out;
}

// The connection queue. Demand and generation stay apart: they are never added.
const mw = v => (v ? `${n(v)} MW` : 'no MW given');
function grid({ sec }) {
  const T = sec.totals, side = (k, word) => { const s = T[k]; if (k === 'demand' && sec.demand_listed === false) return `<tr><td>${word}</td><td colspan="3">not listed in these registers</td></tr>`; return `<tr><td>${word}</td><td>${n(s.entries)}</td><td>${n(s.mw)} MW</td><td>${s.largest ? `${esc(s.largest.name)}, ${mw(s.largest.mw)}` : 'none'}</td></tr>`; };
  const sup = sec.supply;
  let out = sup ? `<p>The site is in the ${esc(sup.name)} supply area (${esc(sup.operator)})${sup.m != null ? `, whose substation is ${where(sup)}` : ''}.${sup.offers?.demand ? ` Connection offers asked for there in the past year, for demand: ${n(sup.offers.demand.number)}, for ${n(sup.offers.demand.mw)} MW in all.` : ''}</p>` : '';
  if (sec.site_match?.length) out += `<p>In the queue for this site itself: ${sec.site_match.map(e => `${esc(e.name)}, ${mw(e.mw)} (position ${esc(e.q)}, ${esc(e.status || 'no status')})`).join('; ')}.</p>`;
  out += `<table class="site-table"><caption>Waiting for a connection within ${km(sec.search_m)} (REPORTED), from ${esc(sec.register)}</caption><thead><tr><th scope="col">Type</th><th scope="col">Projects</th><th scope="col">Asked for</th><th scope="col">Largest</th></tr></thead><tbody>${side('demand', 'Demand')}${side('generation', 'Generation and storage')}</tbody></table>`;
  for (const g of sec.queue) out += `<details><summary>${esc(g.name)}, ${g.kv} kV, ${where(g)}: ${g.entries.length} project${g.entries.length === 1 ? '' : 's'}</summary>${table('Largest first', ['Project', 'Type', 'Asked for', 'Status'],
    g.entries.map(e => [e.name, e.side === 'demand' ? `Demand: ${e.kind || 'load'}` : e.kind || 'Generation', mw(e.mw), e.status || 'not given']))}</details>`;
  return `${out}<p class="hint">${esc(sec.caption)} ${esc(sec.statement)}</p>`;
}

// Existing data centres nearby, nearest first.
function facilities({ sec }) {
  const f = sec.facilities, few = f.slice(0, 10);
  return (f.length ? table(`Data centres mapped within ${km(sec.search_m)}`, ['Name', 'Operator', 'Distance'], few.map(d => [d.name, d.operator || 'not given', where(d)])) + (f.length > few.length ? `<p class="hint">And ${f.length - few.length} more, further away.</p>` : '')
    : `<p>No data centre is mapped within ${km(sec.search_m)}.</p>`) + `<p>Telephone exchanges mapped within ${km(sec.search_m)}: ${sec.exchanges || 'none'}.</p>`;
}

// Night lights: the site's own cells, first and last year, and the brightest near it.
function lights({ sec, data }) {
  const L = sec.lights, u = data.unit, v = x => (x == null ? 'no value' : x < data.breaks[0] ? `under ${data.breaks[0]}` : String(x));
  return table(`Brightness at the site (DATA), ${esc(u)}: ${L.cells === 1 ? 'the square that holds the site' : `the average of the ${n(L.cells)} squares the site touches`}`, ['Year', 'Value'],
    [[L.first.year, v(L.first.value)], [L.last.year, v(L.last.value)], ['Change', L.change_pct == null ? 'not given: too dim in the first year' : `${L.change_pct > 0 ? '+' : L.change_pct < 0 ? '−' : ''}${Math.abs(L.change_pct)}%`]])
    + `<p>${L.brightest.value < data.breaks[0] ? `No square within ${km(L.brightest.within_m)} reached ${data.breaks[0]} in ${L.last.year}` : `Brightest square within ${km(L.brightest.within_m)} in ${L.last.year}: ${v(L.brightest.value)}, ${where(L.brightest)}`}.</p><p class="hint">${esc(data.note)}</p>`;
}

export const PANELS = { community, grid, facilities, lights };
export const panelHTML = row => (row.panel && PANELS[row.panel] ? PANELS[row.panel](row) : '');
