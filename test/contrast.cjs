"use strict";
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { inflateSync } = require("node:zlib");
const { Script, createContext } = require("node:vm");

const root = resolve(__dirname, "..");
const read = (name) =>
  readFileSync(resolve(root, "bench/carrytile/complement/records", name));
const hash = (b) => createHash("sha256").update(b).digest("hex");
const src = createContext({});
for (const n of ["data", "model"])
  new Script(
    readFileSync(resolve(root, "docs/contrast", n + ".js"), "utf8"),
  ).runInContext(src);
const M = src.verdictModel;
const data = src.verdictInputs;
const actual = inflateSync(read("maxima.csv.z"));
assert.equal(
  hash(actual),
  "fd88c1a941ac4e05805320cb18b5b28707937f7e096f36199dc77daf34dc3234",
);
assert.equal(data.physical, false);
assert.equal(data.decision, "HOLD");
const lines = actual.toString("ascii").trim().split("\n").slice(1);
assert.equal(lines.length, 9504);
const corners = ["ff", "tt", "ss"];
for (const line of lines) {
  const [g, m, c, f, carry, k, lane, period, bit] = line.trimEnd().split(",");
  const l = M.layouts.findIndex((v) => v[0] === g && v[1] === m);
  assert.ok(l >= 0);
  const t = M.positions(
    l,
    corners.indexOf(c),
    Number(carry),
    Number(f) * 33 + Number(k),
  )[Number(lane)];
  assert.equal(t[0], bit === "" ? null : Number(bit));
  assert.equal(t[1], period === "" ? null : Number(period));
}
const source = JSON.parse(read("simultaneous.json"));
const witness = JSON.parse(read("simultaneous_bus.json"));
const keys = M.layouts.map(([g, m], idx) => [g, m, idx]).sort();
let orientations = 0;
for (let menu = 0; menu < 4; menu++) {
  const scheme = M.menus[menu];
  const id = scheme.key;
  let both = 0,
    missing = 0,
    views = 0;
  let output =
    "group,mode,corner,row,initial_carry,lane_0_bit,lane_1_bit,sum_transaction,copy_transaction\n";
  for (const [g, m, layout] of keys)
    for (const corner of [...corners].sort()) {
      const ci = corners.indexOf(corner);
      for (let row = 0; row < 99; row++)
        for (let t = 0; t < 2; t++) {
          const a = M.evaluate(layout, ci, t, row, menu, 0);
          const b = M.evaluate(layout, ci, t, row, menu, 1);
          const ids = [a, b].map((v) =>
            !v.eligible
              ? "absent"
              : v.first < 0
                ? "miss"
                : v.variants[v.first].transaction,
          );
          output += [g, m, corner, row, t, ...a.bits, ...ids].join(",") + "\n";
          const status = !a.eligible
            ? "absent"
            : a.first < 0
              ? b.first < 0
                ? "neither"
                : "copy"
              : b.first < 0
                ? "sum"
                : "both";
          assert.equal(M.rowStatus(layout, ci, t, row, menu), status);
          both += Number(status === "both");
          missing += Number(!a.eligible);
          views += Number(a.first >= 0) + Number(b.first >= 0);
          const k = row % 33;
          const high = [0n, 0xaaaaaaaan, 0xffffffffn][Math.floor(row / 33)];
          const pg = Number(
            (((high >> (BigInt(k) + 1n)) << (BigInt(k) + 1n)) |
              (2n ** BigInt(k) - 1n)) &
              0xffffffffn,
          );
          assert.equal(a.p, pg);
          for (const [kind, page] of [a, b].entries()) {
            for (const v of page.variants) {
              assert.equal(v.transaction % 8, t * 4 + 1 + kind * 2);
              const q = source.representatives[id][row][v.pair];
              assert.equal(v.q, v.arm ? 0xffffffff - q : q);
              assert.equal((v.a ^ v.q) >>> 0, pg);
              assert.equal(
                v.target,
                kind ? (1 - t) * 0xffffffff : (v.q + v.a + 1 - t) % 4294967296,
              );
              for (const x of v.lanes.filter(Boolean)) {
                assert.equal(x.held >= 0 && x.held <= 0xffffffff, true);
                const mask = 2 ** x.j;
                assert.equal(x.held, v.target + (x.stored - x.correct) * mask);
                assert.equal(x.visible, x.stored !== x.correct);
              }
              orientations++;
            }
          }
        }
    }
  assert.equal(missing, 216);
  assert.equal(both, scheme.both);
  assert.equal(views, scheme.views);
  assert.equal(hash(output), witness[id].witness_csv_sha256);
}
assert.equal(M.evaluate(6, 0, 1, 5, 2, 0).variants[3].transaction, 1605);
assert.equal(M.rowStatus(6, 0, 1, 5, 1), "neither");
assert.equal(M.rowStatus(6, 0, 1, 5, 2), "both");
assert.equal(M.hex(0x80000000), "80000000");
for (const wrong of ["#6.0.1.5.2.0.8.0", "#6.0.1.5.2.4.0.0", "#3.a", "../", ""])
  assert.equal(M.parse(wrong).join("."), M.defaultView.join("."));
console.log(
  "PASS 9504 endpoints, four independent CSV hashes,",
  orientations,
  "candidate inputs.",
);
