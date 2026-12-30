"use strict";
// Cross-runtime experiment. Exercise the worker embedded in the actual HTML,
// including decimal input, interrupted choices and artifacts from the user path.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { spawnSync } = require("node:child_process");
const nt = require("./next.cjs");
const Desk = require("./desk.cjs");
const R = require("./remedy.cjs");
const home = path.resolve(__dirname, "../..");
const page = fs.readFileSync(
  path.join(home, "docs/next-test/index.html"),
  "utf8",
);
const script = page.split("<script>")[1].split("</script>")[0];
const reader = fs.readFileSync(path.join(__dirname, "check.py"));
const embedded = Buffer.from(
  script.match(/const CHECKER="([^"]+)"/)[1],
  "base64",
);
assert.deepEqual(embedded, reader);
assert(
  !/\b(?:fetch|XMLHttpRequest|localStorage|sendBeacon|indexedDB|WebSocket)\b/.test(
    script,
  ),
);
const examples = JSON.parse(script.match(/const SAMPLES=(\{.*\});/)[1]);
for (const [k, text] of Object.entries(examples))
  assert.equal(text, fs.readFileSync(path.join(__dirname, k + ".csv"), "utf8"));
let receipt;
const worker = {
  postMessage(v) {
    receipt = JSON.parse(JSON.stringify(v));
  },
};
vm.runInNewContext(script, { self: worker, TextEncoder }, { timeout: 10000 });
function plan(p, repair = false) {
  receipt = null;
  worker.onmessage({ data: { p, repair } });
  assert(receipt?.doc, receipt?.failure);
  const core = nt.engine(p).solve();
  assert.deepEqual(
    receipt.doc,
    repair && core.status === "impossible" ? R.explore(core) : core,
  );
  assert.deepEqual(Desk.readProblem(receipt.doc), p);
  return receipt.doc;
}
for (const [k, t] of Object.entries(examples)) {
  const config = {
    losses: k === "partial" || k === "repeat" ? 1 : 0,
    errors: k === "repeat" ? 1 : 0,
    limit: k === "pair" || k === "cycle" ? 20099 : 20100,
  };
  plan(nt.parse(t, config), true);
}
assert.equal(Desk.intervals(["1", "1.01", "1", "1.02"], 10000).side, "L");
assert.equal(
  Desk.intervals(["1", "1.010000000001", "1", "1.02"], 10000).side,
  "X",
);
assert.equal(
  Desk.intervals(["1", "1.010000000001", "1", "1.01"], 10000).side,
  "R",
);
assert.equal(Desk.intervals(["1", "1", "1", "1"], 0).both, true);
assert.equal(
  Desk.intervals(
    [
      "9007199254740993",
      "9007199254740994",
      "9007199254740992",
      "9007199254740992",
    ],
    0,
  ).side,
  "R",
);
for (const text of [
  "",
  "1e-9",
  "1/2",
  "0",
  "+1",
  "0.0000000000001",
  "Infinity",
  "=1+1",
  "0x10",
  "-5",
  "1,2",
])
  assert.throws(() => Desk.intervals([text, "2", "1", "1"], 10000));
assert.throws(() => Desk.intervals(["3", "2", "1", "1"], 10000));
const q = nt.parse(examples.menu);
const d = nt.engine(q).solve("L.....");
assert.equal(d.problem.rows[0][4], "L");
assert.deepEqual(plan(d.problem), d);
for (const bad of [
  { format: "sv-next-1", problem: { ...q, rows: [[0, 5, 0, 1, "."]] } },
  { ...d, problem: { ...q, rows: [[0, 1, 0, 1, "Z"]] } },
  { ...d, problem: { ...q, names: ["=X", "B"] } },
  { ...d, problem: { ...q, limit: undefined } },
  { format: "other", problem: q },
]) {
  assert.throws(() => Desk.readProblem(bad));
}
function checkKit(doc, notes) {
  const raw = Buffer.concat(
    Desk.kit(doc, embedded, notes).map((a) => Buffer.from(a)),
  );
  const proc = spawnSync(
    process.env.CUTPY || "python3",
    ["-IB", path.join(__dirname, "kit.py")],
    { input: raw, encoding: "utf8", timeout: 180000 },
  );
  assert.equal(proc.status, 0, proc.stderr + proc.stdout);
  console.log(proc.stdout.trim());
}
// Reuse the first routed conditional record and one static profile, never pooled.
// Singleton intervals illustrate exact tool outputs only.
const csv = fs
  .readFileSync(path.join(home, "bench/fourpair/estimates/probes.csv"), "utf8")
  .trim()
  .split(/\r?\n/);
const header = csv.shift().split(",");
const position = header.indexOf("case");
const getRecord = (pred) =>
  Object.fromEntries(
    csv
      .find((line) => pred(line.split(",")[position]))
      .split(",")
      .map((v, i) => [header[i], v]),
  );
for (const row of [
  getRecord((s) => s === "static"),
  getRecord((s) => s !== "static"),
]) {
  const values = q.names.map((n) => row["four_" + n.toLowerCase() + "_fs"]);
  assert(values.every((v) => /^\d+$/.test(v)));
  let p = q,
    notes = [],
    doc = plan(p);
  while (doc.status === "test") {
    const k = doc.tree[doc.history].test;
    const [a, b, r] = p.rows[k];
    const ranges = [values[a], values[a], values[b], values[b]];
    const { side } = Desk.intervals(ranges, r);
    assert.notEqual(side, "X");
    notes.push({ k, z: side, values: ranges });
    p = nt.parse(nt.csv(p, nt.replace(doc.history, k, side)), p);
    doc = plan(p);
  }
  assert.equal(doc.status, "choose");
  assert.equal(Number(values[doc.audit.best]), Math.min(...values.map(Number)));
  assert.equal(notes.length, 3);
  checkKit(doc, notes);
  assert.throws(() => Desk.kit(doc, embedded, [{ ...notes[0], z: "X" }]));
  console.log(
    "Routed estimates",
    row.case,
    row.corner,
    values,
    p.names[doc.audit.best],
    doc.history,
  );
}
checkKit(plan(nt.parse(examples.menu, { limit: 20099 }), true), []);
const big = nt.parse(
  nt.generate(Array.from({ length: 11 }, (_, i) => "Core " + i)),
  { limit: 40605 },
);
assert.equal(plan(big).cost, 10);
console.log(
  "Verified packaged worker, interval reports, two timing rows, diagnostic kit and large bracket.",
);
