"use strict";
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const home = path.resolve(__dirname, "../docs/one-tile");
const read = (file) => fs.readFileSync(path.join(home, file), "utf8");
const context = vm.createContext({ atob, URLSearchParams });
const [engine, source, boards] = vm.runInContext(
  ["layouts.js", "experiment.js", "engine.js"].map(read).join("\n") +
    "\n;[SV,svExperiment,svLayouts]",
  context,
);
const sum = (a) => a.reduce((x, y) => x + y, 0),
  digest = (b) => crypto.createHash("sha256").update(b).digest("hex");
assert.equal(source.physical, false);
assert.equal(source.decision, "HOLD");
assert.equal(source.layout_sha256, digest(read("layouts.js")));
let n = 0,
  traces = 0,
  segments = 0,
  banks = 0;
for (const [key, mode] of Object.entries(boards)) {
  const wire = Buffer.from(mode.wires, "base64");
  assert.equal(digest(wire), mode.wireHash);
  const nets = engine.geometry(key);
  assert.equal(nets.length, mode.names.length);
  segments += sum(nets.map((m) => m.length));
  for (const corner of engine.options.c)
    for (const sign of [0, 1])
      for (let end = 0; end < 64; end++) {
        const chain = engine.unpack(mode, corner, sign, end);
        assert.equal(mode.names[chain[0]], "carry");
        assert(chain.length >= 110);
        assert(chain.every((id) => nets[id].length > 0));
        traces++;
      }
  for (let k = 0; k < 33; k++)
    for (let carry of [0, 1]) {
      const sample = source.panels[key].uart.sample[k * 2 + carry];
      const reply = engine.inspect(sample, { k, carry });
      assert(reply.envelope && reply.errors.length === 0);
      assert.equal(engine.inspect(sample, { k, carry }, "crc").envelope, false);
      const corrupt = engine.inspect(sample, { k, carry }, "bank");
      assert(
        corrupt.envelope &&
          corrupt.errors.length === 1 &&
          corrupt.errors[0] === 0,
      );
      banks++;
    }
}
assert.equal(segments, 74332);
assert.equal(traces, 2304);
assert.equal(banks, 396);
for (const rule of engine.options.rule) {
  let flips = 0,
    complete = 0;
  for (const p of engine.options.p)
    for (const c of engine.options.c) {
      const view = engine.project({ ...engine.start, p, c, rule });
      const rows = engine.csv(view).trim().split("\n");
      assert.equal(rows.length, 67);
      assert.equal(
        rows
          .slice(1)
          .reduce((total, line) => total + BigInt(line.split(",")[8]), 0n),
        1n << 65n,
      );
      for (let k = 0; k <= 32; k++)
        for (const carry of [0, 1]) {
          const s = { ...engine.start, p, c, k, carry, rule };
          assert.equal(
            engine.encode(engine.decode(engine.encode(s))),
            engine.encode(s),
          );
          const { layouts, row } = engine.project(s);
          const [a, b] = layouts.map((v) => v.gap);
          const both = a != null && b != null;
          const change =
            both &&
            Math.abs(a) > 50000 &&
            Math.abs(b) > 50000 &&
            Math.sign(a) !== Math.sign(b);
          assert.equal(
            change,
            ["first_then_second", "second_then_first"].includes(row[3]),
          );
          if (both) complete++;
          if (change) flips++;
          assert.equal(BigInt(row[2]), 1n << BigInt(k === 32 ? 32 : 63 - k));
          n++;
        }
    }
  assert.equal(complete, rule === "strict" ? 563 : 570);
  assert.equal(flips, rule === "strict" ? 163 : 166);
}
assert.equal(n, 1188);
for (const k of [31, 32]) {
  let a = engine.project({ ...engine.start, k });
  assert.equal(a.row[4], k === 32 ? -571063 : -818985);
  assert.equal(a.row[5], k === 32 ? 247511 : -67629);
  for (const [j, board] of a.layouts.entries()) {
    assert.equal(board.all.size, k === 32 ? 186 : 185);
    assert.equal(board.shared.size, 115);
    assert.equal(board.onPath.length, j ? 16 : 18);
    assert.equal(
      engine.project({ ...engine.start, k, limit: 4 }).layouts[j].onPath.length,
      0,
    );
  }
}
assert.equal(
  engine.encode(engine.decode("#k=99&p=evil&rule=bogus")),
  engine.encode(engine.start),
);
assert.equal(engine.decide(-50000, 50001), "unresolved");
assert.equal(engine.decide(50001, -50001), "second_then_first");
console.log(
  "Verified",
  n,
  "comparisons,",
  traces,
  "routed paths,",
  segments,
  "segments,",
  banks,
  "serial replies and twice as many fault controls",
);
