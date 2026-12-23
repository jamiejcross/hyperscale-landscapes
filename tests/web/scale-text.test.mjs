// What an output says about its vertical scale, and the default it starts from.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { scaleText } from '../../web/js/scene/caption.js';
import { captionLine } from '../../web/js/scene/datacentre-math.js';
import { makeProjection, printedRelief } from '../../web/js/geo.js';

const read = p => readFileSync(new URL(`../../${p}`, import.meta.url), 'utf8');

test('the stated scale follows the shared table (the Python tier reads the same one)', () => {
  const { cases } = JSON.parse(read('pipeline/tests/fixtures/scale_text.json'));
  assert.ok(cases.length >= 5);
  for (const [z, b, text] of cases) assert.equal(scaleText(z, b), text, `×${z}, ×${b}`);
  for (const [z, b] of cases) assert.doesNotMatch(scaleText(z, b), /exaggerated ×1(;|$)/);
});

test('both tool pages start at ×1, and keep ×1.5, ×2 and ×3', () => {
  for (const page of ['web/scotland/index.html', 'web/new-york/index.html']) {
    const sel = read(page).match(/<select name="zExag">(.*?)<\/select>/)[1];
    assert.deepEqual([...sel.matchAll(/value="([\d.]+)"/g)].map(m => +m[1]), [1, 1.5, 2, 3], page);
    assert.deepEqual([...sel.matchAll(/value="([\d.]+)" selected/g)].map(m => +m[1]), [1], page);
  }
});

test('no scene code falls back to a stretched terrain', () => {
  for (const f of ['scene', 'props', 'geology', 'extras', 'ring', 'apron', 'carto']) {
    assert.doesNotMatch(read(`web/js/scene/${f}.js`), /zExag\s*(=|\?\?|\|\|)\s*(1\.\d|[2-9])/, f);
  }
});

test('the proposed data centre\'s caption reads well at ×1', () => {
  const plan = { items: [], zones: [], outside: 0 };
  assert.match(captionLine({ red_line: null }, plan, { zExag: 1 }), /terrain and buildings at true height, buildings on level platforms/);
  assert.match(captionLine({ red_line: null }, plan, { zExag: 2 }), /terrain ×2, buildings true height on level platforms/);
});

test('printed relief: 28.5 m on a 3.2 km model is 1.3 mm at 150 mm, and doubles at ×2', () => {
  const p = { widthM: 3200, heightM: 1600 };
  assert.equal(printedRelief(28.5, p, 150).toFixed(1), '1.3');
  assert.equal(printedRelief(28.5, p, 150, 2).toFixed(1), '2.7');
  const q = makeProjection({ minLat: 56, maxLat: 56.02, minLon: -3.01, maxLon: -3 });   // taller than wide
  assert.ok(Math.abs(printedRelief(100, q, 200) - 100 * 200 / q.heightM) < 1e-12);
});
