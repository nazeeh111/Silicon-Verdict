"use strict";
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFileSync } = require("node:fs");
require("../docs/burst/records.js");
require("../docs/burst/read.js");
const { BurstReader: reader, BurstBook: book } = globalThis;
const sha = (x) => createHash("sha256").update(x).digest("hex");
const reject = (fn) => assert.throws(fn, /Invalid simulation record/);
const sequence = (x) => x.flatMap((step) => [step.arm, step.seal]);
function corrupt(text, position, repair) {
  const b = Buffer.from(text, "hex");
  b[position] ^= 1;
  if (repair) {
    // CRC-8 polynomial division on the modified request/reply.
    let r = 0;
    for (const v of b.subarray(0, -1)) {
      for (let bit = 7; bit >= 0; bit--) {
        const feedback = ((v >> bit) ^ (r >> 7)) & 1;
        r = ((r << 1) & 255) ^ (feedback * 7);
      }
    }
    b[b.length - 1] = r;
    reader.bytes(b.toString("hex"), b.length);
  }
  return b.toString("hex");
}
let frames = 0,
  checkedBytes = 0,
  rejected = 0;
assert.deepEqual(Object.keys(book.layouts).sort(), ["exchange4", "four"]);
for (const layout of ["four", "exchange4"]) {
  const image = book.layouts[layout];
  const source = "fpga/stopped/records/" + layout + "/";
  const data = readFileSync(source + "uart.json");
  const archive = JSON.parse(data);
  assert.equal(sha(data), image.uart_sha256);
  assert.deepEqual(archive.decoded, archive.rtl);
  const drawn = [];
  for (const key of ["uart-6", "uart-40"]) {
    const test = image.trials[key];
    drawn.push(...sequence(test.steps));
    const results = reader.trial(book, layout, key);
    const override = key === "uart-40";
    const a = override ? 77 : 205,
      q = override ? 114 : 2;
    assert.deepEqual(
      [test.a, test.start, test.slot],
      [a, q, override ? 12 : 255],
    );
    assert.equal(results.length, override ? 5 : 4);
    for (const [index, item] of results.entries()) {
      const raw = Buffer.from(test.steps[index].seal[1], "hex");
      assert.deepEqual([...raw.subarray(12, 28)], item.values);
      checkedBytes += 16;
    }
    for (let lane = 6; lane < 14; lane++) {
      const start = override && lane === 12 ? 102 : q;
      assert.equal(results.at(-1).prior[lane], start);
      assert.equal(results.at(-1).values[lane], (546 * a + 625 * start) & 255);
    }
    // Valid CRC with a wrong identifier, witness or register must fail too.
    const bad = structuredClone(book);
    for (const pair of sequence(bad.layouts[layout].trials[key].steps)) {
      for (const i of [0, 1]) {
        const saved = pair[i];
        for (let pos = 0; pos < saved.length / 2; pos++) {
          for (const repair of pos === saved.length / 2 - 1
            ? [false]
            : [false, true]) {
            pair[i] = corrupt(saved, pos, repair);
            reject(() => reader.trial(bad, layout, key));
            rejected++;
          }
        }
        pair[i] = saved;
      }
    }
  }
  assert.deepEqual(drawn, archive.decoded);
  frames += drawn.length;
}
assert.equal(frames, 36);
assert.equal(checkedBytes, 288);
reject(() => reader.trial({ ...book, physical: true }, "four", "uart-6"));
reject(() => reader.bytes("zz", 1));
reject(() => reader.bytes("0000", 1));
for (const n of [1, 17, 33]) {
  assert.deepEqual(reader.fault(n), {
    n,
    phase: 15,
    oldPass: true,
    stamp: n === 1 ? 1 : 15,
    newPass: n === 1,
  });
}
reject(() => reader.fault(2));
console.log(
  "Burst data checked",
  frames,
  "serial replies,",
  checkedBytes,
  "bytes,",
  rejected,
  "invalid packets rejected, including regenerated CRCs",
);
