// Independent check against the public decision ledger, with no browser dependencies.
const assert = require("node:assert/strict");
const fs = require("node:fs"),
  path = require("node:path");
const root = path.resolve(__dirname, "..");
const read = (n) => fs.readFileSync(path.join(root, n), "utf8");
const data = JSON.parse(
  read("docs/retag/data.js")
    .replace(/^const svTagData = /, "")
    .replace(/;\s*$/, ""),
);
const T = require("../docs/retag/model.js");
const csv = read("asic/carrytile/bypass/records/crossed/choices.csv")
  .trim()
  .split("\n");
const keys = csv.shift().split(",");
const cases = csv.map((row) =>
  Object.fromEntries(row.split(",").map((x, j) => [keys[j], x])),
);
const layouts = Object.values(data.layouts);
assert.equal(cases.length, 108);
assert.equal(layouts.length, 12);
assert.equal(data.evidence, "extracted_model");
assert.equal(data.physical, false);
assert.equal(data.approved, false);
assert.equal(new Set(layouts.map((l) => l.def)).size, 12);
for (const row of layouts) {
  assert.deepEqual(
    ["direct", "neural", "control", "delay"].map((k) => row[k].length),
    [32, 32, 78, 140],
  );
  for (const [x, y] of [
    ...row.direct,
    ...row.neural,
    ...row.control,
    ...row.delay,
  ]) {
    assert.ok(x >= 0 && x <= 202080 && y >= 0 && y <= 154980);
  }
}
let tried = 0;
for (const corner of Object.keys(T.corners))
  for (const rule of Object.keys(T.rules)) {
    const a = T.report(data, { corner, rule });
    const expected = cases.filter(
      (c) => c.corner === corner && c.method === rule,
    );
    assert.equal(expected.length, 6);
    const losses = expected.map((c) => +c.excess_fs);
    assert.equal(a.mean, losses.reduce((s, v) => s + v, 0) / 6);
    assert.equal(a.max, Math.max(...losses));
    assert.equal(a.misses, losses.filter(Boolean).length);
    const numerical = expected.every((x) => x.twice_predicted_gap_fs !== "");
    assert.equal(
      a.error,
      numerical
        ? expected.reduce(
            (s, v) =>
              s +
              Math.abs(
                Number(v.twice_predicted_gap_fs) -
                  2 * Number(v.observed_gap_fs),
              ),
            0,
          ) / 12
        : null,
    );
    const serialized = T.csv(data, { corner, rule })
      .trim()
      .split("\n")
      .slice(1);
    assert.equal(serialized.length, 6);
    for (const line of serialized) {
      const [e, c, k, m, p, g, pick, loss] = line.split(",");
      const row = expected.find((r) => r.layout === m);
      assert.deepEqual(
        [e, c, k, p, g, pick, loss],
        [
          "extracted_model",
          corner,
          rule,
          numerical ? String(+row.twice_predicted_gap_fs / 2) : "",
          row.observed_gap_fs,
          row.choice === "default" ? "Direct" : "Neural",
          row.excess_fs,
        ],
      );
    }
    for (const factor of ["tag", "bypass", "request"]) {
      const rows = T.pairs(data, { factor, corner });
      assert.equal(rows.length, factor === "request" ? 6 : 4);
      for (const [index, r] of rows.entries()) {
        const s = { factor, corner, index, rule };
        assert.deepEqual(T.parse(T.serialize(s)), s);
        assert.equal(r.shift, r.to - r.from);
        assert.equal(r.a.order, r.b.order);
        assert.equal(
          r.flip,
          Math.min(r.from, r.to) < -50000 && Math.max(r.from, r.to) > 50000,
        );
        if (factor === "request") {
          assert.equal(r.a.tag, r.b.tag);
          assert.deepEqual([r.a.request, r.b.request], [76, 82]);
        } else {
          assert.equal(r.a.request, r.b.request);
          assert.deepEqual(
            [r.a.tag, r.b.tag],
            factor === "tag" ? ["D", "tagged"] : ["tagged", "matched"],
          );
        }
        tried++;
      }
    }
  }
assert.equal(tried, 252);
for (const invalid of [
  "",
  "#__proto__.tag.0.control",
  "#tt.tag.4.control",
  "#ff.tag.1.constructor",
  "#tt.tag.00.midpoint",
  "#tt.tag.0.midpoint.trailer",
]) {
  assert.deepEqual(T.parse(invalid), T.start);
}
const first = T.pairs(data, T.start)[0];
assert.deepEqual(
  [first.from, first.to, first.shift, first.flip],
  [-579938, 148340, 728278, true],
);
console.log("12 DEF layouts, 108 choices and 252 view states verified.");
