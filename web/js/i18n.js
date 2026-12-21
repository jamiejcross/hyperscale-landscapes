// Interface strings live in data/i18n/<lang>.json so they can be translated
// (Gaelic and Scots are possible later additions).
let STRINGS = {};

export async function loadStrings(lang = 'en-GB') {
  const r = await fetch(`data/i18n/${lang}.json`);
  STRINGS = await r.json();
  document.querySelectorAll('[data-i18n]').forEach(el => {
    const key = el.dataset.i18n;
    // A missing key keeps the page's own (English) text rather than showing
    // the bare key; only an element with no text of its own falls back to it.
    if (key in STRINGS) el.textContent = STRINGS[key];
    else {
      console.warn(`i18n: no string for "${key}" in ${lang}`);
      if (!el.textContent.trim()) el.textContent = key;
    }
  });
}

// Every string whose key starts with `prefix` (packed into the offline viewer).
export const stringsWith = prefix => Object.fromEntries(Object.entries(STRINGS).filter(([k]) => k.startsWith(prefix)));

export function t(key, vars = {}) {
  let s = STRINGS[key] ?? key;
  for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, v);
  return s;
}
