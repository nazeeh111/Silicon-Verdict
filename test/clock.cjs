/* Check URL-independent measurements and exact threshold ties. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const crypto = require("node:crypto");
require("../docs/clock/measure.js");
require("../docs/clock/reader.js");
const data = globalThis.ClockEvidence,
  calc = globalThis.ClockReader;
const load = (file) =>
  JSON.parse(fs.readFileSync("characterization/" + file, "utf8"));
const hash = (file) =>
  crypto
    .createHash("sha256")
    .update(fs.readFileSync("characterization/" + file))
    .digest("hex");
const study = load("sampling/records/study.json");
const summary = study.voltage_models.binary64;
const cases = load("transport/records/index.json");
assert.equal(data.simulation, true);
assert.equal(data.device, false);
assert.equal(hash("transport/records/index.json"), data.transfer);
assert.equal(hash("sampling/records/study.json"), data.sampling);
assert.equal(hash("sampling/plan.md"), data.plan);
assert.equal(summary.transport_inventory, data.transfer);
assert.equal(Object.keys(data.records).length, 16);
let decisions = 0;
for (const [key, pair] of Object.entries(summary.comparisons)) {
  const [layout, trial, r] = key.split("/");
  const report = calc.compare(data, { layout, trial, rate: Number(r) });
  assert.equal(report.channel, "modeled_terminal");
  for (const other of ["a", "b"]) {
    const raw = pair[other];
    assert.equal(report.decisions[other].status, raw.status);
    assert.equal(
      report.decisions[other].guaranteed_advantage_ps,
      calc.numeric(raw.guaranteed_advantage_ps),
    );
    assert.deepEqual(
      report.errors_ps.c,
      [raw.best_c_ps, raw.worst_c_ps].map(calc.numeric),
    );
    assert.deepEqual(
      report.errors_ps[other],
      [raw.best_other_ps, raw.worst_other_ps].map(calc.numeric),
    );
    decisions++;
  }
}
assert.equal(decisions, 64);
const scenario = { layout: "four", trial: "original", rate: 160 };
const broken = structuredClone(data);
broken.records["four/original/d"].samples.fine.clk.rates["160"].admitted =
  false;
assert.equal(calc.compare(broken, scenario), null);
assert.throws(() => calc.compare(data, { ...scenario, rate: 159 }));
assert.throws(() => calc.compare(data, { ...scenario, trial: "missing" }));
console.log(
  "Reconstructed all",
  decisions,
  "independent-phase comparisons and withheld an invalid control.",
);
const counts = new Map();
let checks = 0,
  total = 0,
  listed = 0;
for (const [id, row] of Object.entries(data.records)) {
  const [layout, trial, level] = id.split("/");
  const known = cases[layout][trial][level];
  assert.deepEqual(row.bytes, known.readback.bytes);
  assert.deepEqual(row.pin, known.periods_fs);
  assert.equal(row.run, known.run);
  assert.equal(row.archive, known.sha);
  assert.equal(known.valid, true);
  const [a, b] = data.inputs[trial];
  assert.equal(row.target, (546 * a + 625 * b) % 256);
  const file = "sampling/records/binary64/" + id.replaceAll("/", "-") + ".json";
  assert.equal(hash(file), summary.inputs[id]);
  const raw = load(file);
  for (const setting of ["base", "fine"]) {
    const sample = row.samples[setting];
    assert.equal(sample.raw, raw.records[setting].waveform);
    assert(sample.plot.length > 100);
    assert(
      sample.plot.every(
        ([t, u, v], j) =>
          Number.isSafeInteger(t) &&
          Number.isInteger(u) &&
          Number.isInteger(v) &&
          (j === 0 || sample.plot[j - 1][0] < t),
      ),
    );
    for (const channel of ["clk", "pad"]) {
      const point = sample[channel];
      const expected = channel === "clk" && level !== "d" ? 1532 : row.command;
      assert.equal(point.target, expected);
      assert.deepEqual(
        point.wave,
        raw.records[setting].channels[channel].signal,
      );
      for (const rate of data.rates) {
        const meta = point.rates[rate];
        const k = channel + "/" + rate;
        const count = counts.get(k) || [0, 0, 0];
        count[0] += +meta.admitted;
        count[1] += +meta.inside;
        count[2] += +(calc.numeric(meta.fraction) > 0 || !!meta.knots.inside);
        counts.set(k, count);
        if (rate <= 64) assert(!meta.inside);
        for (const [offset, sample] of Object.entries(meta.samples)) {
          const result = calc.read(point, rate, Number(offset));
          assert.equal(result.state, sample[0]);
          if (sample.length === 3) {
            assert.equal(result.lo, calc.numeric(sample[1]));
            assert.equal(result.hi, calc.numeric(sample[2]));
          }
          checks++;
        }
        for (let phase = 0; phase < 1000; phase++) {
          const r = calc.read(point, rate, phase);
          if (meta.inside) assert.equal(r.state, "inside");
          if (meta.admitted) assert(r.lo != null);
          if (r.lo != null) {
            const arrivals = point.wave.crossings[50].map(calc.numeric);
            const delta = arrivals[2] - arrivals[0];
            assert(r.lo <= delta && delta <= r.hi);
            assert(r.hi - r.lo >= 2 * (r.pitch + 2));
          }
          total++;
        }
        listed++;
      }
      assert.throws(() => calc.read(point, 39, 0));
      assert.throws(() => calc.read(point, 80, 1000));
    }
    const decoded = calc.inspect(data, {
      layout,
      trial,
      level,
      setting,
      channel: "clk",
      rate: 16,
      phase: 500,
    });
    assert.deepEqual(
      decoded.byteResults.map((b) => b.bit),
      known.pass.bit,
    );
    assert.deepEqual(
      decoded.byteResults.map((b) => b.byte),
      known.pass.bytes,
    );
    if (trial === "original" && level !== "d")
      assert(decoded.byteResults.every((v) => v.bit === v.forecast));
    if (level === "d" || trial === "draw0")
      assert(decoded.byteResults.every((v) => v.byte && v.forecast === null));
  }
}
for (const [key, count] of counts) {
  const [channel, rate] = key.split("/"),
    summaryRow = summary.coverage[channel][rate];
  assert.deepEqual(count, [
    summaryRow.all_valid,
    summaryRow.all_inside,
    summaryRow.any_inside,
  ]);
}
assert.deepEqual([checks, listed, total], [2560, 512, 512000]);
console.log(
  "Verified all",
  total,
  "phase settings and",
  checks,
  "fixed Python comparison points.",
);
