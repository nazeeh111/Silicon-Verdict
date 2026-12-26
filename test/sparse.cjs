"use strict";
// Cross-check the browser projection against committed inputs without Python or a network.
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
require("../docs/sparse/data.js");
require("../docs/sparse/model.js");
const d = globalThis.SV_SEARCH,
  m = globalThis.SV_MODEL;
const read = (path) =>
  readFileSync(join(__dirname, "../benchmark/sparse", path), "utf8");
const json = (path) => JSON.parse(read(path));
const sha = (s) => createHash("sha256").update(s).digest("hex");
function records(name) {
  const [head, ...rows] = read(name)
    .trimEnd()
    .split(/\r?\n/)
    .map((line) => line.split(","));
  return rows.map((r) => {
    assert.equal(r.length, head.length);
    return Object.fromEntries(head.map((k, i) => [k, r[i]]));
  });
}
const n = (s) => (s === "" ? null : Number(s));
m.validate(d);
const replay = json("orbits/records/trial.json"),
  cert = json("orbits/witnesses.json");
const comparisons = records("orbits/records/first.csv");
const classes = { both: 0, loss: 0, gain: 0, neither: 0 };
let checks = 0;
for (const [i, r] of d.truth.instances.entries()) {
  const raw = comparisons[i];
  assert.deepEqual(r.class, cert[i].case);
  assert.deepEqual(r.outputs, cert[i].outputs);
  assert.deepEqual(r.outputs, [+raw.output_a, +raw.output_b]);
  assert.deepEqual(r.solutions.exact, cert[i].solution);
  assert.equal(r.solutions.exact.charge, +raw.minimum);
  for (const form of ["weighted", "uniform"]) {
    const arms = replay.runs.filter(
      (t) => t.method === "sparse" && t.form === form && t.beam === 12,
    );
    assert.equal(arms.length, 1);
    const query = arms[0].results[i];
    assert.deepEqual(query.class, r.class);
    assert.deepEqual(r.solutions[form], query.programs[0] ?? null);
    assert.equal(
      r.solutions[form]?.charge ?? null,
      n(raw["sparse_" + form + "_12"]),
    );
  }
  classes[m.truthClass(r)]++;
  for (const program of Object.values(r.solutions)) {
    if (!program) continue;
    // Compute whole truth bytes without following the viewer's bit-by-bit evaluator.
    const words = [0xaa, 0xcc, 0xf0];
    for (const [a, b, k] of program.gates) {
      const x = words[a],
        y = words[b];
      words.push([x & y, ~x & y, x & ~y, ~(x | y), x ^ y][k] & 255);
    }
    const outs = program.roots.map(
      (x) => (x < 0 ? 0 : words[x >> 1]) ^ (x & 1 ? 255 : 0),
    );
    assert.deepEqual(outs, r.outputs);
    for (let row = 0; row < 8; row++) {
      const bit = (word) => (word >> row) & 1,
        path = m.run(program, row);
      assert.deepEqual(
        path.steps.map((s) => s.out),
        words.slice(3).map(bit),
      );
      assert.deepEqual(path.output, outs.map(bit));
      checks++;
    }
  }
}
assert.deepEqual(classes, { both: 116, loss: 21, gain: 12, neither: 108 });
assert.equal(checks, 6112);
const pred = json("records/predictions.json");
assert.equal(sha(read("records/predictions.json")), d.predictions);
assert.deepEqual(Object.keys(d.jobs), Object.keys(pred.screen));
for (const [name, r] of Object.entries(d.jobs)) {
  const p = pred.screen[name];
  assert.equal(sha(r.code), p.source);
  assert.equal(r.file, p.source);
  assert.equal(r.ticks, p.logic.ticks);
  assert.equal(r.area, p.area_um2);
  assert.equal(r.ideal, p.ideal.period_fs);
  assert.equal(r.map, p.map);
}
for (const [run, cohort] of Object.entries(pred.cohorts)) {
  for (const [key, p] of Object.entries(cohort)) {
    const o = d.tables[run][key];
    assert.deepEqual(o.jobs, p.available);
    assert.deepEqual(o.pairs, p.samples);
    assert.equal(o.control, p.ballots.base.chosen);
    assert.equal(o.chosen, p.ballots.sparse.chosen);
  }
}
let ps = 0,
  ballots = 0;
function review(dir, expected) {
  const times = records(dir + "/timing.csv");
  assert.equal(times.length, 2 * 32 * 8 * expected);
  for (const r of times) {
    for (const corner of ["tt", "ss", "ff"])
      for (const side of ["both", "left", "right"]) {
        const result = m.selection(
          d,
          r.run,
          r.case,
          corner,
          side,
          r.interpretation,
        );
        const item = result.rows.find((v) => v.key === r.label);
        assert.equal(item.job ?? "", r.job);
        assert.equal(item.cost, n(r.local_cost));
        assert.equal(item.value, n(r[corner + "_" + side + "_fs"]));
        ps++;
      }
  }
  const decisions = records(dir + "/decisions.csv").filter(
    (r) => r.policy === "sparse",
  );
  assert.equal(decisions.length, 2 * 32 * expected);
  for (const r of decisions) {
    const v = m.selection(d, r.run, r.task, "tt", "both", r.interpretation);
    assert.equal(v.chosen.key, r.chosen);
    assert.equal(v.effect, n(r.control_minus_chosen_fs));
    assert.equal(v.regret?.toFixed(6) ?? "", r.loss_pct);
    assert.equal(
      v.regret == null ? "unresolved" : v.incomplete ? "lower_bound" : "exact",
      r.loss_status,
    );
    ballots++;
  }
}
review("records", 2);
assert.equal(d.branchReceipts.length, 4);
assert.equal(d.counts.branch, 216);
review("fanout/records", 1);
function reject(alter, reason) {
  const x = structuredClone(d);
  alter(x);
  assert.throws(() => m.validate(x), reason);
}
const first = (x) => x.truth.instances[0].solutions.exact;
reject((x) => (first(x).gates[0][0] = -1), /Bad gate/);
reject((x) => (first(x).roots = []), /Bad output/);
reject((x) => (first(x).roots[0] = 180), /Bad output/);
reject((x) => (first(x).roots[1] ^= 1), /Incorrect circuit/);
reject((x) => first(x).charge++, /Cost/);
reject((x) => (x.tables.first.p1m2.chosen = "split"), /Selection/);
reject((x) => x.jobs["p1m2-sparse"].period.tt.both[1]++, /Period/);
reject((x) => x.counts.connected++, /Coverage/);
console.log(
  JSON.stringify({
    checks,
    classes,
    sources: Object.keys(d.jobs).length,
    periods: ps,
    ballots,
    mutations: 8,
  }),
);
