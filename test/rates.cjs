"use strict";

// Every byte of evidence is pinned independently of the Python renderer.
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { existsSync, readFileSync, readdirSync } = require("node:fs");
const { Script } = require("node:vm");
const base = "bench/carrytile/common_pulse/transfer";
const path = "docs/rates/index.html";
const evidence = readFileSync(base + "/sampled.json");
const digest = buf => createHash("sha256").update(buf).digest("hex");
assert.equal(digest(evidence), "3b9e2cc4381243197ab36ee753dc812a8fadd01ced42ff3b0d5470b4af94d283");
const doc = JSON.parse(evidence);
assert.equal(doc.plan, digest(readFileSync(base + "/sampling-plan.md")));
assert.deepEqual([doc.device_tested, doc.approved, doc.decision], [false, false, "HOLD"]);
assert.deepEqual(doc.order, ["carrytile-matched","carryfliptile-matched"].flatMap(
  v => ["tt","ff","ss"].map(c => [v,c])));
const html = readFileSync(path, "utf8");
const embedded = JSON.parse(html.match(/<script id="evidence" type="application\/json">([^<]+)<\/script>/)[1]);
const scripts = [...html.matchAll(/<script>([\s\S]+?)<\/script>/g)];
assert.equal(scripts.length, 1);
new Script(scripts[0][1], {filename: path}); // Parse the reader without executing it.
assert.doesNotMatch(html, /<script[^>]+src=|<link[^>]+stylesheet|{{[A-Z]+}}/);
const directory = readFileSync("docs/index.html", "utf8");
const members = readdirSync("docs").filter(n => existsSync("docs/" + n + "/index.html"));
assert.ok(directory.includes(">" + members.length + " interactive studies</p>"));
assert.equal((directory.match(/href="rates\/index.html"/g) || []).length, 1);
const rates = [...Array.from({length:81}, (_,i) => 16+i),100,160,320];
const cases = [[1,3],[1,4],[2,6]];
const population = 2n ** 65n, target = population / 8n;
assert.equal(BigInt(doc.population), population);
function shrink(value) {
  const count = BigInt(value), q = count >> 30n;
  assert.ok(count >= 0 && count <= population && q << 30n === count);
  return Number(q);
}
function schedule(raw, budget) {
  if (raw === null) return null;
  assert.equal(raw.levels.length, budget);
  assert.ok(raw.levels.every((n,i,x) => Number.isInteger(n) && n>=1000 && n<=100000 && (!i || x[i-1]<n)));
  const counts = raw.counts.map(BigInt);
  assert.equal(counts.length, 6);
  assert.equal(counts.reduce((x,y) => x+y), BigInt(raw.mass));
  assert.equal(counts.reduce((x,y) => x<y?x:y), BigInt(raw.minimum));
  return [raw.levels, raw.counts.map(shrink)];
}
function point(row,i) {
  assert.deepEqual([row.hits,row.budget], cases[i]);
  if (row.witness === null) assert.equal(row.floor, "0");
  else assert.equal(row.witness.minimum, row.floor);
  if (row.transfer) assert.ok(BigInt(row.transfer.minimum) <= BigInt(row.floor));
  return [shrink(row.floor), schedule(row.witness,row.budget), schedule(row.transfer,row.budget)];
}
assert.equal(doc.runs.length, 168);
assert.deepEqual(embedded, doc.runs.map((r,i) => {
  assert.deepEqual([r.rate,r.delivery_ps], [rates[i%84],i<84?0:25]);
  assert.equal(r.g_ps, r.delivery_ps + 2 + Math.ceil(2000/r.rate));
  assert.equal(r.sampled.length, 3);
  assert.equal(r.symmetric.length, 3);
  for (const j of [0,1,2]) assert.ok(BigInt(r.sampled[j].floor) >= BigInt(r.symmetric[j].floor));
  return [r.rate,r.delivery_ps,r.g_ps,r.sampled.map(point),r.symmetric.map(point)];
}));

// Check every summary count and every lost qualification, including the 16 GSa/s ceiling.
assert.match(html, /at least two reconstructed clock intervals/);
const all = doc.runs.flatMap(v => v.sampled);
const attains = v => BigInt(v.floor) >= target;
assert.deepEqual([
  all.filter(v => v.transfer && BigInt(v.transfer.minimum) >= target).length,
  all.filter(v => attains(v) && v.transfer && BigInt(v.transfer.minimum) < target).length,
  all.filter(v => attains(v) && v.transfer === null).length
], [93,231,18]);
const summaries = [];
for (const b of [0,25]) {
  const runs = doc.runs.filter(v => v.delivery_ps === b);
  for (const j of [0,1,2]) {
    const ok = (v,arm) => BigInt(v[arm][j].floor) >= target;
    const passed = arm => runs.filter(v => ok(v,arm)).map(v => v.rate);
    const left = passed("sampled"), right = passed("symmetric");
    const losses = runs.slice(1).filter((v,i) =>
      ok(runs[i],"sampled") && !ok(v,"sampled")).map(v => v.rate);
    summaries.push([left.length,right.length,left[0],right[0],losses]);
    assert.equal(BigInt(runs[0].sampled[j].floor), j===1 ? population/128n : 0n);
  }
  assert.equal(runs.filter(v => v.sampled[2].transfer===null).length, b===0?56:84);
}
assert.deepEqual(summaries, [
  [75,71,22,29,[23,28]],[80,78,20,22,[]],[45,39,54,61,[56]],
  [66,54,32,46,[34,40]],[75,70,25,30,[]],[1,1,320,320,[]]
]);
assert.deepEqual(doc.runs.slice(39,42).map(v => BigInt(v.sampled[2].floor)),
  [target, target/4n, target]);
assert.deepEqual(doc.runs[40].sampled[2].witness.levels.slice(0,2), [30768,30840]);
assert.equal(doc.runs[0].sampled[1].transfer.minimum, "0");
assert.ok(BigInt(doc.runs[0].sampled[1].transfer.mass)>0n);
console.log("Verified 1,008 schedule projections, three budgets and two delivery bounds. HOLD.");
module.exports = {html, doc, rates, cases};
