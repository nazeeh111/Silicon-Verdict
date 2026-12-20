"use strict";
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const {
  budget,
  ratio,
  marks,
  choose,
  setting,
  parse,
} = require("../manufacturing/toggles/mixture/plot/view.js");
const atlas = require("../docs/toggles/atlas.js");
const read = (path) => readFileSync(join(__dirname, "..", path), "utf8");
const page = read("docs/repeats/index.html");
assert(!page.includes("@@"));
assert(
  page.includes(read("manufacturing/toggles/mixture/plot/view.js").trim()),
);
const data = JSON.parse(
  page.match(/<script id="records"[^>]*>([^<]+)<\/script>/)[1],
);
const csv = read("manufacturing/toggles/mixture/thresholds.csv")
  .trim()
  .split("\n");
const header = csv.shift().split(",");
assert.equal(data.length, 30);
assert.equal(csv.length, 30);
assert.equal((page.match(/<tr data-r=/g) || []).length, 15);
assert(!/<script [^>]+src=|<link [^>]+rel="stylesheet"/.test(page));
const base = { r: 10000, d: 25, k: 16384 };
assert.deepEqual(parse(""), base);
assert.deepEqual(parse("?r=1e3&d=1&k=-10"), base);
assert.deepEqual(parse("?r=01000&d=%3Csvg%3E&k=262145"), base);
assert.deepEqual(parse("?r=0&r=1000&d=0&d=50&k=10&k=80"), base);
assert.deepEqual(parse("?r=0&d=0&k=0"), { r: 0, d: 0, k: 0 });
assert.equal(ratio(base.k), 0.2);
assert.equal(ratio(262144), 0.8);
assert.deepEqual(
  choose(data, base).rows.map((x) => [x.k, x.w, x.advantage, x.reversing]),
  [
    [46427, 4794, "0.179851", false],
    [24301, 6558, "1.021470", false],
  ],
);
const nominal = choose(data, { r: 0, d: 0, k: 91681 });
assert.deepEqual(
  nominal.rows.map((x) => x.reversing),
  [false, true],
);
assert.equal(nominal.title, "East can win in Swapped");
assert.equal(choose(data, { r: 10000, d: 50, k: 0 }).rows[1].link, null);
assert.throws(() => choose(data.slice(0, 15), base), /Incomplete/);
assert.throws(() => choose([...data, ...data], base), /Incomplete/);
for (const invalid of [NaN, Infinity, 1.5, -1, null, "2", 262145]) {
  assert(!budget(invalid));
  assert.throws(() => choose(data, { ...base, k: invalid }), /Invalid/);
}
let comparisons = 0,
  empty = 0,
  links = 0;
for (const line of csv) {
  const values = line.split(",");
  const row = Object.fromEntries(header.map((h, i) => [h, values[i]]));
  assert.equal(row.physical, "False");
  const n = +row.first_possible,
    m = row.assignment;
  const expected = (100 * n) / (65536 + n);
  if (!n) empty++;
  const conditions = { r: +row.common_ppm, d: +row.separate_ppm };
  for (const k of new Set([0, n - 1, n, n + 1, 262144].filter(budget))) {
    const query = { ...conditions, k };
    assert.deepEqual(parse(setting(query)), query);
    const screen = choose(data, query);
    const found = screen.rows.find((x) => x.m === m);
    assert.equal(found.k, n);
    assert.equal(found.reversing, k >= n);
    const share = Number(found.share.slice(0, -1));
    assert(share >= expected - 1e-12 && share < expected + 0.0001);
    const fixed = BigInt(found.advantage.replace(".", ""));
    assert.equal(
      fixed,
      (BigInt(row.cost_lower_numerator) * 1000000n) /
        BigInt(row.cost_lower_denominator),
    );
    if (n) {
      const url = new URL(
        found.link,
        "https://example.org/project/repeats/index.html",
      );
      const resolved = atlas.state(url.search);
      assert.equal(url.pathname, "/project/toggles/index.html");
      assert.equal(resolved.word, +row.word);
      assert.equal(resolved.pair, m);
      assert.equal(resolved.mode, "winner");
      if (k === n) links++;
    } else {
      assert.equal(found.link, null);
      assert.equal(found.w, null);
    }
    for (const width of [241, 307, 498, 720]) {
      const graph = marks(width, screen.rows, k);
      assert.equal(graph.width, width);
      for (const [kind, a] of graph.marks) {
        for (const field of ["x", "x1", "x2"]) {
          if (field in a) assert(a[field] >= 0 && a[field] <= width);
        }
        if (kind === "rect") {
          assert(a.width >= 0 && a.width + a.x <= width);
          if (a.fill === "#007467") {
            const bar = screen.rows[(a.y - 36) / 76];
            assert(
              Math.abs((a.width / (width - 34)) * 0.8 - ratio(bar.k)) < 1e-12,
            );
          }
        }
      }
    }
    comparisons++;
  }
}
assert.equal(empty, 11);
assert.equal(links, 19);
console.log(
  "Checked",
  comparisons,
  "budget choices in all 30 cells, 19 witness links and 11 reversals at zero. Model results only.",
);
