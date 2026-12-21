// Extra tables for the site layers that carry more than places and distances.
// One function per registry `panel`; each reads the row's bundle section.
export const PANELS = {};
export const panelHTML = row => (row.panel && PANELS[row.panel] ? PANELS[row.panel](row) : '');
