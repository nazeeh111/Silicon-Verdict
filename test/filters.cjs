"use strict";
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { createHash } = require("node:crypto");
require("../docs/filters/data.js");
require("../docs/filters/model.js");
const data = globalThis.SV_FILTERS;
const app = globalThis.filterStudy(data);
const load = (name) =>
  readFileSync("benchmark/sparse/fir/records/" + name, "utf8");
const hash = createHash("sha256").update(load("timing.csv")).digest("hex");
assert.equal(hash, data.timing_sha256);
const [head, ...rows] = load("timing.csv")
  .trim()
  .split("\n")
  .map((r) => r.split(","));
assert.equal(rows.length, 640);
for (const row of rows) {
  const item = Object.fromEntries(row.map((v, i) => [head[i], v]));
  const source = app.tasks[item.task].jobs[item.job.split("-")[1]];
  assert.equal(source.map, item.map);
  assert.equal(source.loss, +item.loss_fs);
  assert.deepEqual(
    source.periods,
    data.contexts.map((c) => +item[c]),
  );
}
for (const key of app.keys)
  for (const rule of Object.keys(app.rules)) {
    const out = app.csv(key, rule).trim().split("\n");
    assert.equal(out.length, 11);
    assert(
      out
        .slice(1)
        .every((line) => line.split(",").length === out[0].split(",").length),
    );
  }
const score = app.compare("fitted");
assert.deepEqual(
  [score.changed.length, score.worse, score.better, score.cost, score.worst],
  [11, 9, 2, 470246, 152956],
);
const saved = JSON.parse(load("summary.json"));
for (let f = 0; f < 8; f++) {
  const o = app.compare("fitted", String(f));
  assert.equal(o.total, 56);
  assert.equal(o.cost, -saved.leave_one_out[f].contrast.total_fs);
}
for (const clean of [false, true])
  for (const unique of [false, true]) {
    for (const sample of ["all", "other", "reference", "stress"]) {
      const v = app.panel(clean, unique, sample);
      assert.equal(
        app.pairCsv(v).trim().split("\n").length,
        v.pairs.length + 1,
      );
      if (["reference", "stress"].includes(sample))
        assert.equal(v.wide.length, 0);
    }
  }
assert.equal(app.tasks.f2v0.jobs.digits.loss, 12387);
assert.equal(app.tasks.f2v0.jobs.sparse.loss, 152956);
assert.equal(app.panel(true, true).pairs.length, 2527);
assert.equal(app.panel(false, false).wide.length, 4);
assert.equal(app.panel(true, false).wide.length, 2);
for (const f of [
  (o) => (o.tasks.f2v0.candidates[0].periods[0] = 0),
  (o) => (o.physical = true),
  (o) => o.tasks.f1v6.candidates[2].loss++,
  (o) => (o.tasks.f2v4.choices.fitted = "unknown"),
  (o) => o.studies.all.pairs.reference.ties++,
]) {
  const copy = structuredClone(data);
  f(copy);
  assert.throws(() => globalThis.filterStudy(copy), /consistency/);
}
console.log(
  "All 640 sources, 576 CSV exports, 16 pair views and eight omissions checked against the public records.",
);
