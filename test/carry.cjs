"use strict";
const { strict: assert } = require("node:assert");
const { readFileSync } = require("node:fs");
const { gunzipSync } = require("node:zlib");
const { createHash } = require("node:crypto");
require("../docs/carry/data.js");
require("../docs/carry/sources.js");
const v = globalThis.SV_CARRY,
  sources = globalThis.SV_CARRY_SOURCE;
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
const file = (name) => readFileSync("benchmark/trace/" + name);
const scores = JSON.parse(file("scores.json")),
  forecast = JSON.parse(file("predictions.json"));
assert.equal(v.outcomes, hash(file("scores.json")));
assert.equal(v.forecasts, hash(file("predictions.json")));
assert.equal(v.physical, false);
assert.equal(v.approved, false);
assert.deepEqual(Object.keys(v.cases).sort(), Object.keys(scores.cases).sort());
assert.deepEqual(Object.keys(sources).sort(), Object.keys(v.cases).sort());
let total = 0,
  flagged = 0,
  layouts = 0;
for (const [name, c] of Object.entries(v.cases)) {
  const sample = scores.cases[name],
    pre = forecast.tasks[name],
    code = JSON.parse(gunzipSync(Buffer.from(sources[name], "base64")));
  assert.equal(sample.arm, c.arm);
  assert.deepEqual(Object.keys(code).sort(), c.names.slice().sort());
  assert.equal(Object.keys(c.choices).length, 19);
  for (const [key, r] of Object.entries(c.before)) {
    assert.deepEqual(
      r.order,
      pre.ranking[key === "logic_depth" ? "depth" : key],
    );
    assert.equal(r.order[0], c.choices[key]);
  }
  for (const [key, r] of Object.entries(c.after)) {
    for (const k of c.names) {
      const lower = c.names.filter(
        (m) => BigInt(r.value[m]) < BigInt(r.value[k]),
      ).length;
      assert.equal(r.rank[k], lower + 1);
      assert.equal(r.best.includes(k), lower === 0);
    }
  }
  for (const m of c.names) {
    total++;
    assert.equal(hash(code[m]), pre.sources[m]);
    assert.equal(pre.sources[m], c.meta[m].sha);
    assert(c.meta[m].alias.includes(m));
    const cost = [];
    for (const side of ["left", "right"]) {
      const obs = c.meta[m][side];
      const product =
        BigInt(obs.area) * BigInt(Math.max(...Object.values(obs.period)));
      cost.push(product);
      layouts++;
      assert.equal(c.after[side].value[m], String(product));
      assert.equal(obs.clean, sample.observations[m].layouts[side].clean);
      flagged += Number(!obs.clean);
    }
    assert.equal(
      c.after.cost.value[m],
      String(cost[0] > cost[1] ? cost[0] : cost[1]),
    );
  }
  for (const [rule, selected] of Object.entries(c.choices)) {
    assert.equal(sample.decisions[rule].program, selected);
    if (Object.hasOwn(c.before, rule))
      assert.equal(selected, c.before[rule].order[0]);
  }
}
assert.deepEqual([total, layouts, flagged], [261, 522, 19]);
for (const [a, groups] of Object.entries(v.groups))
  for (const [filter, g] of Object.entries(groups)) {
    const current = scores.arms[a][filter === "all" ? "all" : "eligible"];
    assert.deepEqual(g.ids, current.tasks);
    for (const [rule, [wins, mean, worst]] of Object.entries(g.policy)) {
      const losses = g.ids.map((k) => {
        const c = v.cases[k],
          r = c.after.cost;
        const cost = BigInt(r.value[c.choices[rule]]),
          least = BigInt(r.value[r.best[0]]);
        return (100 * Number(cost - least)) / Number(least);
      });
      assert.equal(wins, losses.filter((x) => !x).length);
      assert(
        Math.abs(mean - losses.reduce((a, b) => a + b, 0) / losses.length) <
          1e-9,
      );
      assert(Math.abs(worst - Math.max(...losses)) < 1e-9);
    }
  }
console.log(
  "Verified 261 source files, 522 routes and all decisions in six policy views.",
);
