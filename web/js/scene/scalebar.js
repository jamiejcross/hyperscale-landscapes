// Scale bar for the preview (screen only; not in saved images). Pure helpers,
// so Node can test them; scene.js owns the element.
//
// A perspective view has no single scale, so the bar is measured at the point
// the camera looks at, across the screen (horizontal ground distance there).
// It says nothing about vertical distances: heights may be exaggerated, and
// the caption states by how much.

// Ground metres per CSS pixel at distance `d` (mm) from a camera with vertical
// field of view `fovDeg`, in a view `heightPx` CSS pixels tall.
export function metresPerPx(d, fovDeg, heightPx, mmPerM) {
  if (!(d > 0 && heightPx > 0 && mmPerM > 0)) return null;
  return 2 * d * Math.tan(fovDeg * Math.PI / 360) / heightPx / mmPerM;
}

// The longest 1, 2 or 5 x 10^n metres that fits in `maxPx` pixels. With
// units 'us' (New York), 1, 2 or 5 x 10^n feet, or miles from a mile up.
export function niceBar(mPerPx, maxPx = 120, units = 'metric') {
  if (!(mPerPx > 0)) return null;
  if (units === 'us') {
    const FT = 1 / 0.3048, maxFt = mPerPx * maxPx * FT;
    const nice = x => { const p = 10 ** Math.floor(Math.log10(x)); return [5, 2, 1].map(k => k * p).find(v => v <= x); };
    if (maxFt >= 5280) {
      const mi = nice(maxFt / 5280), m = mi * 5280 / FT;
      return { metres: m, px: m / mPerPx, label: `${+mi.toFixed(3)} mi` };
    }
    const ft = nice(maxFt), m = ft / FT;
    return { metres: m, px: m / mPerPx, label: `${ft.toLocaleString('en-US')} ft` };
  }
  const max = mPerPx * maxPx, p = 10 ** Math.floor(Math.log10(max));
  const m = [5, 2, 1].map(k => k * p).find(v => v <= max);
  return { metres: m, px: m / mPerPx, label: m >= 1000 ? `${+(m / 1000).toFixed(3)} km` : `${+m.toFixed(3)} m` };
}
