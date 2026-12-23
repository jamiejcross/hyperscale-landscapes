// The real survey returns of the Point Cloud style (pipeline survey_points.py; web/js/scene/pointcloud-math.js).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { SURVEY, decodeSurvey, samplePoints, surveyPoints } from '../../web/js/scene/pointcloud-math.js';
import { PALETTES } from '../../web/js/scene/palettes.js';

const file = (head, arrays) => { const h = new TextEncoder().encode(JSON.stringify({ schema: 'hyperscale-landscapes/survey-points@1', none: 255, step_m: 0.2, raised_code: 5, arrays: arrays.map(([k, a]) => [k, a.length]), ...head }));
  const n = new Uint8Array(4); new DataView(n.buffer).setUint32(0, h.length, true); return Uint8Array.from([...n, ...h, ...arrays.flatMap(([, a]) => a)]); };
// 3 x 1 cells of 10 m: bare ground, nothing, a tree with one extra return
const raw = file({ w: 3, h: 1, W_m: 30, H_m: 10, returns: 3 }, [['up', [0, 255, 50]], ['cls', [1]], ['more', [40, 255]], ['sub', [0x0 | (0xf << 4), 0x5]]]);

test('each return comes back at its own place and height, and an empty cell gives none', () => {
  const S = decodeSurvey(raw), all = [...S.x].map((x, i) => [x, S.y[i], Math.round(S.up[i] * 10) / 10, S.cls[i]]).sort((a, b) => a[0] - b[0]);
  assert.deepEqual(all, [[1.25, 8.75, 0, 0], [23.75, 6.25, 8, 1], [28.75, 1.25, 10, 1]]);
});
test('the points stand at their surveyed height, and the scatter fills only where the survey has nothing', () => {
  const S = decodeSurvey(raw), cfg = PALETTES.pointcloud.pc, grid = { nx: 4, ny: 2, dx: 1, dy: 1, Wmm: 3, Hmm: 1 }, z = new Float32Array(8).fill(5), zAt = () => 5;
  const P = surveyPoints(S, { grid, z, zAt, mmPerM: 0.1, cfg });
  assert.equal(P.ground.pos.length, 3); assert.equal(P.trees.pos.length, 6); assert.equal(P.raised.pos.length, 0);
  assert.deepEqual([...P.trees.pos].filter((_, i) => i % 3 === 2).map(v => Math.round((v - 5 - cfg.lift) * 100) / 100).sort(), [0.8, 1]);
  const rest = samplePoints({ grid, z, zAt, count: 200, cfg, keep: x => x > 2 });
  assert.ok(rest.pos.length / 3 > 20 && rest.pos.length / 3 < 120); for (let i = 0; i < rest.pos.length; i += 3) assert.ok(rest.pos[i] > 2);
});
test('every baked file is under 1 MB and decodes to the count its bundle states', () => {
  const dir = new URL('../../data/sites/', import.meta.url), files = readdirSync(dir).filter(f => f.endsWith('.points.bin.gz')); assert.ok(files.length);
  for (const f of files) {
    const data = readFileSync(new URL(f, dir)), b = JSON.parse(gunzipSync(readFileSync(new URL(f.replace('points.bin', 'bundle.json'), dir)))); assert.ok(data.length <= 1_000_000, f);
    const S = decodeSurvey(new Uint8Array(gunzipSync(data)));
    assert.equal(b.survey_points.file, f); assert.equal(b.survey_points.bytes, data.length); assert.equal(S.count, b.survey_points.returns);
    let trees = 0; for (let i = 0; i < S.count; i++) { if (!(S.x[i] >= 0 && S.x[i] <= S.head.W_m && S.y[i] >= 0 && S.y[i] <= S.head.H_m && S.up[i] <= 50.8)) assert.fail(`${f}: a return off the model`); trees += S.cls[i] === SURVEY.TREE; } assert.ok(trees > 1000, f);
  }
});
