"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const dir = path.resolve(__dirname, "../docs/assignment");
const model = require(path.join(dir, "panel.js"));
const doc = JSON.parse(
  fs.readFileSync(path.join(__dirname, "../benchmark/assignment/results.json")),
);
const sandbox = { window: {} };
vm.runInNewContext(
  fs.readFileSync(path.join(dir, "data.js"), "utf8"),
  sandbox,
  { timeout: 1000 },
);
const data = JSON.parse(JSON.stringify(sandbox.window.SV_ASSIGNMENT));
const view = { full: doc.full, ...doc.per_corner };
const names = ["binary", "direct", "signed", "skew"];
const quarters = (q) => Math.round(4000 * Number.parseFloat(q));
function score(scope, mode, rival, radius) {
  const expected = view[scope],
    entry = expected.challenges[rival];
  const results = {},
    worst = Object.fromEntries(names.map((n) => [n, 0]));
  for (const [key, row] of Object.entries(expected.costs_fs)) {
    const point = names.map((n) => {
      const start = 4 * row[n];
      const sign =
        mode === "shared"
          ? Math.sign(entry.shared.bias_quarter_fs[n])
          : Math.sign(entry.table_quarter_fs[key][n] - start);
      return start + radius * sign;
    });
    const losses = point.map((v) => v - Math.min(...point));
    names.forEach((n, i) => {
      worst[n] = Math.max(worst[n], losses[i]);
    });
    results[key] = { point, losses };
  }
  return { results, worst };
}
function check() {
  assert(model.validate(data));
  let tables = 0,
    menus = 0;
  for (const [scope, q] of Object.entries(view)) {
    for (const [rival, w] of Object.entries(q.challenges)) {
      for (const mode of ["shared", "cell"]) {
        const aim = data.plans[scope][mode][rival];
        const edge = (mode === "shared" ? w.shared : w).radius_quarter_fs;
        assert.equal(edge, aim.threshold);
        for (const radius of [
          0,
          1,
          100000,
          edge - 1,
          edge,
          edge + 1,
          1200000,
        ]) {
          const { rows, losses } = model.table(data, scope, aim, radius);
          const { results, worst } = score(scope, mode, rival, radius);
          assert.deepEqual(
            losses,
            names.map((n) => worst[n]),
          );
          assert.equal(rows.length, Object.keys(results).length);
          for (const r of rows) {
            assert.deepEqual(r.costs, results[r.key].point);
            assert.deepEqual(r.losses, results[r.key].losses);
            for (const n of [...r.losses, ...r.costs])
              assert.equal(quarters(model.ps(n)), n);
          }
          tables++;
        }
      }
    }
    for (const spec of q.menus.filter((s) => s.subset.length === 2)) {
      for (const [r, k] of [
        [0, "worst_fs"],
        [100000, "worst_at_25ps_fs"],
      ]) {
        const menu = model.shortlist(data, scope, spec.subset.join(), r);
        assert.equal(menu.worst, spec[k] * 4);
        if (spec.twice_zero_loss_radius_fs !== null)
          assert.equal(-menu.difference, 4 * spec.twice_zero_loss_radius_fs);
        menus++;
      }
    }
  }
  for (const mutate of [
    (x) => (x.physical = true),
    (x) => (x.decision = "READY"),
    (x) => (x.evidence = "changed"),
    (x) => x.plans.full.cell.direct.threshold++,
    (x) => (x.plans.ff.shared.binary.shifts["four/ff"][1] *= -1),
    (x) => delete x.costs["exchange4/ff"],
  ]) {
    const bad = structuredClone(data);
    mutate(bad);
    assert.equal(model.validate(bad), false);
  }
  assert.equal(tables, 168);
  assert.equal(menus, 48);
  console.log(
    tables,
    "realizations and",
    menus,
    "shortlists checked. Timing estimates only.",
  );
}
if (require.main === module) check();
module.exports = { dir, view, names, score, quarters };
