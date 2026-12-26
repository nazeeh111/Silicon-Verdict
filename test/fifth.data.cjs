"use strict";
const { readFileSync } = require("node:fs");
const assert = require("node:assert/strict");
const { gunzipSync } = require("node:zlib");
const { createHash } = require("node:crypto");
const sha = (b) => createHash("sha256").update(b).digest("hex");
const area = "fpga/stopped/sites/pairs";
const build = require("../" + area + "/adaptive/fifth/instrument.js");
const html = readFileSync("docs/fifth/index.html", "utf8");
const raw = html.match(/<script id="observations" type="application\/json">([^<]+)<\/script>/);
assert(raw, "missing embedded observations");
for (const file of ["instrument.js", "views.js", "views.html", "style.css", "bench.css"]) {
  assert(html.includes(readFileSync(area + "/adaptive/fifth/" + file, "utf8")), file);
}
const data = JSON.parse(raw[1]);
const api = build(data);
const bytes = (s) => Buffer.from(s, "base64");
const inputCounts = [0, 0, 0, 0];
function read(path) {
  const info = JSON.parse(readFileSync(path + "/index.json"));
  const packed = readFileSync(path + "/columns.bin.gz");
  assert.equal(sha(packed), info.gzip);
  const plain = gunzipSync(packed);
  assert.equal(plain.length, 65536 * info.columns);
  return {
    rows: info.rows,
    at: (row, x, count) => row.slice(2, count + 2).map((col) => plain[col * 65536 + x]),
  };
}
let total = 0,
  lost = 0,
  wrong = 0,
  echoes = 0;
const labels = [
  [0, 9, 11],
  [1, 22, 0],
  [1, 26, 30],
];
for (const [index, name] of api.bookNames.entries()) {
  const mode = api.modes[index % 2];
  const stem = index < 2 ? area + "/recordings/" + mode : area + "/adaptive/remap/records/" + mode;
  const tab = read(stem);
  const bins = new Map();
  for (const [j, row] of tab.rows.entries()) {
    if (j === 42 && index < 2) continue;
    const key = row.slice(2, 10).join(",");
    if (!bins.has(key)) bins.set(key, { sample: row, labels: [] });
    bins.get(key).labels.push(row.slice(0, 2));
  }
  assert.equal(bins.size, data.books[name].groups.length);
  for (const [k, { sample, labels: expected }] of Array.from(bins.values()).entries()) {
    assert.deepEqual(expected, data.books[name].groups[k]);
    assert.deepEqual(
      data.schedule.map((x) => api.hex(tab.at(sample, x, 8))),
      api.code(name, k),
    );
    assert.equal(api.demonstrate(name, k, "clean", 0).answer, k);
    assert.equal(api.demonstrate(name, k, "detect", 0).compatible.includes(0), k === 0);
    for (let j = 0; j < 8; j++) {
      assert.equal(api.demonstrate(name, k, "loss", j).answer, k);
      lost++;
    }
    for (let j = 0; j < 12; j++) {
      assert.equal(api.demonstrate(name, k, "wrong", j).answer, k);
      wrong++;
    }
    total++;
  }
  const example = api.demonstrate(name, 0, "double", 0);
  assert.equal(example.answer, data.books[name].stress.false_class);
  assert.notEqual(example.answer, example.k);
  if (index < 2) continue;
  for (const engine of ["verilator", "iverilog"]) {
    const wire = readFileSync(
      area + "/adaptive/remap/pin-traces/" + mode + "/" + engine + "/wire.bin",
    );
    assert.deepEqual(bytes(data.captures[mode]), wire);
    assert.equal(data.stats[mode].wire, sha(wire));
  }
  for (const [i, [num, a, b]] of labels.entries()) {
    if (num !== index - 2) continue;
    const row = tab.rows.find((r) => r[0] === a && r[1] === b);
    const addr = tab.rows[0];
    for (let x = 0; x < 65536; x++) {
      const answer = api.read(x);
      assert.deepEqual(answer.rows[i], tab.at(row, x, 10));
      assert.deepEqual(answer.clean, tab.at(addr, x, 10));
      if (!i) inputCounts[answer.count]++;
      echoes += 10;
    }
    for (const x of data.steps) {
      const result = api.replies(i, x);
      assert(result.every((r) => r.ok));
      assert.equal(
        result.some((r) => r.differences.length > 0),
        x === 266,
      );
      const word = result[7].rx.slice(12, 28);
      assert.deepEqual([...word.slice(6, 14), word[0], word[5]], tab.at(row, x, 10));
    }
  }
  const report = JSON.parse(readFileSync(stem + "/score.json"));
  for (const [method, truth] of Object.entries(report.strategies)) {
    for (let j = 1; j <= truth.at_budget.length; j++) {
      for (const [i, unit] of ["classes", "labels"].entries()) {
        const row = truth.at_budget[j - 1][unit];
        assert.deepEqual(data.coverage[mode][method][j - 1][i], [
          row.singleton,
          row.collision,
          row.unsupported,
          row.probes,
          row.open,
        ]);
      }
    }
  }
}
assert.deepEqual(inputCounts, [24576, 24576, 8192, 8192]);
assert.deepEqual(inputCounts, data.totals);
assert.deepEqual([echoes, total, lost, wrong], [1966080, 1762, 14096, 21144]);
assert.deepEqual(api.coverage("both", 0, 5).rows[0], {
  key: "joint",
  limit: 5,
  unique: 301,
  tied: 196,
  missing: 353,
  cost: 1622,
  open: 0,
  n: 850,
});
for (const [j, [numeric]] of labels.entries()) {
  const mode = api.modes[numeric];
  const slot = data.cases[j].slot;
  const slow = bytes(data.slow[mode]);
  for (const layout of ["macos", "linux"]) {
    for (const engine of ["iverilog", "verilator"]) {
      const source = readFileSync(
        area + "/adaptive/remap/edges/returns/" + layout + "/" + mode + "/" + engine + "/wire.bin",
      );
      assert.deepEqual(slow, source);
    }
  }
  const prior = api.firstStop(j);
  assert.deepEqual(
    prior,
    j === 1 ? { x: 79, stage: 2, ordinal: 2 } : { x: 266, stage: 1, ordinal: 17 },
  );
  const failures = [];
  for (const [k, x] of data.steps.entries()) {
    let first = null;
    for (const stage of [1, 2, 3, 4]) {
      const frames = api.replies(j, x, stage);
      assert(frames.every((f) => f.ok));
      const pos = 296 * (20 * slot + 4 * k + stage - 1);
      assert.deepEqual(
        Buffer.concat(frames.flatMap((f) => [f.tx, f.rx])),
        slow.subarray(pos, pos + 296),
      );
      assert.equal(frames[7].tx[5], [1, 2, 3, 2][stage - 1]);
      if (stage <= 3 && first === null && frames[7].differences.length) first = stage;
    }
    failures.push(first);
  }
  assert.deepEqual(failures, j === 1 ? [2, 2, null, 3, 1] : [null, null, null, null, 1]);
}
assert.throws(() => api.replies(1, 79, 5), /Unknown capture/);
const brokenBurst = structuredClone(data);
const faulty = bytes(data.slow.exchange4);
faulty[5920 + 296 + 293] ^= 1;
brokenBurst.slow.exchange4 = faulty.toString("base64");
assert.throws(() => build(brokenBurst), /Damaged slow/);
assert.throws(() => api.read(65536));
assert.throws(() => api.replies(0, 0), /No serial/);
assert.throws(() => api.decode("remap", Array(8).fill(null)), /channel/);
const damaged = structuredClone(data);
const bad = bytes(damaged.captures.four);
bad[8] ^= 4;
damaged.captures.four = bad.toString("base64");
assert.throws(() => build(damaged), /Damaged serial/);
console.log({ inputCounts, echoes, total, lost, wrong, sha: sha(html) });
