"use strict";
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { createHash } = require("node:crypto");
const lib = require("../docs/toggles/atlas.js");

const id = process.argv.slice(2);
const group = id.length ? id : Object.keys(lib.pairs);
const load = (path) =>
  JSON.parse(readFileSync("manufacturing/toggles/" + path));
function controls() {
  const bad = lib.state(
    "?pair=..&mode=bad&rule=-1&limit=NaN&word=-1.4&step=11",
  );
  assert.deepEqual(bad, lib.state(""));
  assert.deepEqual(lib.state("?pair=constructor"), lib.state(""));
  const s = lib.state(
    "?pair=mixed&mode=stress&word=65535&step=10&limit=0&rule=6",
  );
  assert.deepEqual(s, {
    pair: "mixed",
    word: 65535,
    step: 10,
    rule: 6,
    limit: 0,
    mode: "stress",
  });
  assert.deepEqual(s, lib.state(new URLSearchParams(s).toString()));
}
async function replay(key) {
  assert(Object.hasOwn(lib.pairs, key));
  require("../docs/toggles/" + key + ".js");
  const doc = globalThis.signedChoiceData[key],
    p = lib.pairs[key];
  assert.equal(doc.pair, key);
  const { gunzipSync } = require("node:zlib");
  const bytes = gunzipSync(Buffer.from(doc.payload, "base64"));
  assert.equal(
    createHash("sha256").update(bytes).digest("hex"),
    doc.data_sha256,
  );
  const panel = await lib.unpack(doc),
    fresh = ["mixed", "swapped"].includes(p.mode),
    base = "paired/" + p.mode + "-result.json";
  const expected = load(fresh ? "shift/" + key + "/result.json" : base);
  const ctrl = expected.controls;
  assert.equal(expected.approved, false);
  assert.equal(expected.physical, false);
  assert.throws(() => panel.detail(-1));
  assert.throws(() => panel.detail(lib.rows));
  const raw = panel.tally({ mode: "reversal", rule: 1, step: 9, limit: 1 });
  assert.equal(raw.n + ctrl, lib.rows);
  assert.equal(raw.flips, raw.by[3]);
  assert.equal(
    raw.by.reduce((a, b) => a + b),
    lib.rows,
  );
  const count = Array(11).fill(0),
    guaranteed = Array(8).fill(0),
    potential = Array(8).fill(0),
    by = [0, 0, 0];
  for (let w = 0; w < lib.rows; w++) {
    const q = panel.detail(w);
    assert.equal(q.a + 256 * q.b, w);
    assert(
      q.delta.every(Number.isFinite) && q.ppm >= 0 && Number.isFinite(q.ppm),
    );
    assert(q.sign[7] !== 2);
    by[q.phase]++;
    if (q.sign[7] === 0) {
      assert.equal(q.flips, 0);
      assert(q.proof.every((b) => !b));
      assert.equal(panel.robust(w, 0), 0);
      continue;
    }
    assert.equal(q.proof[10], true);
    for (let k = 0; k < 11; k++) count[k] += Number(q.proof[k]);
    assert.equal(panel.robust(w, 0), 1);
    for (let k = 0; k < 8; k++) {
      const stat = panel.robust(w, k + 1);
      if (stat === 1) guaranteed[k]++;
      if (stat !== -1) potential[k]++;
    }
  }
  assert.deepEqual(by, fresh ? [0, 0, 65536] : [16568, 48968, 0]);
  if (fresh) {
    assert.equal(raw.flips, expected.frame.reversed);
    assert.deepEqual(raw.totals, [
      expected.frame.west || 0,
      expected.frame.ties,
      expected.frame.east || 0,
    ]);
    assert.deepEqual(
      doc.stages.map((k) => expected.certificates[k]),
      count,
    );
    assert.equal(doc.inputs[0], expected.word_records_sha256);
    const wx = load("shift/" + key + "/witness.json");
    assert.equal(raw.weak, wx.extrema.least_radius);
    assert.equal(doc.inputs[1], expected.methods.paired.digest);
    assert.equal(
      panel.tally({ mode: "reversal", rule: 5, step: 0, limit: 5 }).flips,
      expected.policies.midpoint.wrong,
    );
  } else {
    const each = expected.signs[doc.options.join("-")];
    assert.deepEqual(
      doc.stages.map((k) => raw.n - (each[k].unresolved || 0)),
      count,
    );
    assert.deepEqual(raw.totals, [
      each.exact.first || 0,
      256,
      each.exact.second || 0,
    ]);
    assert.equal(
      doc.inputs[0],
      load("records/" + p.mode + "-summary.json").word_records_sha256,
    );
    assert.equal(doc.inputs[1], expected.signs_sha256);
  }
  if (fresh || key === "exchange") {
    const reference = (
      fresh ? expected : load("paired/radii.json").assignments.exchange4
    ).strict_winners_at_ppb;
    for (let i = 0; i < 8; i++)
      assert.deepEqual([guaranteed[i], potential[i]], reference[10 ** i]);
  }
  if (key === "exchange") {
    assert.equal(raw.flips, 5360);
    assert.equal(raw.weak, 56865);
    assert.deepEqual(
      panel.tally({ mode: "reversal", rule: 6, step: 9, limit: 1 }).reversals,
      [56865],
    );
    const w = panel.detail(56865);
    assert.deepEqual(w.proof, [
      false,
      false,
      false,
      false,
      false,
      false,
      false,
      false,
      false,
      true,
      true,
    ]);
    assert.deepEqual(
      [w.a, w.b, w.phase, w.flips, w.sign[6], w.sign[7]],
      [33, 222, 1, 6, 1, -1],
    );
    assert(Math.abs(w.delta[7] + 0.0000041004588363) < 1e-12);
    assert.deepEqual(panel.detail(36249).sign.slice(-1), [-1]);
    assert.equal(panel.detail(36249).sign[1], 1);
  }
  console.log(
    key,
    raw.totals,
    "diagonal reversals",
    raw.flips,
    "min radius at",
    raw.weak,
    "10 ppm",
    guaranteed[4],
  );
}
(async () => {
  controls();
  for (const key of group) await replay(key);
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
