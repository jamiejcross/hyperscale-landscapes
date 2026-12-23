// Accuracy and age: the same records as the Python tier.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { bundleContext, qualityRecords, qualityRows, surveyPhrase } from '../../web/js/quality.js';

const read = p => JSON.parse(fs.readFileSync(new URL(`../../${p}`, import.meta.url)));
const reg = read('data/quality.json');
read('pipeline/tests/fixtures/quality.json').forEach((c, i) => test(`records, case ${i + 1}`, () => {
  const r = qualityRecords(reg, c.ctx);
  for (const k of Object.keys(c.records)) assert.deepEqual(r[k], c.records[k]);
  assert.equal(surveyPhrase(reg, c.ctx.programmes), c.phrase);
}));
test('unknown values read "not stated"', () => {
  const rows = qualityRows(qualityRecords(reg, { region: 'GB-SCT', terrain: '' }).terrain);
  assert.deepEqual(rows[0], ['Surveyed or mapped', 'not stated', null]);
  assert.ok(rows.every(([, v]) => v !== null && !/null|undefined/.test(v)));
});
test('assumed share of supports from the bundle', () => {
  const b = { props: { structures_summary: { supports: 8, support_height_sources: { assumed: 6, tagged: 2 } } } };
  assert.equal(bundleContext(b, null, 'GB-SCT').assumed.power, 0.75);
  assert.equal(bundleContext({}, null, 'GB-SCT').assumed.power, null);
});
