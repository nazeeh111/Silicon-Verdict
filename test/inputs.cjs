"use strict";
// Compare the browser's class-based calculation with the archived rational means.
// No browser, server or third-party modules are needed.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const data = require("../docs/inputs/data.js");
const M = require("../docs/inputs/model.js");
const population = require("../asic/carrytile/bypass/records/directions/population.json");
const read = (file) =>
  fs.readFileSync(path.resolve(__dirname, "..", file), "utf8");
const records = read("asic/carrytile/bypass/records/directions/classes.csv")
  .trim()
  .split(/\r?\n/);
const keys = records.shift().split(",");
const rows = records.map((line) =>
  Object.fromEntries(line.split(",").map((v, i) => [keys[i], v])),
);
const rational = (s) => {
  const [a, b = 1] = s.split("/").map(Number);
  return a / b;
};
const close = (observed, expected) =>
  assert.ok(Math.abs(observed - expected) < 1e-8, observed + " vs " + expected);

// Load the actual browser scripts in page order. Guard against broken element
// references separately from the browser's layout and interaction checks.
const html = read("docs/inputs/index.html");
const scripts = Array.from(
  html.matchAll(/<script defer src="([^"]+)"/g),
  (m) => m[1],
);
assert.deepEqual(scripts, ["data.js", "model.js", "view.js"]);
const context = vm.createContext({ window: {} });
for (const name of scripts.slice(0, 2))
  vm.runInContext(read("docs/inputs/" + name), context);
assert.equal(
  vm.runInContext(
    "svInputs.report(window.SV_INPUTS,svInputs.start).changes",
    context,
  ),
  2,
);
const nodes = [...html.matchAll(/\bid="([^"]+)"/g)].map((m) => m[1]);
assert.equal(nodes.length, new Set(nodes).size);
const view = read("docs/inputs/view.js");
new vm.Script(view);
for (const [, id] of view.matchAll(/\b(?:byId|write)\(\s*"([^"]+)"/g))
  assert.ok(nodes.includes(id), "Missing field " + id);

assert.equal(data.inputs, String(2n ** 65n));
assert.equal(data.inputs, population.inputs);
assert.deepEqual(
  Object.keys(data.layouts).sort(),
  Object.keys(M.layouts).sort(),
);
for (const invalid of [
  { physical: true },
  { approved: true },
  { decision: "GO" },
  { evidence: "different" },
])
  assert.throws(() => M.report({ ...data, ...invalid }, M.start), /evidence/);
for (const hash of [
  "",
  "#constructor.ff.50.1.32",
  "#carrytile-tagged.__proto__.0.0.1",
  "#carrytile-matched.ff.0.1.33",
  "#carrytile-matched.ff.10001.1.32",
  "#carrytile-matched.ff.001.0.1",
  "#carrytile-matched.ff.NaN.0.1",
  "#carrytile-matched.ff.-1.0.2",
  "#carrytile-matched.ff.0.2.32",
  "#carrytile-matched.ff.0.0.1.extra",
])
  assert.deepEqual(M.parse(hash), M.start);

let classCount = 0,
  crossoverCount = 0,
  shareCount = 0;
for (const layout of Object.keys(M.layouts))
  for (const corner of Object.keys(M.corners)) {
    const state = { ...M.start, layout, corner };
    const panel = M.report(data, state);
    const expected = population.layouts[layout][corner];
    for (const [item, key] of Object.entries({
      earlier: "old",
      rescored: "same",
      recovered: "recovered",
      complete: "exact",
      visible: "exact_visible",
      equal: "equal_classes",
    })) {
      const original = expected.groups[key];
      assert.equal(panel[item].count, BigInt(original.weight));
      close(panel[item].gap, rational(original.mean_gap_fs));
    }
    assert.equal(panel.added.length, Number(expected.counts.recovered_classes));
    assert.equal(panel.peak, Number(expected.unconditional_gap_fs));
    close(
      panel.rescored.gap - panel.earlier.gap,
      rational(expected.change_fs.rescoring),
    );
    close(
      panel.complete.gap - panel.rescored.gap,
      rational(expected.change_fs.recovered_inputs),
    );
    close(
      panel.complete.gap - panel.earlier.gap,
      rational(expected.change_fs.total),
    );
    close(M.mix(panel, "natural").gap, panel.complete.gap);

    // The share only changes the mixture. Check every point and every class
    // independently, then combine all classes with the endpoint and natural URLs.
    const same = rational(expected.groups.same.mean_gap_fs);
    const recovered = rational(expected.groups.recovered.mean_gap_fs);
    let flips = 0;
    for (let share = 0; share <= 10000; share++) {
      const { gap, percent } = M.mix(panel, share);
      const actual = { ...state, share };
      assert.equal(percent, share / 100);
      close(gap, same + (share / 10000) * (recovered - same));
      assert.equal(M.parse(M.serialize(actual)).share, share);
      if (share && M.mix(panel, share - 1).gap * gap < 0) {
        assert.ok(
          panel.crossing > (share - 1) / 100 && panel.crossing < percent,
        );
        flips++;
      }
      shareCount++;
    }
    assert.equal(flips, panel.crossing === null ? 0 : 1);
    crossoverCount += flips;
    for (const carry of [0, 1])
      for (let k = 0; k <= 32; k++) {
        const item = { ...state, carry, k };
        const { row, direct, neural } = M.inspect(panel, item);
        const original = rows.find(
          (r) =>
            r.layout === layout &&
            r.corner === corner &&
            +r.carry === carry &&
            +r.k === k,
        );
        assert.equal(row.total, String(2n ** BigInt(64 - Math.min(k + 1, 32))));
        assert.equal(row.total, original.total);
        assert.equal(row.visible, original.visible);
        assert.equal(
          row.old_gap_fs,
          original.old_gap_fs === "" ? null : Number(original.old_gap_fs),
        );
        assert.equal(row.gap_fs, Number(original.gap_fs));
        assert.equal(direct.period - neural.period, row.gap_fs);
        for (const [index, endpoint] of [direct, neural].entries()) {
          const lane = layout.includes("fliptile") ? 1 - index : index;
          assert.equal(
            endpoint.period,
            Number(original["period" + lane + "_fs"]),
          );
          assert.equal(endpoint.bit, Number(original["bit" + lane]));
          assert.ok(endpoint.bit <= Math.min(k, 31));
          assert.equal(
            endpoint.rise,
            endpoint.bit === k ? carry === 0 : carry === 1,
          );
        }
        for (const share of ["natural", 0, panel.natural, 10000]) {
          const combination = { ...item, share };
          assert.deepEqual(M.parse(M.serialize(combination)), combination);
        }
        classCount++;
      }
  }
assert.equal(classCount, 792);
assert.equal(crossoverCount, 6);
assert.equal(shareCount, 120012);
const initial = M.report(data, M.start);
assert.equal(initial.natural, 6250);
assert.equal(initial.changes, 2);
assert.equal(initial.crossing.toFixed(3), "18.312");
assert.equal(M.winner(M.mix(initial, 1831).gap), "Neural");
assert.equal(M.winner(M.mix(initial, 1832).gap), "Direct");
assert.deepEqual(
  ["earlier", "rescored", "complete", "recovered", "equal", "visible"].map(
    (k) => M.signed(initial[k].gap),
  ),
  [
    "−73.464 ps",
    "+69.096 ps",
    "−166.738 ps",
    "−308.238 ps",
    "+113.920 ps",
    "−214.076 ps",
  ],
);
const example = M.inspect(initial, { ...M.start, carry: 1, k: 2 });
assert.deepEqual(
  [
    example.row.old_gap_fs,
    example.row.gap_fs,
    example.direct.bit,
    example.neural.bit,
  ],
  [-251198, 204814, 2, 0],
);
console.log(
  "12 panels, 792 classes, 120,012 slider positions and six crossovers verified.",
);
