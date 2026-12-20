// Exercise the exact calculator shipped to browsers against the stored replies.
"use strict";
const assert = require("node:assert/strict"),
  fs = require("node:fs"),
  z = require("node:zlib"),
  crypto = require("node:crypto");
const root = "fpga/stopped/sites/",
  view = root + "view/",
  api = require("../" + view + "logic.js");
const read = (path) => fs.readFileSync(path, "utf8");
const html = read("docs/shared/index.html");
const digest = (b) => crypto.createHash("sha256").update(b).digest("hex");
const data = JSON.parse(
  html.match(/<script type="application\/json" id="data">([^<]+)<\/script>/)[1],
);
for (const name of ["logic.js", "page.js", "style.css"])
  assert(html.includes(read(view + name).trim()));
const raw = z.gunzipSync(Buffer.from(data.columns, "base64"));
assert.equal(raw.length, 44 * 65536);
assert.equal(data.rawDigest, digest(raw));
assert(!html.includes("@@"));
let volume = 0;
for (const mode of api.images) {
  const graph = data.images[mode],
    serial = fs.readFileSync(root + "serial/" + mode + ".bin");
  const archived = JSON.parse(read(root + "inversions/" + mode + ".json"));
  assert.equal(digest(serial), graph.serialDigest);
  for (let j = 0; j < 43; j++) {
    const output = Buffer.alloc(655360),
      s = { ...api.initial, mode, site: j };
    for (let a of api.inputs) {
      const k = api.inputs.indexOf(a);
      const offset = j * 1184 + (k * 8 + 7) * 37 + 20;
      const reading = api.reading(data, raw, { ...s, a });
      assert.equal(
        reading.serial.word,
        serial
          .subarray(offset, offset + 16)
          .toString("hex")
          .toUpperCase(),
      );
    }
    for (let i = 0; i < 65536; i++) {
      const bytes = api.bytes(data, raw, mode, j, i & 255, i >>> 8);
      output.set(bytes, i * 10);
    }
    assert.equal(digest(output), archived.cases[j].sha256);
    volume += output.length;
  }
  const item = api.record(data, raw, {
    ...api.initial,
    mode,
    site: api.defaultSite(mode),
  });
  assert(item.projection.agree && item.projection.stale);
  assert.equal(item.projection.wrong.length, 8);
  assert.equal(item.projection.serial.grade, "rejected");
  assert.equal(item.approved, false);
  assert.equal(item.physical, false);
  assert.equal(item.measured, false);
  assert.equal(item.coverage.left, 0);
  assert.deepEqual(
    api.reading(data, raw, {
      ...api.initial,
      mode,
      site: mode === "four" ? 1 : 22,
      a: 0,
    }).wrong,
    [],
  );
  for (const lane of Array.from({ length: 8 }, (_, j) => j + 6))
    for (let bit = 0; bit < 8; bit++) {
      const result = api.trace(data, { ...api.initial, mode, lane, bit });
      assert.equal(result.copies, 1);
      const origin = JSON.parse(read(root + "records/" + mode + "/sites.json"))[
        8 * (lane - 6) + bit
      ];
      assert.equal(result.sequence.join(""), origin.history);
      assert.deepEqual(result.location, [
        origin.x,
        origin.y,
        origin.slot,
        origin.index,
      ]);
    }
  for (const series of api.programs) {
    const trace = api.trace(data, { ...api.initial, mode, series });
    assert.equal(
      trace.unique,
      { original: 64, remove: 32, weaker: 40 }[series],
    );
  }
}
assert.equal(volume, 56360960);
for (const [key, value] of [
  ["mode", "unknown"],
  ["site", 43],
  ["q", -1],
  ["lane", 14],
  ["bit", 8],
  ["a", 1.5],
  ["a", NaN],
  ["chosen", [6, 6]],
]) {
  assert.throws(() => api.normalize({ ...api.initial, [key]: value }));
}
for (let mask = 0; mask < 16; mask++) {
  const subset = api.inputs.filter((_, k) => mask & (1 << k)),
    result = api.resolve(data, raw, subset);
  // Compare each UI answer to the arithmetic projection from serial captures.
  let missing = 0;
  for (const mode of api.images) {
    const serial = fs.readFileSync(root + "serial/" + mode + ".bin");
    const answers = (j, k) => {
      const start = j * 1184 + (k * 8 + 7) * 37 + 26;
      return serial.subarray(start, start + 8).toString("hex");
    };
    const reps = data.images[mode].classes.map((group) => group[0]);
    const codes = reps.map((j) =>
      subset.map((a) => answers(j, api.inputs.indexOf(a))).join("."),
    );
    for (let i = 0; i < codes.length; i++)
      for (let j = 0; j < i; j++) missing += Number(codes[i] === codes[j]);
    assert.equal(result.scores[mode].observed, new Set(codes).size);
    if (mode === "four") {
      for (const entry of result.tests) {
        const expect = subset.filter(
          (a) =>
            answers(entry.i, api.inputs.indexOf(a)) !==
            answers(entry.j, api.inputs.indexOf(a)),
        );
        assert.deepEqual(entry.hits, expect);
      }
    }
  }
  assert.equal(result.left, missing);
  for (const a of subset)
    assert(result.tests.filter((pair) => pair.hits.includes(a)).length <= 1);
  if (mask === 14) assert.equal(result.left, 0);
  if (subset.length < 3) assert.notEqual(result.left, 0);
  if (subset.includes(6))
    assert(api.images.every((m) => !result.scores[m].undetected));
}
console.log(
  volume,
  "simulation bytes, 344 serial captures, 128 assignments and 16 subsets matched",
);
