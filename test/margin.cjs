"use strict";
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { createContext, runInContext } = require("node:vm");
const { createHash } = require("node:crypto");
const ctx = createContext({});
for (const path of ["data", "model", "margin-data", "margin-model"]) {
  runInContext(
    readFileSync(
      resolve(__dirname, "../docs/contrast/" + path + ".js"),
      "utf8",
    ),
    ctx,
  );
}
const locked = readFileSync(
  resolve(__dirname, "../bench/carrytile/complement/records/margin.json"),
);
assert.equal(
  createHash("sha256").update(locked).digest("hex"),
  "dbf85ebf212e31bcc7d8c170c1e674127c268c75be3765eb248bbbaeb7ff8873",
);
const official = JSON.parse(locked);
assert.deepEqual(JSON.parse(JSON.stringify(ctx.marginInputs)), official);
const m = ctx.marginModel;
const mask = 0xffffffffn;
const pc = (x) => x.toString(2).replaceAll("0", "").length;
const costs = {
  six: [347, 348, 349, 350, 351, 351, 352],
  eight: [346, 347, 348, 349, 350, 351, 351, 352],
  universal: [330, 331, 332],
};
let checked = 0,
  profiles = 0;
for (const name of m.keys) {
  const [lo, hi] = m.bounds(name);
  assert.equal(hi - lo + 1, costs[name].length);
  const old = ctx.verdictInputs.menus.find((a) => a.key === name);
  assert.equal(lo * 16, old.cost);
  for (let budget = lo; budget <= hi; budget++) {
    const plan = m.compute(name, budget);
    assert.equal(plan.strong, costs[name][budget - lo]);
    assert.equal(plan.full, plan.strong - 297);
    assert.equal(
      plan.totals.kept,
      { six: 200, eight: 196, universal: 156 }[name],
    );
    assert.equal(
      plan.used,
      budget -
        Number(
          (budget === 195 && name === "six") ||
            (budget === 196 && name === "eight"),
        ),
    );
    const rows = m.csv(plan).trim().split("\n");
    assert.equal(rows.length, plan.used + 1);
    let pos = 1;
    for (let i = 0; i < 99; i++) {
      const entry = plan.rows[i];
      let p = 0n;
      const k = i % 33;
      for (let b = 0; b < 32; b++) {
        if (b < k || (b > k && (i >= 66 || (i >= 33 && b % 2))))
          p |= 1n << BigInt(b);
      }
      assert.equal(Number(p), m.propagate(i));
      for (const [words, labels] of [
        [entry.words, entry.after],
        [old.words[i], entry.before],
      ]) {
        const margin = [8, 8, 8, 8];
        for (const value of words)
          for (const x of [BigInt(value), mask ^ BigInt(value)]) {
            const a = p ^ x;
            for (const answer of [
              0n,
              mask,
              (a + x) & mask,
              (a + x + 1n) & mask,
            ]) {
              for (let j = 0; j < 4; j++) {
                const bits = Number(((answer ^ x) >> BigInt(8 * j)) & 255n);
                margin[j] = Math.min(margin[j], pc(bits));
                checked++;
              }
            }
          }
        for (let j = 0; j < 4; j++) {
          const v = labels[j];
          assert.equal(v.n, margin[j]);
          assert.equal(v.n, pc(v.changed));
          const q = BigInt(words[v.pair]) ^ (v.inverse ? mask : 0n);
          const target =
            v.branch === "Bypass"
              ? BigInt(v.t) * mask
              : ((p ^ q) + q + BigInt(v.t)) & mask;
          assert.equal(v.q, Number(q));
          assert.equal(v.result, Number(target));
          assert.equal(v.a, Number(p ^ q));
          assert.equal(
            v.changed,
            Number(((target ^ q) >> BigInt(8 * j)) & 255n),
          );
        }
      }
      for (let j = 0; j < entry.words.length; j++) {
        const row = rows[pos++].split(",");
        assert.deepEqual(
          row.slice(0, 7),
          [name, budget, plan.used, i, Math.floor(i / 33), k, j].map(String),
        );
        assert.equal(BigInt(row[7]), p ^ BigInt(entry.words[j]));
        assert.equal(BigInt(row[8]), BigInt(entry.words[j]));
        assert.deepEqual(
          row.slice(9).map(Number),
          Array.from(entry.after, (v) => v.n),
        );
      }
      profiles++;
    }
    const frozen = "#" + [name, budget, 98, 3].join(".");
    assert.deepEqual(Array.from(m.parse(frozen)), [name, budget, 98, 3]);
  }
  assert.throws(() => m.compute(name, hi + 1), /budget/);
}
for (const hash of [
  "#fake.190.0.0",
  "#six.195.99.1",
  "#eight.190.5.4",
  "#six.190.1e2.0",
  "#eight.376.3.0",
  "#universal.373.1.0",
]) {
  assert.deepEqual(Array.from(m.parse(hash)), Array.from(m.defaults));
}
console.log(
  "Verified 18 budgets,",
  profiles,
  "row profiles and",
  checked,
  "byte distances against integer arithmetic.",
);
