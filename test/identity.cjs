// Recompute assignment sets and all per-method losses using the script that ships.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const page = fs.readFileSync("docs/identity/index.html", "utf8");
const data = JSON.parse(
  page.match(/<script id="data"[^>]*>([^<]+)<\/script>/)[1],
);
assert.ok(
  page.includes(
    fs.readFileSync("bench/fourway/identity/view/choices.js", "utf8").trim(),
  ),
);
const ref = JSON.parse(
  fs.readFileSync("bench/fourway/identity/choices.json", "utf8"),
);
const api = require("../bench/fourway/identity/view/choices.js");
assert.equal(new Set(api.enumerate().map((v) => v.join(""))).size, 2520);
assert.deepEqual(data.vectors, ref.vectors);
assert.deepEqual(
  api.state(
    data,
    "?budget=3&budget=7&off=-1&corner=foo&layout=none&radius=01&family=none&menu=bogus",
  ),
  api.initial,
);
assert.deepEqual(api.state(data, "?budget=4&off=16&radius=25000"), api.initial);
let decisions = 0,
  runs = 0,
  deletions = 0;
for (const [key, curve] of Object.entries(ref.curves)) {
  const [family, menu] = key.split("/");
  assert.equal(data.curves[key].zero, curve.zero_at);
  for (const trial of curve.budgets) {
    const s = { ...api.initial, family, menu, budget: trial.packets };
    const v = api.solve(data, s);
    ++runs;
    assert.equal(v.table.worst, trial.max_loss_fs);
    assert.equal(v.table.sum, trial.sum_loss_fs);
    assert.deepEqual(v.allMasks, trial.masks);
    for (const [row, q] of Object.entries(trial.per_table)) {
      for (const [r, t] of Object.entries(q.radius)) {
        const local = v.table.rows[row + "/" + r];
        assert.equal(local.price, t.loss_fs);
        assert.equal(ref.methods[local.pick], t.method);
        assert.equal(q.maps, local.count);
        assert.deepEqual(local.loss, t.all_costs_fs);
        const shifted = local.rivalPeriods.map(
          (p, i) => p + (local.pick === i ? Number(r) : -Number(r)),
        );
        assert.equal(shifted[local.pick] - Math.min(...shifted), local.price);
        ++decisions;
      }
    }
    for (let off = 1; off < 1 << s.budget; off++) {
      const changed = { ...s, off };
      const restored = api.state(data, api.href(changed));
      assert.deepEqual(restored, changed);
      const z = api.solve(data, restored);
      assert.ok(z.table.worst >= v.table.worst);
      assert.equal(z.target, curve.budgets[z.used.length].max_loss_fs);
      for (const [k, choice] of Object.entries(z.table.rows)) {
        assert.ok(choice.count >= v.table.rows[k].count);
        assert.ok(choice.price >= v.table.rows[k].price);
      }
      ++deletions;
    }
  }
}
const chosen = api.solve(data, api.initial);
assert.equal(chosen.local.price, 355550);
assert.equal(chosen.local.count, 90);
assert.equal(api.solve(data, { ...api.initial, off: 1 }).local.count, 2520);
assert.equal(api.solve(data, { ...api.initial, budget: 6 }).local.count, 6);
const edited = structuredClone(data);
edited.curves["duplicated/any"].rows[4].worst++;
assert.throws(() => api.solve(edited, api.initial));
assert.throws(() => api.solve({ ...data, physical: true }, api.initial));
assert.equal(runs, 46);
assert.equal(decisions, 552);
console.log(
  runs,
  "joint optima,",
  decisions,
  "decisions and",
  deletions,
  "packet deletions. Model sensitivity only.",
);
