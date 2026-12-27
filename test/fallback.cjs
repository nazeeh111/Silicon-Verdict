"use strict";
// Compare the shipped HTML with the pinned coordinate and branch certificates.
const assert = require("node:assert/strict"),
  fs = require("node:fs"),
  crypto = require("node:crypto");
const folder = "characterization/shuttle27/expanded/branches/routes/";
const api = require("../" + folder + "view/solve.js");
const read = (p) => fs.readFileSync(p, "utf8");
const html = read("docs/fallback/index.html");
const data = JSON.parse(
  html.match(/<script id="data" type="application\/json">([^<]+)<\/script>/)[1],
);
const study = JSON.parse(read(folder + "certificate.json"));
const sha = (p) =>
  crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex");
for (const file of [
  "view/app.js",
  "view/solve.js",
  "view/style.css",
  "../../view/logic.js",
])
  assert(html.includes(read(folder + file).trim()), file + " stale");
assert(!html.includes("@@"));
assert.equal(data.certificate, sha(folder + "certificate.json"));
assert.equal(data.map.free_sha256, sha(folder + "refresh/free.csv"));
assert.deepEqual(data.guarantees, {
  fixed: 0,
  ready: 9,
  preferred: 9,
  previous: 4,
  three: 14,
  any: 14,
});
assert.deepEqual(
  data.ready.slice(1),
  JSON.parse(read(folder + "../menu.json")).disjoint,
);
const model = api.catalog(data);
assert.equal(model.available.size, 170);
assert.deepEqual(data.map.removed, [354, 356, 358, 360, 362, 364, 366, 368]);
for (const id of data.map.removed) {
  assert(!model.available.has(id));
  assert.throws(() => api.parse(String(id), model.available));
  assert.throws(() => api.solve(model, [id]));
}
const source = new Set(
  read(folder + "refresh/free.csv")
    .trim()
    .split("\n")
    .slice(1),
);
for (const p of model.grid.free) {
  const x = 490080 + 217440 * p.x + 86400 * Number(p.x >= 10);
  const y = 451140 + 396900 * ((27 - p.y) >> 1) + 238140 * ((27 - p.y) % 2);
  assert(source.delete([x, y, 202080, 154980].join(",")));
}
assert(!source.size);
for (const value of [
  "0",
  "421",
  "420,420",
  "420.0",
  "-1",
  "1e2",
  "419..421",
  "420,,484",
  "0416,416",
  "420  ",
  "420 999999999999999999",
]) {
  if (value === "420  ") {
    assert.deepEqual(api.parse(value, model.available), [420]);
    continue;
  }
  assert.throws(() => api.parse(value, model.available));
}
for (const bad of [[420, 420], [null], [true], [10000], ["420"], [-1]])
  assert.throws(() => api.solve(model, bad));
assert.throws(() => api.record(model, [], "unverified"));
assert.deepEqual(
  api.parse("420,  416\n 545", model.available),
  [416, 420, 545],
);
const dump = process.argv.includes("--corpus");
const cases = [];
const reports = new Map();
const digits = Array.from(model.available);
function test(losses) {
  const list = losses.slice().sort((x, y) => x - y);
  const id = list.join(",");
  if (reports.has(id)) return reports.get(id);
  const doc = api.record(model, list, api.keys[cases.length % api.keys.length]);
  assert.deepEqual(doc.lost, list);
  assert.equal(doc.decision, "HOLD");
  for (const attr of ["approved", "submitted", "assigned", "physical"])
    assert.strictEqual(doc[attr], false);
  for (const k of api.keys) {
    const p = doc.policies[k];
    assert(Number.isSafeInteger(p.panels) && p.panels >= 0);
    assert.equal(!!p.addresses, p.panels > 0);
    assert.equal(!!p.branches, p.panels > 0);
    assert.equal(p.sites.length, p.panels ? 14 : 0);
    assert(p.sites.every((s) => model.available.has(s) && !list.includes(s)));
    if (p.addresses) {
      assert(p.addresses.every((a) => p.sites.includes(a)));
      assert.equal(new Set(p.addresses.map((a) => a >> 5)).size, 8);
    }
    if (list.length <= data.guarantees[k]) assert(p.panels > 0);
    assert(p.panels <= doc.policies.any.panels);
  }
  assert(doc.policies.preferred.panels <= doc.policies.three.panels);
  assert(doc.policies.ready.panels <= doc.policies.preferred.panels);
  if (dump) process.stdout.write(JSON.stringify(doc) + "\n");
  reports.set(id, doc);
  cases.push(list);
  return doc;
}
const pairs = {
  previous: "previous_branches",
  preferred: "preferred_branches",
  three: "three_routes",
  any: "unrestricted",
};
for (const [key, example] of Object.entries(study.examples)) {
  assert.deepEqual(data.scenarios[key], example.lost);
  const got = test(example.lost).policies;
  for (const [a, b] of Object.entries(pairs)) {
    assert.equal(got[a].panels, example[b].panels);
    assert.equal(got[a].branches, example[b].assignments_left);
    assert.deepEqual(got[a].addresses, example[b].choice?.addresses ?? null);
    assert.deepEqual(got[a].sites, example[b].choice?.sites ?? []);
  }
  assert.equal(got.fixed.panels, Number(example.fixed_preferred_survives));
  assert.equal(got.ready.panels, example.eleven_ready.remaining);
  assert.deepEqual(got.ready.addresses, example.eleven_ready.chosen);
}
assert.deepEqual(
  test([416, 418, 420, 422, 424, 428, 430]).policies.ready.addresses,
  [426, 490, 562, 626, 819, 883, 690, 754],
);
assert.equal(test([416, 420, 422]).policies.ready.addresses[0], 418);
const more = test(Array.from({ length: 20 }, (_, i) => 544 + i)).policies;
assert.equal(more.three.panels, 0);
assert(more.any.panels > 0);
assert.equal(test(digits).policies.any.panels, 0);
for (const p of digits) test([p]);
let seed = 345981;
function draw(max) {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return seed % max;
}
for (let i = 0; i < 112; i++) {
  const pool = digits.slice(),
    size = [2, 5, 8, 9, 10, 13, 14, 15, 16, 20, 45, 97][i % 12],
    removed = [];
  while (removed.length < size)
    removed.push(pool.splice(draw(pool.length), 1)[0]);
  test(removed);
}
if (!dump)
  console.log(
    cases.length + " lists, all 170 single withdrawals, six policies. HOLD.",
  );
