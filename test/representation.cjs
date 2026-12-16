"use strict";
const assert = require("node:assert/strict");
const { readFileSync: read } = require("node:fs");
const { resolve, join } = require("node:path");
const base = resolve("docs/representation"),
  study = resolve("benchmark/representation/records");
const json = (file) => JSON.parse(read(join(study, file + ".json"), "utf8"));
const stored = read(join(base, "data.js"), "utf8");
const data = JSON.parse(
  stored.trim().match(/^window\.SVPresentations=(.*);$/)[1],
);
const book = json("programs"),
  priors = json("forecast"),
  diagnostic = json("recovered/task-results");
const sides = ["left", "right"],
  modes = ["base", "names", "order", "both"];
const panels = sides.map((side) =>
  modes.map((mode) => json("recovered/" + mode + "-" + side)),
);
const pretty = (x) => (x / 1000).toFixed(3);
const signed = (x) => (x > 0 ? "+" : x < 0 ? "−" : "") + pretty(Math.abs(x));
const tasks = book.sample.concat(book.stress);
assert.equal(data.diagnostic_only, true);
assert.equal(data.approved, false);
assert.equal(data.physical, false);
assert.equal(data.official, "withheld");
assert.equal(data.sha256, diagnostic.evidence_sha256);
assert.deepEqual(data.methods, ["signed", "split", "direct", "binary", "fold"]);
assert.deepEqual(data.groups, { sample: book.sample, stress: book.stress });
assert.deepEqual(Object.keys(data.rows).sort(), tasks.slice().sort());
let checked = 0;
for (const t of tasks) {
  const z = data.rows[t];
  if (diagnostic.excluded[t]) {
    assert(!z.views);
    assert(z.issues.length);
    continue;
  }
  assert.equal(data.methods[z.pick], priors.decisions[t].pick.ideal);
  assert.equal(data.methods[z.pick], priors.decisions[t].pick.calibrated);
  for (const corner of ["tt", "ff", "ss"]) {
    const recorded = diagnostic.qualified[t][corner];
    data.methods.forEach((name, i) => {
      const expected = panels.map((side) =>
        side.map((table) => {
          const view = table.observations[t + "_" + name];
          assert.deepEqual(view.issues, []);
          const setup = view.routed.views[corner].setup_slack_fs;
          assert.equal(setup.length, 8);
          checked++;
          return 20000000 - Math.min(...setup);
        }),
      );
      assert.deepEqual(z.views[corner][i], expected);
      assert.equal(Math.max(...expected.flat()), recorded.cost_fs[name]);
    });
  }
}
assert.equal(checked, Object.keys(diagnostic.qualified).length * 3 * 40);
function example(t, corner, a, b) {
  const r = diagnostic.qualified[t][corner],
    m = data.methods;
  const actual = data.rows[t].views[corner],
    gaps = actual[a].flat().map((v, i) => v - actual[b].flat()[i]);
  return {
    gaps: gaps.map(signed),
    raw: actual[a]
      .flat()
      .flatMap((v, k) => [pretty(v), pretty(actual[b].flat()[k])]),
    leads: actual[a]
      .flat()
      .flatMap((v, k) => [v < actual[b].flat()[k], v > actual[b].flat()[k]]),
    max: m.map((name) => pretty(r.cost_fs[name])),
    best: r.best,
    savings: ["representations", "arithmetic", "arithmetic_fold"].map((k) => [
      signed(r.search[k].left.saved_fs),
      signed(r.search[k].right.saved_fs),
    ]),
    flip: Math.min(...gaps) < 0 && Math.max(...gaps) > 0,
    strong: Math.min(...gaps) > 50000 || Math.max(...gaps) < -50000,
  };
}
if (require.main === module)
  console.log(
    "Verified",
    checked,
    "displayed periods against raw endpoint tables",
  );
module.exports = { base, data, tasks, example };
