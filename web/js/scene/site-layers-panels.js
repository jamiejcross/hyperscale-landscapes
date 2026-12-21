// Extra tables for the site layers that carry more than places and distances.
// One function per registry `panel`; each reads the row's bundle section.
import { esc, km, people } from './site-layers-math.js';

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

export const PANELS = { community };
export const panelHTML = row => (row.panel && PANELS[row.panel] ? PANELS[row.panel](row) : '');
