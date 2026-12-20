// Re-enumerate the viewer's entire population and every possible single loss.
"use strict";
const assert = require("node:assert/strict"),
  fs = require("node:fs"),
  crypto = require("node:crypto");
const dir = "characterization/shuttle27/expanded/",
  api = require("../" + dir + "view/logic.js");
const read = (k) => fs.readFileSync(k, "utf8"),
  load = (k) => JSON.parse(read(dir + k));
const html = read("docs/shuttle/index.html");
const data = JSON.parse(
  html.match(/<script type="application\/json" id="data">([^<]+)<\/script>/)[1],
);
const sha = (b) => crypto.createHash("sha256").update(b).digest("hex");
assert(!html.includes("@@"));
for (const file of ["style.css", "page.js", "logic.js"])
  assert(html.includes(read(dir + "view/" + file).trim()));
assert.equal(data.inputHash, sha(fs.readFileSync(dir + "map.csv")));
assert.equal(data.decision, "HOLD");
assert.equal(data.assigned, false);
assert.equal(data.devices, 0);
const newest = api.grid(data.latest),
  prior = api.grid(data.old);
assert.equal(newest.free.length, 186);
assert.equal(prior.free.length, 14);
const report = load("screen.json");
for (const [name, row] of Object.entries(report.sizes)) {
  const arms = api.shapes(newest, name.split("x").map(Number));
  const expected = read(dir + "anchors.csv")
    .trim()
    .split("\n")
    .filter((x) => x.startsWith(name + ","))
    .map((x) => x.split(",").slice(1).map(Number));
  assert.deepEqual(
    arms.map((x) => [x.x, x.y, x.branch, x.block, x.addr]),
    expected,
  );
  assert.equal(new Set(arms.map((x) => x.key)).size, row.footprints);
}
let examined = 0,
  exclusions = 0;
for (const [record, grid, counts] of [
  [data.latest, newest, [86, 35, 49100, 31, 1083640]],
  [data.old, prior, [6, 0, 0, 0, 0]],
]) {
  const codes = grid.cells.filter((t) => t.addr !== null).map((t) => t.addr);
  assert.equal(new Set(codes).size, record === data.latest ? 480 : 320);
  let n = 0;
  for (const tiles of [2, 4, 6, 8, 14]) {
    const mirrorCount = counts[n++];
    for (const reflected of tiles === 6 || tiles === 14
      ? [true]
      : [true, false]) {
      const p = api.plan(grid, tiles, reflected);
      const target = reflected
        ? mirrorCount
        : record === data.old
          ? Number(tiles === 2) * 48
          : { 2: 15525, 4: 2775, 8: 2152 }[tiles];
      assert.equal(p.count, target);
      assert.throws(() => p.at(-1), RangeError);
      assert.throws(() => p.at(target), RangeError);
      if (record === data.latest && reflected && tiles === 14)
        assert.deepEqual(api.addresses(p.at(0)), data.panel);
      if (record === data.latest && reflected && tiles === 4)
        assert.deepEqual(api.addresses(p.at(0)), [289, 353]);
      const visited = new Set(),
        hits = new Int32Array(grid.cells.length);
      const stamp = new Int32Array(grid.cells.length).fill(-1);
      for (let i = 0; i < p.count; i++) {
        const pairs = p.at(i);
        let id = 0,
          branches = 0,
          occupied = 0;
        for (const pair of pairs) {
          const [a, b] = pair;
          if (reflected) {
            assert.equal(a.x + b.x, grid.w - 1);
            assert.equal(a.y, b.y);
            assert.equal(a.block, b.block);
            id = id * 1024 + a.addr;
          } else id = [a.key, b.key].sort().join("/");
          for (const member of pair) {
            assert.equal(branches & (1 << member.branch), 0);
            branches |= 1 << member.branch;
            for (const k of member.members) {
              assert(grid.cells[k].free);
              assert.notEqual(stamp[k], i);
              stamp[k] = i;
              hits[k]++;
              occupied++;
            }
          }
        }
        assert.equal(occupied, tiles);
        assert(!visited.has(id));
        visited.add(id);
        if (i % 999 === 0) assert.equal(api.selected(pairs).size, tiles);
      }
      assert.equal(visited.size, p.count);
      for (const lost of grid.free) {
        const reduced = api.grid(record, lost.addr);
        const q = api.plan(reduced, tiles, reflected);
        assert.equal(q.count, target - hits[lost.index]);
        if (q.count) assert(!api.selected(q.at(0)).has(lost.index));
        exclusions++;
      }
      examined += p.count;
    }
  }
}
const bytes = fs.readFileSync(dir + "writes/records/routed/captures.bin");
assert.equal(sha(bytes), data.digest);
assert.deepEqual(Object.keys(data.trials), ["13", "15", "45", "47"]);
let records = 0;
for (const [i, addresses] of Object.entries(data.trials)) {
  for (const [addr, conditions] of Object.entries(addresses)) {
    const row = Number(i) + (addr === "291" ? 0 : 48);
    for (const [key, obs] of Object.entries(conditions)) {
      const offset =
        key === "clean"
          ? 8640 + 6 * 48 * 66 + 122 * row
          : 8640 + 30720 + 25536 + 122 * row;
      assert.equal(obs.offset, offset);
      assert.equal(bytes[offset], obs.cmd);
      assert.equal(
        bytes.subarray(offset + 2, offset + 34).toString("hex"),
        obs.before,
      );
      assert.equal(
        bytes.subarray(offset + 36, offset + 68).toString("hex"),
        obs.after,
      );
      assert.equal(bytes[offset + 36 + 37], obs.mode);
      records++;
    }
    assert.notEqual(conditions.clean.before, conditions.swapped.before);
    assert.equal(
      conditions.clean.after === conditions.swapped.after,
      addr === "355" || Number(i) > 40,
    );
  }
}
console.log({ examined, exclusions, records });
