"use strict";
const assert = require("node:assert/strict");
require("../docs/polarity/data.js");
require("../docs/polarity/model.js");
const data = globalThis.SV_POLARITY;
const build = globalThis.polarityStudy;
const app = build(structuredClone(data));
const keys = Object.keys(app.orders);
const summary = (first = false) =>
  keys.map((k) => {
    const { size, found, tasks, large } = app.score(k, first);
    return [size, found, tasks, large];
  });
assert.deepEqual(summary(), [
  [111, 56, 32, 0],
  [111, 48, 30, 0],
  [111, 14, 11, 0],
  [111, 6, 6, 1],
]);
assert.deepEqual(summary(true), [
  [105, 52, 32, 0],
  [106, 45, 30, 0],
  [107, 13, 11, 0],
  [107, 6, 6, 1],
]);
for (const task of app.group("consensus")) {
  assert.equal(app.search("all", "all", task).length, 45);
  for (const k of keys)
    assert.deepEqual(
      app
        .search(k, "all", task)
        .map((p) => p.nominations[k])
        .sort(),
      [1, 2, 3],
    );
}
const shared = app
  .search("scenarios")
  .filter((p) => p.methods.includes("margin"));
assert.equal(shared.length, 75);
assert.equal(shared.filter((p) => p.kind === "flip").length, 40);
assert.equal(app.featured.id, "p3v0-digits-csa");
assert.deepEqual(app.featured.methods, ["reference"]);
assert.deepEqual(
  [app.featured.x, app.featured.y, app.featured.votes],
  [-56006, 53565, 0],
);
assert.equal(app.search("all", "tie").length, 46);
assert.equal(app.search("margin", "tie").length, 0);
assert.equal(app.comparisonCsv(app.pairs).trimEnd().split("\r\n").length, 1666);
assert.equal(
  app.timingCsv("all", "pooled").trimEnd().split("\r\n").length,
  641,
);
assert.deepEqual(
  Object.keys(app.rules).map((k) => app.summary("all", k).loss),
  [1497031, 1497031, 1862737, 1464808, 1388574],
);
assert.deepEqual(
  Object.keys(app.studies).map((k) => app.summary(k, "pooled").gain),
  [108457, 0, 108457, 0],
);
assert.equal(app.summary("all", "pooled").switches, 3);
assert.equal(app.inspect("p4v3", "pooled").gain, 88501);
for (const mode of ["separate", "persistent", "routed"]) {
  const low = (x) => app.range(mode, x).low;
  const t = mode === "routed" ? 51175 : 29011;
  const n = mode === "routed" ? 67375 : 29936;
  assert(low(t - 1) > 0);
  assert(low(t) === 0);
  assert(low(n - 1) === 0);
  assert(low(n) < 0);
  for (const [score, code] of Object.entries(data.models[mode].scores)) {
    const tick = Math.floor(code / 2) * 5 + (code % 2);
    assert(app.range(mode, tick).scores.includes(+score));
    if (tick) assert(!app.range(mode, tick - 1).scores.includes(+score));
  }
}
for (const bad of [-1, 0.5, 250001, NaN])
  assert.throws(() => app.range("routed", bad));
assert.throws(() => app.range("constructor", 0));
for (const mutate of [
  (d) => (d.physical = true),
  (d) => d.pairs.pop(),
  (d) => d.tasks.p4v3.candidates.weave.loss++,
  (d) => d.tasks.p4v3.candidates.weave.fs.pop(),
  (d) => d.models.persistent.first_tie--,
  (d) => (d.pairs.find((p) => p[4].margin === 2)[4].margin = 1),
  (d) =>
    d.pairs.forEach((p) => {
      for (const k in p[4]) if (p[4][k] !== 1) delete p[4][k];
    }),
]) {
  const changed = structuredClone(data);
  mutate(changed);
  assert.throws(() => build(changed));
}
console.log(
  "Checked 640 sources, 1,665 pairs, four ranked shortlists and all score thresholds.",
);
