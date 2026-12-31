// Pure calculation tests for the exact source shipped in the standalone page.
// No browser, packages or downloads. Use Node 22+.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const html = fs.readFileSync(path.join(__dirname,"../../docs/reserve/index.html"),"utf8");
const examples = fs.readFileSync(path.join(__dirname,"examples.json"),"utf8").trim();
const json=html.split('<script id="records" type="application/json">')[1].split("</script>")[0];
assert.equal(json,examples);
// The visually hidden labels in wide rows used to overflow the document.
assert.match(html,/#matrix td\{position:relative\}/);
assert.match(html,/#matrix td \.sr\{inset:0 auto auto 0\}/);
assert.match(html,/\.scroll\{position:relative;max-width:100%;overflow:auto/);
const code=html.split("<script>\n")[1].split("</script>")[0];
new vm.Script(code);
const calc = code.split("// End of the calculation.")[0];
const api=vm.runInNewContext(calc + "\n({audit,assess,units,picoseconds,fraction})",{}, {timeout:3000});
const docs=JSON.parse(json);
assert.equal(Object.keys(docs).length,7);
assert.deepEqual([...html.matchAll(/<option value="([a-z]+-[0-9]+)"/g)].map(m=>m[1]).sort(),Object.keys(docs).sort());
assert.equal(api.picoseconds("73999"),"73.999");
assert.equal(api.picoseconds("1000"),"1");
assert.equal(api.picoseconds("49062500"),"49,062.5");
assert.equal(api.fraction(1n<<58n,1n<<65n),"1/128");
assert.equal(api.fraction(0n,1n<<65n),"0");
assert.equal(api.fraction(7n,7n),"1");
const ids=[...html.matchAll(/ id="([^"]+)"/g)].map(m=>m[1]);
assert.equal(ids.length,new Set(ids).size);
for(const m of code.matchAll(/\bel\("([^"]+)"\)/g))assert.ok(ids.includes(m[1]),m[1]);
assert.doesNotMatch(html,/\b(?:fetch|XMLHttpRequest|sendBeacon|WebSocket|localStorage|sessionStorage|innerHTML|outerHTML|insertAdjacentHTML)\b/);
assert.doesNotMatch(html,/<script\b[^>]*\bsrc=/);
let scores=0,bands=0;
for(const doc of Object.values(docs)){
  api.audit(doc);
  for(const [cap,row] of Object.entries(doc.choices)){
    const scale=api.units(doc,cap);
    assert.equal(BigInt(doc.source.total_weight)%scale,0n);
    for(const id of Object.values(row)){
      const p=doc.schedules[id];
      assert.equal(api.assess(p,new Set()).weight,BigInt(p.weight));
      for(const x of [p.weight,p.minimum_weight,p.fixed_weight,...p.losses.map(v=>v.weight)])assert.equal(BigInt(x)%scale,0n);
      scores++;
      for(const v of p.losses){
        const lost=api.assess(p,new Set(v.removed_fs));
        assert.equal(lost.weight,BigInt(v.weight));
        assert.deepEqual([...lost.lost],v.lost);
        assert.deepEqual([...lost.missing.keys()].sort(),v.lost);
        bands++;
      }
    }
  }
}
const demo=docs["adder-50000"];
const unit=api.units(demo,4);
const fixed=demo.schedules[demo.choices[4].fixed],wide=demo.schedules[demo.choices[4].survivors];
assert.equal(BigInt(demo.source.total_weight)/unit,8388608n);
assert.equal(BigInt(wide.minimum_weight)/unit,32769n);
assert.equal(BigInt(fixed.minimum_weight)/unit,32768n);
assert.equal(wide.fixed_cases.length,0);
assert.equal(fixed.fixed_cases.length,4);
for(const mutate of [
  d=>d.physical=true, d=>d.measurements=true, d=>d.approved=true, d=>d.source.total_weight=123,
  d=>d.source.report_sha256="0", d=>delete d.choices["2"], d=>d.choices[4].fixed="unknown",
  d=>d.choices[0].fixed=d.choices[4].fixed, d=>d.source.kept_fs=["5"],
  d=>d.schedules[d.choices[4].fixed].group_hits++,d=>d.schedules[d.choices[4].fixed].fixed_cases.pop(),
  d=>d.schedules[d.choices[4].fixed].losses[0].removed_fs=[],
  d=>d.schedules[d.choices[4].survivors].losses[0].lost=[],
  d=>d.schedules[d.choices[4].survivors].losses[0].weight="1",
  d=>d.schedules[d.choices[4].survivors].weight="100000",
  d=>d.schedules[d.choices[4].survivors].minimum_weight="0",
  d=>d.schedules[d.choices[4].survivors].requests_fs.reverse(),
  d=>d.schedules[d.choices[4].survivors].hits["<bad>"]={weight:"2",clocks:{}}
]){
  const copy=structuredClone(demo);
  mutate(copy);
  assert.throws(()=>api.audit(copy));
}
console.log("Verified",scores,"priorities and",bands,"loss positions in the shipped explorer");
