"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { gunzipSync } = require("node:zlib");
const crypto = require("node:crypto");
const vm = require("node:vm");
const replay = require("../docs/edge/replay.js");
const context = { window: {} };
vm.runInNewContext(fs.readFileSync("docs/edge/data.js", "utf8"), context);
const data = JSON.parse(JSON.stringify(context.window.edgeEvidence));
const path = "characterization/edgecal/records/";
const reference = gunzipSync(fs.readFileSync(path + "study.json.gz"));
const full = JSON.parse(reference);
const calibration = fs.readFileSync(path + "calibration.json");
const summary = JSON.parse(fs.readFileSync(path + "summary.json"));
const sha = (v) => crypto.createHash("sha256").update(v).digest("hex");
assert.equal(data.study, sha(reference));
assert.equal(data.calibration, sha(calibration));
assert.deepEqual(data.offsets, JSON.parse(calibration).offsets_fs);
const groups = replay.summary(data);
for (const [name, group] of Object.entries(groups)) {
  const row = summary.groups[name];
  assert.deepEqual(group, {
    total: row.planned,
    passed: row.met,
    worst: row.largest_error_fs,
  });
}
let comparisons = 0,
  traces = 0,
  changes = 0,
  rejected = 0;
for (const [key, row] of Object.entries(full.details)) {
  const parts = key.split("/"),
    rate = +parts.pop(),
    tag = parts.join("/");
  for (const side of [0, 1]) {
    const r = replay.run(data, tag, rate, side);
    const oracle = row.extremes[side];
    assert.deepEqual(r.labels, oracle.bins);
    assert.deepEqual(
      r.edges.map((e) => [e.low, e.high]),
      oracle.crossings_fs,
    );
    assert.deepEqual(r.interval, oracle.period_fs);
    assert.deepEqual(r.table.interval, row.period_fs);
    assert.equal(r.item.target, row.target_fs);
    assert.equal(r.table.cells, row.cells);
    const packet = replay.exportPacket(data, r);
    assert.deepEqual(packet, {
      channel: parts[4],
      rate,
      calibration_sha256: data.calibration,
      bins: oracle.bins,
    });
    for (const [j, [i, lo, hi]] of r.editable.entries()) {
      for (let v = lo; v <= hi; v++) {
        if (r.values[j] === v) continue;
        let edits = r.values.slice();
        edits[j] = v;
        let reading = replay.run(data, tag, rate, side, edits);
        assert.equal(reading.labels[i], v);
        assert.deepEqual(
          reading.interval,
          replay.read(reading.labels, reading.h, data.offsets[parts[4]])
            .interval,
        );
        changes++;
      }
      for (const v of [lo - 1, hi + 1]) {
        let edits = r.values.slice();
        edits[j] = v;
        assert.throws(() => replay.run(data, tag, rate, side, edits));
        rejected++;
      }
    }
    let bad = r.labels.slice();
    bad[0] = 81;
    assert.throws(() => replay.read(bad, r.h, data.offsets[r.channel]));
    assert.throws(() =>
      replay.read(
        r.labels.slice(0, r.editable[0][0] + 1),
        r.h,
        data.offsets[r.channel],
      ),
    );
    traces++;
  }
  comparisons++;
}
for (const key of ["physical", "approved", "reader_qualified"])
  assert.throws(() => replay.summary({ ...data, [key]: true }));
const bad = structuredClone(data);
bad.trials["exchange4/draw0/b/fine/clk"].rates["32"].attempts[1].bounds[1] += 1;
assert.throws(() => replay.summary(bad));
assert.equal(comparisons, 144);
assert.equal(traces, 288);
console.log(
  "Calibration viewer",
  comparisons,
  "comparisons,",
  traces,
  "traces,",
  changes,
  "admissible changes,",
  rejected,
  "out-of-range edits rejected",
);
