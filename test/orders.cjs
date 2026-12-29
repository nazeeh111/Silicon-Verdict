"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { createHash } = require("node:crypto");
const data = require("../docs/orders/data.js");
const m = require("../docs/orders/model.js");
const root = "asic/carrytile/encoded/layout/analysis/";
const text = fs.readFileSync(root + "classes.csv", "ascii");
const read = (name) =>
  JSON.parse(fs.readFileSync(root + name + ".json", "ascii"));
const raw = read("results"),
  limits = read("limits");
assert.equal(createHash("sha256").update(text).digest("hex"), data.classes);
assert.equal(raw.forecast, data.forecast);
const orders = ["carrytile", "carryfliptile"];
const fraction = (s) => {
  const [a, b = 1] = String(s).split("/").map(Number);
  return a / b;
};
function same(a, b) {
  assert.ok(Number.isFinite(a) && Math.abs(a - b) < 2e-10, [a, b].join(" vs "));
}
const records = text.trim().split("\n").slice(1);
assert.equal(records.length, 1188);
let recordsCompared = 0,
  states = 0,
  aggregate = 0;
for (const line of records) {
  const [mode, corner, c, k, cases, x, y, a, b, d, n, gap, ...forecasts] =
    line.split(",");
  const [name, w] = mode.split("-f"),
    order = orders.indexOf(name);
  const state = {
    ...m.initial,
    width: +w,
    corner,
    carry: +c,
    k: +k,
    population: "single",
  };
  const panel = m.evaluate(data, state);
  const item = panel.selected.orders[order],
    v = panel.coverage;
  same(item.gap, +gap / 1000);
  same(panel.probability, Number(cases) / 2 ** 65);
  assert.deepEqual(v.bits.slice(order * 2, order * 2 + 2), [+x, +y]);
  assert.deepEqual(v.old.slice(order * 2, order * 2 + 2), [+a, +b]);
  const base = data.panel[corner][order][+c * 33 + +k];
  assert.deepEqual(base[6 + m.widths.indexOf(+w)].slice(0, 2), [+d, +n]);
  assert.equal(forecasts.length, 4);
  forecasts.forEach((p, i) => same(fraction(p), base[i + 2] / 4));
  recordsCompared++;
}
for (const corner of ["ff", "tt", "ss"]) {
  for (const width of m.widths) {
    for (const population of ["equal", "uniform"]) {
      const paired = limits.outcomes[corner + "/" + population].pairs[width];
      for (const [idx, rule] of Object.keys(m.rules).entries()) {
        const state = { ...m.initial, width, corner, rule, population };
        const row = m.evaluate(data, state).selected;
        same(row.switched, fraction(paired.class_switch_mass));
        same(row.strict, fraction(paired.strict_switch_mass));
        row.orders.forEach((result, i) => {
          const src =
            raw.layouts[orders[i] + "-f" + width + "/" + corner][population];
          const pred = src.rules[idx < 4 ? rule : "always_" + rule];
          assert.equal(result.choice, pred.whole_choice);
          same(result.gap, fraction(src.actual_gap_fs) / 1000);
          same(result.cost, fraction(pred.whole_excess_fs) / 1000);
          same(result.excess, fraction(pred.selectable_excess_fs) / 1000);
          same(result.wrong, fraction(pred.wrong_mass));
          if (idx < 4) {
            same(result.forecast, fraction(pred.predicted_gap_fs) / 1000);
            same(result.mae, fraction(pred.mae_fs) / 1000);
          } else {
            assert.equal(result.forecast, null);
            assert.equal(result.mae, null);
          }
          aggregate++;
        });
      }
    }
    for (const mask of ["none", "fitted", "low7", "low8", "full"]) {
      const state = { ...m.initial, width, corner, mask };
      const fractionCovered = m.evaluate(data, state).coverage.average;
      const expected =
        mask === "full"
          ? 1
          : fraction(raw.coverage[width + "/" + corner][mask].fraction[2]);
      same(fractionCovered, expected);
      for (const population of m.populations)
        for (const rule of Object.keys(m.rules))
          for (const carry of [0, 1])
            for (let k = 0; k < 33; k++) {
              const s = { ...state, population, rule, carry, k };
              assert.deepEqual(m.parse(m.hash(s)), s);
              states++;
            }
    }
  }
}
for (const bad of [
  "",
  "#x",
  "#tt.08.uniform.calibrated.0.1.none",
  "#tt.0.uniform.toString.1.1.none",
  "#tt.0.single.direct.0.33.none",
  "#tt.0.uniform.matched.1.1.__proto__",
  "#tt.0.single.neural.1.2.fitted.more",
])
  assert.deepEqual(m.parse(bad), m.initial);
console.log(
  "Orders verified",
  recordsCompared,
  "classes,",
  aggregate,
  "rule decisions,",
  states,
  "URL states",
);
