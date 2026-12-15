const assert = require("node:assert/strict"),
  fs = require("node:fs"),
  crypto = require("node:crypto");
require("../docs/compiler/choices.js");
require("../docs/compiler/logic.js");
const a = global.SV_TRACE,
  d = global.SV_CHOICES;
assert.equal(d.physical, false);
assert.equal(d.measured, false);
for (const [file, h] of Object.entries(d.sources))
  assert.equal(
    crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex"),
    h,
    file,
  );
const f = a.filter(a.initial);
assert.deepEqual(f.counts, [15, 3, 6]);
assert(Math.abs(f.delta + 4.951779889911128) < 1e-10);
for (const sample of Object.keys(a.samples))
  for (const rule of Object.keys(a.policy)) {
    const t = a.filter({ ...a.initial, sample, rule });
    assert(t.rows.every((r) => r.a.pct >= 0));
  }
let n = 0;
const menu = JSON.parse(fs.readFileSync("bench/panels/catalog.json", "utf8"))
  .mask.vectors;
const inspected = new Set();
for (const stage of Object.keys(a.stages)) {
  let found = 0;
  for (let launch = 0; launch < 16; launch++)
    for (let bit = 0; bit < 16; bit++)
      for (const support of Object.keys(a.supports)) {
        const r = a.probe({ launch, bit, support, stage });
        if (r.witness) {
          found++;
          if (stage === "routed") {
            const v = menu[r.registration];
            assert.deepEqual([r.witness.u, r.witness.v], v.operands);
            assert.deepEqual([launch, bit], [v.launch, v.bit]);
            inspected.add(r.registration);
          }
        } else assert.equal(r.registration, null);
        assert.equal(r.allSix[stage], r.strict);
        assert.equal(r.pairCounts[stage], r.count);
        assert(
          r.strict <= r.count && r.count <= r.changing && r.strict <= r.relaxed,
        );
      }
  assert.equal(found, stage === "mapped" ? 549 : 548);
  assert.equal(d.capture[stage].trials, found);
  n += found;
}
assert.deepEqual(inspected, new Set(Object.keys(menu)));
assert.deepEqual(d.capture.changes, [
  [17, 0, 24576],
  [204, 788, 0],
]);
assert.equal(a.sanitize({ stage: "unknown" }).stage, "mapped");
assert.equal(a.packet(259, 768), d.capture.packet.request_hex);
assert.deepEqual(a.transition(259, 771), {
  u: 259,
  v: 771,
  mask: 768,
  q2: 777,
  changed: 10,
});
for (const [u, v] of [
  [0, 0],
  [123, 456],
  [256, 255],
  [65535, 0],
  [65535, 65535],
]) {
  const t = a.transition(u, v);
  assert.equal(t.q2 ^ t.mask, Math.floor(v / 256) * (v % 256));
}
assert.throws(() => a.transition(65536, 0));
assert.throws(() => a.transition(1.5, 2));
const pairCounts = { ticks: 0, fpga_ps: 0, ideal: 0 };
for (const p of d.products.pairs) {
  for (const corner of Object.keys(a.corners)) {
    const q = a.pair(p.a, p.b, corner),
      rev = a.pair(p.b, p.a, corner);
    q.rows.forEach((r, i) => {
      assert.equal(r.relative + rev.rows[i].relative, 0);
      if (
        Object.hasOwn(pairCounts, r.k) &&
        r.againstTarget === "reversed" &&
        corner === "tt"
      )
        pairCounts[r.k]++;
    });
  }
}
assert.deepEqual(pairCounts, { ticks: 40, fpga_ps: 31, ideal: 12 });
let flips = 0;
for (const arm of Object.keys(a.arms))
  for (const corner of Object.keys(a.corners)) {
    const p = a.decision(arm, corner);
    for (const k of ["base", "exchange"]) {
      const [l, r, t] = p[k];
      assert.equal(
        Math.max(+l.first_fs, +r.first_fs) -
          Math.max(+l.second_fs, +r.second_fs),
        +t.first_minus_second_fs,
      );
      if (corner === "tt" && t.transfer === "reversed") flips++;
    }
  }
assert.equal(flips, 4);
assert.deepEqual(
  a.sanitize({
    view: "__proto__",
    task: "arbitrary",
    launch: "-1",
    operandA: "256",
    arm: "toString",
  }),
  a.initial,
);
let tested = 0;
for (const [name, entry] of Object.entries(d.filters.tasks)) {
  const [x, y] = name.slice(1).split("x").map(Number);
  for (const { ops } of Object.values(entry.items))
    for (let i = 0; i < 65536; i++) {
      const q = i >>> 8,
        v = i & 255;
      if (a.evaluate(ops, v, q).at(-1) !== ((x * v + y * q) & 255))
        throw Error(name + " arithmetic");
      tested++;
    }
}
assert.equal(tested, 18874368);
console.log(
  "PASS",
  tested,
  "integer evaluations,",
  n,
  "witnesses, 693 corner pairs, 54 deployment rows and",
  Object.keys(d.sources).length,
  "file digests",
);

{
  let cells = 0;
  for (const trial of Object.keys(a.trials))
    for (const layout of Object.keys(a.available(d.transfer[trial])))
      for (const corner of Object.keys(a.corners))
        for (const stimulus of Object.keys(a.stimuli)) {
          const row = a.clock(a.sanitize({ trial, corner, layout, stimulus }));
          const p = row.input,
            w = row.active;
          assert.equal(w.key, corner);
          assert.equal(row.layout, layout);
          assert.equal(p.lead > 50000 && p.room > 50000, p.clear);
          assert.equal(row.joint, p.clear && p.predicted > 50000);
          assert.equal(
            row.order === "opposite",
            w.unconditional.difference * w.directed.difference < 0,
          );
          const [u, v, z] = p.words;
          if (row.type === "product") {
            assert.equal(a.transition(u, v).q2, z);
            assert.equal(a.transition(u, v).mask, p.input);
          } else {
            const [x, y] = {
              compiler: [37, 45],
              ordinary: [39, 45],
              digits: [53, 59],
            }[trial];
            assert.equal((x * p.input + y * u) % 256, v);
            assert.equal((x * p.input + y * v) % 256, z);
          }
          assert.equal(u ^ v, 1 << p.path[0]);
          assert((v ^ z) & (1 << p.path[1]));
          cells++;
        }
  assert.equal(cells, 243);
  const primary = a.clock(a.initial);
  assert.equal(primary.active.unconditional.difference, 279211);
  assert.equal(primary.active.directed.difference, -825738);
  assert.equal(primary.input.lead, 475658);
  assert.equal(primary.order, "opposite");
  let total = 0;
  for (const [suite, n, expected, events] of [
    ["position", 46, 548, 799],
    ["directed", 182, 1978, 3111],
    ["deduplicated", 236, 548, 4029],
  ]) {
    const tags = new Set();
    for (let burst = 1; burst <= n; burst++) {
      const r = a.schedule(a.sanitize({ suite, burst: String(burst) }));
      assert.equal(r.total, events);
      assert.equal(r.groups, n);
      assert.equal(r.reads, n * 256);
      assert.equal(
        r.bins.reduce((a, b) => a + b),
        n,
      );
      for (const entry of r.commands) {
        assert(!tags.has(entry.id));
        tags.add(entry.id);
        assert.equal(entry.from, (r.word.v >> entry.bit) & 1);
        assert.equal(entry.to, (r.word.q2 >> entry.bit) & 1);
        assert.notEqual(entry.from, entry.to);
        if (suite === "directed")
          assert(
            entry.id.endsWith("-d" + ((r.word.u >> r.launch) & 1) + entry.from),
          );
        if (suite === "deduplicated")
          assert.deepEqual(menu[entry.id].operands, [r.word.u, r.word.v]);
      }
      total++;
    }
    assert.equal(tags.size, expected);
    const v = a.schedule(
      a.sanitize({ suite, levels: "7", repeat: "4", power: "off" }),
    );
    assert.equal(v.total, n * 30 + 2);
    assert.equal(v.refs, 0);
  }
  assert.equal(
    a.sanitize({
      trial: "__proto__",
      suite: "invalid",
      burst: "500",
      power: "maybe",
    }).burst,
    "1",
  );
  assert.equal(total, 464);
  console.log("Checked 243 timing conditions and 464 group selections");
}
