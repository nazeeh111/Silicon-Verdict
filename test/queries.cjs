"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const dir = path.resolve("docs/queries");
const read = (k) =>
  JSON.parse(
    fs.readFileSync(
      path.resolve("benchmark/cutoff/records", k + ".json"),
      "utf8",
    ),
  );
const db = JSON.parse(
  fs
    .readFileSync(path.join(dir, "data.js"), "utf8")
    .trim()
    .match(/^window\.SVQueries=(.*);$/)[1],
);
const proof = read("proofs");
const answer = read("results");
const book = read("programs");
const stages = ["base-left", "base-right", "names-left", "names-right"];
const methods = ["signed", "split", "direct", "binary", "fold"];
const raw = stages.map(read);
const choices = read("forecast").selected;
const policies = ["adaptive", "one_shot", "historical", "canonical", "witness"];
assert.equal(db.approved, false);
assert.equal(db.physical, false);
assert.equal(db.source, answer.evidence_sha256);
assert.equal(db.unit, "fs");
assert.deepEqual(db.tasks, book.sample);
assert.deepEqual(db.methods, methods);
assert.equal(db.tasks.length, 88);
let n = 0;
for (const k of db.tasks) {
  const info = db.byTask[k];
  assert.deepEqual(
    info.order.map((i) => db.methods[i]),
    choices[k].visit,
  );
  for (let i = 0; i < 5; i++)
    for (let j = 0; j < 4; j++) {
      const period =
        raw[j].observations[k + "_" + methods[i]].routed.views.tt.period_fs;
      assert.equal(info.periods[i][j], period);
      n++;
    }
  for (const strategy of policies) {
    const trial = readProof(k, strategy);
    assert.equal(trial.calls, info.queries[strategy].length);
    assert.deepEqual(
      trial.trace.map(([m, j, t]) => {
        const i = methods.indexOf(m);
        assert.equal(info.periods[i][j], t);
        return 4 * i + j;
      }),
      info.queries[strategy],
    );
    assert.equal(
      trial.optimum,
      Math.min(...info.periods.map((row) => Math.max(...row))),
    );
    assert.equal(
      trial.optimum,
      Math.max(...info.periods[methods.indexOf(trial.winner)]),
    );
  }
}
function readProof(k, strategy) {
  const x = proof.proofs[k];
  return strategy === "witness" ? x.witness : x.formal[strategy];
}
function bounds(observations) {
  const lower = methods.map(() => 1),
    counts = methods.map(() => 0);
  for (const [m, j, t] of observations) {
    const i = methods.indexOf(m);
    lower[i] = Math.max(lower[i], t);
    counts[i]++;
  }
  const lo = Math.min(...lower),
    hi = Math.min(...lower.map((x, i) => (counts[i] === 4 ? x : 20000000)));
  return [lo, hi];
}
assert.equal(n, 1760);
if (require.main === module)
  console.log("All 440 sequences and 1760 periods matched.");
module.exports = { db, policies, answer, methods, dir, readProof, bounds };
