// Independent integer calculation of the entire score and two-order population.
"use strict";
const path = require("node:path");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const crypto = require("node:crypto");
const zlib = require("node:zlib");
const engine = require("./engine.js");
const base = path.resolve(__dirname, "analysis");
const raw = zlib.inflateSync(
  fs.readFileSync(path.join(base, "periods.json.z")),
);
const info = JSON.parse(fs.readFileSync(path.join(base, "periods.json")));
assert.equal(
  crypto.createHash("sha256").update(raw).digest("hex"),
  info.tables,
);
const paths = JSON.parse(raw);
const outcomes = JSON.parse(fs.readFileSync(path.join(base, "outcomes.json")));
const detailed = JSON.parse(fs.readFileSync(path.join(base, "windows.json")));
let tests = 0;
for (const depth of [112, 108])
  for (const corner of ["ff", "tt", "ss"]) {
    const key = depth + "/" + corner;
    const order = ["carrytile", "carryfliptile"].map((name) => {
      const ref = name + "-b" + key;
      const layout = paths[ref];
      for (const c of [0, 1])
        assert.equal(
          engine.extreme(layout, c).clearance,
          outcomes.clearance_fs[ref + "/" + c],
        );
      return layout;
    });
    const pop = engine.enumerate(order);
    const expected = outcomes.clocks[key].floors;
    for (const minimum of [0, 1, 4])
      for (const clock of ["common", "separate"])
        for (const test of ["arithmetic", "control", "targets", "word"]) {
          const check = engine.optimize(
            pop,
            test,
            minimum,
            clock === "common",
            25000,
          );
          const row = expected[minimum][clock][test];
          assert.equal(check.fraction, row.fraction);
          assert.deepEqual(check.requests_ps, row.requests_ps);
          assert.deepEqual(
            [...check.classes.keys()].sort(),
            Object.keys(row.classes).sort(),
          );
          tests++;
        }
    for (const [tolerance, curve] of Object.entries(
      detailed.panels[key].curves,
    )) {
      const points = engine.frontier(pop, 0, Number(tolerance));
      assert.deepEqual(
        points.map((p) => [
          p.separation_ps,
          p.fraction,
          p.requests_ps,
          [...p.classes.keys()].sort(),
        ]),
        curve.map((p) => [
          p.separation_ps,
          p.fraction,
          p.example_ps,
          Object.keys(p.classes).sort(),
        ]),
      );
      for (const shared of [true, false]) {
        const check = engine.optimize(
          pop,
          "word",
          0,
          shared,
          Number(tolerance),
        );
        const row = shared
          ? curve.find((x) => x.separation_ps === 0)
          : curve.at(-1);
        assert.equal(check.fraction, row?.fraction || "0");
        tests++;
      }
    }
  }
assert.equal(tests, 192);
assert.throws(() => engine.optimize([], "word", 0, false, -1));
assert.equal(engine.population, 36893488147419103232n);
console.log(
  "Checked 24 separation curves, 24 extrema and",
  tests,
  "independent exact coverage calculations.",
);
