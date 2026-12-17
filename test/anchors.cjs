// Recompute both policies from the raw table for every slider position.
// This test is deliberately independent of the Python exporter and proof reader.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const base = path.resolve(__dirname, "../external/anchors/records");
const dir = path.resolve(__dirname, "../docs/anchors");
const raw = (file) => fs.readFileSync(path.join(base, file), "utf8");
const csv = (file) =>
  raw(file)
    .trimEnd()
    .split(/\r?\n/)
    .slice(1)
    .map((line) => line.split(","));
const json = (file) => JSON.parse(raw(file));
require(path.join(dir, "data.js"));
require(path.join(dir, "model.js"));
const db = globalThis.CalibrationRecords;
const m = globalThis.CalibrationModel;
const proof = json("reissue.json").reissue;
const rules = json("issue.json").rules;
const eq = (actual, expected, eps = 1e-7) =>
  assert(
    Math.abs(actual - expected) < eps,
    actual + " differs from " + expected,
  );
const bracket = (v, interval) =>
  assert(
    v >= interval[0] / 1e6 - 1e-7 && v <= interval[1] / 1e6 + 1e-7,
    v + " outside " + interval,
  );
function main() {
  const points = new Map();
  for (const file of ["fit.csv", "assessment.csv"])
    for (const [i, v, n, p, f, c, g] of csv(file)) {
      if (Number(i) < 6) continue;
      assert.equal(g, "ok");
      points.set([i, v, n, p].join(), Math.abs(+c) / +f / +f);
    }
  assert.equal(points.size, 1155);
  const list = [];
  for (const v of [73, 80, 87])
    for (const n of [-193, -98, -5])
      for (const p of [5, 98, 193]) list.push([v, n, p]);
  const nearest = (t, rule) => {
    const d = (k) =>
      list[k].reduce((s, x, i) => s + ((t[i] - x) * (i ? 16 : 199)) ** 2, 0);
    return rules[rule].set.slice().sort((a, b) => d(a) - d(b) || a - b)[0];
  };
  const cost = (device, t) => points.get([device, ...t].join());
  const full = csv("choices.csv").map(([v, n, p, i, j, a, b]) => {
    const target = [+v, +n, +p],
      first = nearest(target, "Decision"),
      second = nearest(target, "Fit");
    const at = (t) => cost(i, t) / cost(j, t);
    return {
      i: +i,
      j: +j,
      oldA: a === "L",
      oldB: b === "L",
      a: at(list[first]),
      b: at(list[second]),
      r: at(target),
      fields: [...target, first, second],
    };
  });
  assert.equal(full.length, 2040);
  const selected = full.filter((row) => row.i === 7 && row.j === 9);
  assert.equal(selected.length, 204);
  assert.equal(db.targets.length, 204);
  selected.forEach((row, i) => {
    assert.deepEqual(db.targets[i].slice(0, 5), row.fields);
    eq(db.targets[i][5], row.r, 1e-12);
  });
  for (const [name, n, wrong, mean, max] of db.summary) {
    const scores = json("results.json").scores[name];
    assert.equal(n, name === "Center" ? 1 : 4);
    assert.equal(wrong, scores.wrong);
    eq(mean, scores.mean[0] / 1e9);
    eq(max, scores.max[0] / 1e9);
  }
  assert.deepEqual(db.breaks, proof.crossings);
  const factors = Array(11).fill(1);
  for (let i = -2000; i <= 2000; i++) {
    const u = i / 1e6;
    factors[7] = (1 + u) / ((1 - u) * (1 - u));
    factors[9] = (1 - u) / ((1 + u) * (1 + u));
    let fixed = 0,
      fresh = 0,
      n = 0,
      p = 0,
      q = 0;
    for (const d of full) {
      const k = factors[d.i] / factors[d.j];
      const current = d.r * k;
      const regret = (pick) => (pick ? current : 1) / Math.min(1, current) - 1;
      const a = d.a * k <= 1,
        b = d.b * k <= 1;
      p += a !== d.oldA;
      q += b !== d.oldB;
      n += a !== b;
      fixed += regret(d.oldA) - regret(d.oldB);
      fresh += regret(a) - regret(b);
    }
    const check = m.compare(m.tick(i * 1e6));
    assert.equal(check.denominator, 2040);
    eq(check.fixed, (1e6 * fixed) / full.length);
    eq(check.fresh, (1e6 * fresh) / full.length);
    assert.equal(check.differences, n);
    assert.equal(check.movedA, p);
    assert.equal(check.movedB, q);
    if (i % 100 === 0)
      for (const device of [6, 7, 8, 9, 10]) {
        const partial = m.compare(m.tick(i * 1e6), device, true);
        const scale = device === 7 || device === 9 ? 0 : 2040 / 1224;
        assert.equal(partial.denominator, 1224);
        eq(partial.fresh, check.fresh * scale);
        eq(partial.fixed, check.fixed * scale);
        assert.equal(partial.rows.length, scale ? 204 : 0);
      }
  }
  const local = json("local-errors.json");
  assert.deepEqual(db.local, local);
  const M = (1.002 / 0.998) ** 3;
  for (const row of local.assignments) {
    const key = Object.fromEntries(
      local.anchor_order.map((k, i) => [k, row.choose09[i]]),
    );
    const pick = (idx) => key[idx] ?? 0;
    let lower = 0,
      original = 0,
      upper = 0,
      D7 = 0,
      D9 = 0;
    for (const r of selected) {
      const diff = pick(r.fields[4]) - pick(r.fields[3]);
      if (!diff) continue;
      if (diff === 1) D7++;
      else D9++;
      const at = (t) => (diff * (r.r * t - 1)) / Math.min(1, r.r * t);
      lower += Math.min(at(1 / M), at(M));
      upper += Math.max(at(1 / M), at(M));
      original += at(1);
    }
    assert.equal(row.decision_07, D7);
    assert.equal(row.decision_09, D9);
    for (const [n, val] of [
      ["lower", lower],
      ["nominal", original],
      ["upper", upper],
    ])
      bracket((val * 1e6) / 2040, row[n]);
  }
  for (let mask = 0; mask < 8; mask++) {
    const locked = [22, 24, 12].filter((k, i) => mask & (1 << i));
    const { rows, lower } = m.controls(locked);
    assert.equal(rows.length, 8 / 2 ** locked.length);
    assert.equal(Math.sign(lower), !(mask & 1) ? -1 : mask & 2 ? 1 : 0);
  }
  assert.throws(() => m.controls([99]), RangeError);
  console.log(
    "All eight possible local error patterns and all eight control subsets agree.",
  );
  const frontier = json("frontier.json");
  const settings = [-2000, 0, 500, 1000].map((v) => m.tick(v * 1e6));
  const x22 = m.crossing(22);
  const q = frontier.decision_strictly_better_in_box.score_threshold;
  for (let k = -2000; k <= 2000; k++) {
    const u = k / 1e6;
    const gain7 = (1 + u) / (1 - u) ** 2,
      gain9 = (1 - u) / (1 + u) ** 2;
    for (let j = 0; j < 4; j++) {
      const c = settings[j],
        a = m.compare(c, 0, false, m.tick(k * 1e6));
      const offset = c.x / 1e12,
        hi = (1 + offset) / (1 - offset) ** 2,
        lo = (1 - offset) / (1 + offset) ** 2;
      let cost = 0;
      for (const row of selected) {
        const left = gain7 * row.r,
          right = gain9;
        cost +=
          ((hi * row.a <= lo ? left : right) -
            (hi * row.b <= lo ? left : right)) /
          Math.min(left, right);
      }
      eq(a.fresh, (cost * 1e6) / 2040);
      assert.equal(a.fresh < 0, c.x > x22.x && k * 1e6 > q[1]);
      if (k === -2000 || k === 0 || k === 2000)
        bracket(a.fresh, frontier.cells[j].scores[k / 2000 + 1]);
    }
  }
  for (let t = 0; t < 2; t++) {
    const z = m.tick(q[t]);
    const score = m.compare(m.crossing(22, true), 0, false, z);
    assert.equal(score.fresh < 0, t === 1);
    assert(m.compare(m.crossing(22), 0, false, z).fresh > 0);
  }
  const slices = m.curves(0, m.tick(0));
  for (const segment of slices.fresh)
    assert.equal(new Set(segment.map((x) => x[1])).size, 1);
  const sampleSplit = m.compare(m.tick(1e9), 0, true, m.tick(0));
  const first = m.csv(sampleSplit).split("\n")[1].split(",");
  assert.deepEqual(first.slice(2, 5), ["1000000000", "0", "0"]);
  console.log(
    "Independent scoring sweep agrees on 16,004 policy contrasts, both sides of the threshold and the two-stage export.",
  );
  const curve = m.curves(0);
  assert.equal(curve.fresh.length, 4);
  proof.crossings.forEach((item, k) => {
    const at = m.compare(m.crossing(item.index)),
      above = m.compare(m.crossing(item.index, true));
    const a = proof.cells[k],
      b = proof.cells[k + 1];
    bracket(at.fresh, a.right_included);
    bracket(above.fresh, b.left_limit);
    assert.equal(at.differences, a.active);
    assert.equal(above.differences, b.active);
    assert.equal(curve.fresh[k].at(-1)[1], at.fresh);
    assert.equal(curve.fresh[k + 1][0][1], above.fresh);
    assert.equal(curve.fresh[k + 1][0][0], curve.fresh[k].at(-1)[0]);
    for (let side = 0; side <= 1; side++) {
      const value = m.compare(m.tick(item.signed_gain[side]));
      assert.equal(value.differences, side ? b.active : a.active);
    }
  });
  const sample = m.compare(m.tick(1e9), 0, true);
  bracket(sample.fixed, proof["plus_0.1_percent_fixed"].mean_delta);
  bracket(sample.fresh, proof["plus_0.1_percent"].mean_delta);
  assert.throws(() => m.tick(Infinity), RangeError);
  assert.throws(() => m.tick(-2e9 - 1), RangeError);
  assert.throws(() => m.crossing(7), RangeError);
  assert.throws(() => m.compare(m.tick(0), 5), RangeError);
  const rows = m.csv(sample).trim().split("\n").slice(1);
  assert.equal(rows.length, 204);
  eq(
    rows.reduce((sum, r) => sum + Number(r.split(",").at(-1)), 0),
    sample.fresh,
  );
  console.log(
    "All 4,001 positions matched 8,162,040 direct pair evaluations. Six one-sided values, 205 omissions and CSV agree.",
  );
}
if (require.main === module) main();
module.exports = { db, dir, m, proof, bracket, eq };
