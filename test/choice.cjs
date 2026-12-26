"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
require("../docs/choice/data.js");
require("../docs/choice/model.js");
const data = globalThis.SV_CHOICES,
  app = globalThis.choiceModel(data);
const records = "benchmark/sparse/accumulate/records/";
const read = (k) =>
  fs
    .readFileSync(records + k, "utf8")
    .trim()
    .split("\n")
    .slice(1)
    .map((r) => r.trim().split(","));
for (const [unit, mode, r, n, lo, hi] of read("intervals.csv")) {
  if (unit !== "source") continue;
  assert.equal(+n, 24);
  assert.equal(app.sum(mode, +r * data.ticks, "low"), 7 * Number(lo));
  assert.equal(app.sum(mode, +r * data.ticks, "high"), 7 * Number(hi));
}
for (const [id, job, , , , , , mapped, ...x] of read("timing.csv")) {
  const k = job.split("-")[1];
  assert.equal(data.tasks[id].menu[k].mapped, Number(mapped));
  assert.deepEqual(data.tasks[id].menu[k].period, x.map(Number));
}
let tables = 0;
for (const mode of app.modes)
  for (const id of app.ids) {
    const xs = [
      0,
      1,
      279999,
      334818,
      420678,
      700000,
      1399999,
      1400000,
      ...app.curve(mode).map((p) => p.r),
    ];
    for (const r of xs)
      for (const view of ["base", "low", "high"]) {
        const o = { mode, id, r, view, metric: "period" },
          t = app.table(id, mode, r, view);
        assert.deepEqual(app.state(app.encode(o)), o);
        assert.equal(
          app.csv(o).trim().split("\r\n").length,
          1 + 6 * t.rows.length,
        );
        for (const row of t.rows) {
          assert.equal(
            row.loss,
            Math.max(
              ...t.rows.flatMap((q) =>
                q.period.map((n, c) => row.period[c] - n),
              ),
            ),
          );
          for (const a of row.offset)
            assert.equal(
              Math.abs(a),
              view === "base" || !app.changed.includes(id) ? 0 : r,
            );
        }
        tables++;
      }
  }
assert.deepEqual(
  app.state("#id=constructor&mode=__proto__&view=length&r=-4"),
  app.start,
);
for (const alter of [
  (o) => (o.physical = true),
  (o) => o.tasks.a0m0.menu.direct.period.pop(),
  (o) => o.paths.free.a1m0.low[0][2]++,
  (o) => o.tie.side--,
]) {
  const fake = structuredClone(data);
  alter(fake);
  assert.throws(() => globalThis.choiceModel(fake));
}
console.log(
  "Checked",
  tables,
  "joint perturbation tables, all 190 rows, exact panel ties and rejected changes",
);
