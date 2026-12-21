"use strict";
const fs = require("node:fs"),
  assert = require("node:assert/strict"),
  z = require("node:zlib");
const crypto = require("node:crypto"),
  child = require("node:child_process");
const lab = require("../fpga/stopped/sites/pairs/view/core.js");
const d = "fpga/stopped/sites/pairs/";
const page = fs.readFileSync("docs/two-faults/index.html", "utf8");
const db = JSON.parse(
  page
    .split('<script id="payload" type="application/json">')[1]
    .split("</script>")[0],
);
const hash = (raw) => crypto.createHash("sha256").update(raw).digest("hex");
const text = (file) => fs.readFileSync(d + file, "utf8");
for (const f of ["core.js", "display.js", "lab.css"])
  assert.ok(page.includes(text("view/" + f).trim()));
assert.doesNotMatch(
  page,
  /<script[^>]+src=|fetch\(|@import\s|<iframe|localStorage|sessionStorage|XMLHttpRequest/,
);
assert.equal(db.minimum, hash(text("minimum.json")));
assert.equal(db.order, hash(text("order.json")));
assert.equal(db.hardware, false);
assert.equal(db.decision, "HOLD");
const frozen = text("wire-inputs.csv")
  .trim()
  .split("\n")
  .slice(1)
  .map((t) => t.split(","));
const trials = JSON.parse(text("decoding.json"));
for (const mode of lab.imageNames) {
  const img = db.designs[mode],
    bin = Buffer.from(img.compressed, "base64");
  assert.equal(hash(bin), img.digest);
  assert.deepEqual(
    bin,
    fs.readFileSync(d + "recordings/" + mode + "/columns.bin.gz"),
  );
  const raw = z.gunzipSync(bin);
  const original = JSON.parse(text("recordings/" + mode + "/index.json"));
  assert.deepEqual(img.map, original.rows);
  const expected = JSON.parse(text("recordings/" + mode + "/execution.json"))
    .outputs["samples.bin"];
  assert.equal(img.samples, expected);
  const summary = crypto.createHash("sha256"),
    sample = Buffer.alloc(655360);
  for (let j = 0; j < 863; j++) {
    const row = img.map[j];
    for (let k = 0; k < 10; k++) {
      const base = row[k + 2] * 65536;
      for (let address = 0; address < 65536; address++)
        sample[10 * address + k] = raw[base + address];
    }
    summary.update(sample);
    if (j >= 43) {
      const [x, y] = row;
      assert.equal(lab.pair(x, y), j);
      for (const index of [0, (j * 317) % 65536, 65535]) {
        const r = lab.sample(img, raw, j, index & 255, index >> 8, "both");
        assert.deepEqual(
          r.bytes,
          Array.from(sample.subarray(10 * index, 10 * index + 10)),
        );
        assert.equal(
          r.gold,
          ((index % 256) * 21 + Math.floor(index / 256) * 25) % 256,
        );
      }
    }
  }
  assert.equal(summary.digest("hex"), expected);
  const totals = [];
  const records = text("transfer/" + mode + ".csv")
    .trim()
    .split("\n")
    .slice(1);
  records.forEach((line, i) => {
    const t = line.split(",");
    const stats = [8, 9, 11, 12].map((index) => Number(t[index]));
    assert.deepEqual(stats, img.statistics[i]);
    assert.equal(lab.readClass(img, i + 43)[0], Number(t[3]));
    stats.forEach((n, j) => (totals[j] = (totals[j] ?? 0) + n));
  });
  assert.deepEqual(totals, [
    img.totals.wrong,
    img.totals.unanimous,
    img.totals.both_miss,
    img.totals.cancel,
  ]);
  for (const [key, [j, index]] of Object.entries(img.examples)) {
    const r = lab.sample(img, raw, j, index & 255, index >> 8, "both");
    if (key === "both_miss") assert.ok(r.missed && r.wrong === 8);
    if (key === "direct_miss")
      assert.ok(
        !r.missed && r.wrong === 8 && r.unanimous && r.bytes[8] === r.a,
      );
    if (key === "at_probe") assert.ok(r.cancelled && index === 6);
    if (key === "missed") assert.ok(r.wrong && j === img.examples.at_probe[0]);
  }
  for (const row of frozen.filter((t) => t[0] === mode)) {
    const [, x, y, arm, , , , , , a, q, answer] = row;
    const parsed = lab.sample(
      img,
      raw,
      lab.pair(+x, +y),
      +a,
      +q,
      { neither: "healthy", left: "first", right: "second", both: "both" }[arm],
    );
    assert.equal(Buffer.from(parsed.bytes).toString("hex"), answer);
    if (arm === "both") assert.ok(parsed.missed);
  }
  const book = lab.book(img, raw, db.twelve);
  assert.equal(book.length, trials[mode][2].classes);
  const fake = Array(12).fill("ok");
  const missed = trials[mode][2].double_fault_confusion;
  for (const k of missed.changed) fake[db.twelve.indexOf(k)] = "swap";
  const report = lab.challenge(book, 0, fake);
  assert.equal(report.picked.id, missed.rival);
  assert.deepEqual(
    report.seen.map((w) => w.toLowerCase()),
    missed.observed,
  );
  assert.equal(report.guarantee, false);
  for (const j of [0, 1, 320, 581, 862]) {
    const r = lab.nearest(book, j);
    assert.ok(r.distance >= 3);
    for (const states of [
      [],
      ["swap"],
      ["lost"],
      ["lost", "lost"],
      ["lost", "lost", "lost"],
    ]) {
      const flags = Array(12).fill("ok");
      states.forEach((value, pos) => (flags[r.positions[pos]] = value));
      const out = lab.challenge(book, j, flags);
      assert.equal(out.guarantee, states.length <= 2);
      assert.equal(out.picked, states.length > 2 ? null : r.own);
    }
  }
  for (const bad of [
    [0, 0],
    [256, 1],
    [-1, 4],
    [4.2, 9],
    [1, 42],
    [3, 3],
  ])
    assert.throws(() => lab.pair(...bad));
  assert.throws(() => lab.sample(img, raw, 43, -1, 0, "both"));
  assert.throws(() => lab.sample(img, raw, 43, 1, 1, "invalid"));
  console.log(mode, expected, book.length, "classes verified");
}
for (const key of ["detect", "diagnose"]) {
  const csv = lab.download(db.plans, key, 32768);
  const generated = child.execFileSync(
    process.env.CUTPY || "python3",
    [
      "-B",
      "-c",
      "import csv,sys;from fpga.stopped.sites.pairs import prefix as p;csv.writer(sys.stdout,lineterminator='\\n').writerows(p.rows(p.book(),sys.argv[1],32768))",
      key,
    ],
    { maxBuffer: 3000000, encoding: "utf8" },
  );
  assert.equal(hash(csv.slice(csv.indexOf("\n") + 1)), hash(generated));
  assert.equal(new Set(lab.program(db.plans, key, 32768)).size, 32768);
  assert.throws(() => lab.costs(key, 32769));
}
console.log(
  "PASS 1,131,151,360 captured bytes, 3,784 selected transactions, both miscorrections and 65,536 schedule rows",
);
