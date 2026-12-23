// Killean: the coarse terrain leaves the open sea a metre or two above 0, so the
// screen's heights put it at sea level. The print must not read those heights.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const src = f => readFileSync(new URL(`../../web/js/${f}`, import.meta.url), 'utf8');

test('the sea is lowered on a copy of the heights, for the screen only', () => {
  const s = src('geom/model.js'), a = s.indexOf('let heights = H.z;'), b = s.indexOf('// ---- Land ----');
  assert.ok(a > 0 && b > a);
  assert.match(s.slice(a, b), /heights = Float32Array\.from\(H\.z\)/);       // a copy: H.z builds the print
  assert.doesNotMatch(s.slice(a, b), /H\.z\[[^\]]*\]\s*=[^=]/);
  assert.doesNotMatch(s.slice(b, s.lastIndexOf('return { grid, layers')), /\bheights\[/);
});
