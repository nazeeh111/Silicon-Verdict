"use strict";
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
require("../docs/probes/data.js");
require("../docs/probes/compute.js");
const db = globalThis.SV_PROBES;
const x = globalThis.SV_probes;
const read = (name) => readFileSync("characterization/" + name, "utf8");
const path = "variation/records/paths/";
const csv = (name) => {
  // These pinned projections have only simple fields. Fail on a format change.
  const raw = read(name).trimEnd();
  assert(!raw.includes('"'));
  const [header, ...values] = raw.split(/\r?\n/).map((s) => s.split(","));
  return values.map((row) => {
    assert.equal(header.length, row.length);
    return Object.fromEntries(header.map((h, i) => [h, row[i]]));
  });
};
const bool = (b) => (b === null ? "" : b ? "True" : "False");
async function main() {
  await x.validate(db);
  const changed = structuredClone(db);
  changed.paths[1].layouts.four.draws.local[0].limits[0][0]++;
  await assert.rejects(x.validate(changed));
  changed.paths = db.paths;
  changed.captures[1].lanes.reverse();
  await assert.rejects(x.validate(changed));
  const cases = csv("monitor/records/lanes.csv");
  assert.equal(cases.length, 400);
  let readings = 0;
  for (const e of db.captures) {
    const found = cases.filter(
      (z) => z.mode === e.layout && z.probe === e.id && z.trial === e.trial,
    );
    assert.equal(found.length, 8);
    for (const v of x.decode(db, e)) {
      const z = found.find((w) => Number(w.lane) === v.lane);
      assert.equal(v.method, z.method);
      assert.equal(bool(v.bit), z.bit_pass);
      assert.equal(bool(v.byte), z.byte_pass);
      assert.equal(
        v.bits.includes("?") ? "" : String(parseInt(v.bits, 2)),
        z.observed,
      );
      assert.equal(Number(z.expected), e.expected);
      assert.equal(Number(z.period_ps), e.period);
      for (const k of x.rules) assert.equal(bool(v.predictions[k]), z[k]);
      readings++;
    }
  }
  const counts = x.summary(db);
  assert.deepEqual(
    [counts.correct, counts.misleading, counts.total],
    [229, 50, 240],
  );
  const m = JSON.parse(read("monitor/records/recount.json"));
  for (const v of counts.scores)
    for (const k of ["bit", "byte"]) {
      assert.deepEqual(v.errors[k], m[k].lane_errors[v.rule]);
      assert.deepEqual([v.loss[k], v.loss[k]], m[k].excess_cells[v.rule]);
    }
  const decisions = csv(path + "decisions.csv");
  const position = csv(path + "lanes.csv");
  const diagnostic = JSON.parse(read(path + "corners.json"));
  let checked = 0,
    lanes = 0,
    paired = 0;
  for (const g of db.paths) {
    for (const [card, draws] of Object.entries(g.layouts.four.draws)) {
      const sums = [0, 0];
      for (let i = 0; i < draws.length; i++) {
        const item = x.evaluate(db, g.arm, card, i, "pair_only");
        for (const p of item.both) {
          const seen = position.filter(
            (r) =>
              r.level === g.arm &&
              r.card === card &&
              Number(r.index) === i &&
              r.assignment === p.mode,
          );
          assert.equal(seen.length, 8);
          for (const r of seen) {
            assert.equal(Number(r.seed), item.seed);
            assert.equal(String(p.run), r.run);
            assert.equal(p.archive, r.archive_commit);
            assert.deepEqual(p.lanes[Number(r.lane) - 6], [
              Number(r.observed_lo_fs),
              Number(r.observed_hi_fs),
            ]);
            lanes++;
          }
          for (const name of x.names) {
            const range = seen.filter((r) => r.method === name);
            assert.deepEqual(
              p.bounds[name],
              ["lo", "hi"].map((s) =>
                Math.max(
                  ...range.map((z) => Number(z["observed_" + s + "_fs"])),
                ),
              ),
            );
          }
        }
        assert(item.both[0].gap[0] > 0 && item.both[1].gap[1] < 0);
        for (const j of [0, 1]) sums[j] += item.excess[j];
        paired++;
        for (const r of decisions.filter(
          (z) => z.level === g.arm && z.card === card && Number(z.index) === i,
        )) {
          const decision = x.evaluate(db, g.arm, card, i, r.policy);
          assert.deepEqual(
            decision.both.map((p) => p.pick),
            [r.original_choice, r.exchanged_choice],
          );
          assert.deepEqual(decision.excess, [
            Number(r.total_excess_min_fs),
            Number(r.total_excess_max_fs),
          ]);
          checked++;
        }
      }
      assert.deepEqual(
        sums,
        diagnostic.profiles[g.arm + "/" + card].costs.pair_only.sum_fs,
      );
    }
  }
  assert.deepEqual([readings, lanes, checked, paired], [400, 2352, 882, 147]);
  console.log(
    "Verified 400 register rows, 2352 path lanes, 882 decisions and 147 diagnostic pairs. Changed inputs withheld.",
  );
}
main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
