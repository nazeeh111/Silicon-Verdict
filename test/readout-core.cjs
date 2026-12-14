// Cross-check the display's arithmetic against frozen path data and signed reports.
const {readFileSync}=require("node:fs");
const assert=require("node:assert/strict");
const api=require("../docs/readout/compare.js");
const read=k=>JSON.parse(readFileSync(k,"utf8"));
const record=read("bench/lineage/pulses/result.json");
const plan=read("bench/lineage/pulses/stimuli.json");
const freeze=read("bench/lineage/aperture/frozen.json");
const text=readFileSync("docs/readout/data.js","utf8");
const dataset=JSON.parse(text.slice("window.SV_READOUT = ".length).trim().slice(0,-1));
const scenarios=[];
assert.equal(dataset.physical,false);
assert.equal(dataset.units,"fs");
assert.equal(dataset.source,freeze.digital_sha256);
assert.equal(dataset.rows.length,8);
assert.deepEqual(dataset.rows.map(r=>r.case).sort(),Object.keys(record.probes).sort());
for(const row of dataset.rows){
  const result=record.probes[row.case];
  const entries=plan.layouts[row.layout].comparisons[row.case];
  assert.deepEqual(Object.keys(row.probes).sort(),api.policies.slice().sort());
  const arm=row.case.startsWith("sub_")?row.case.slice(4):null;
  assert.deepEqual(row.predictions,arm?freeze.trials[arm].corner:null);
  for (const m of api.policies) {
    const t=result[m],x=entries.chosen[m],p=row.probes[m];
    assert.equal(t.usable,true);
    assert.deepEqual([p.lanes,p.input,p.bit,p.direct,p.controlSdf,p.controlSta,p.sdf],[entries.lanes,x.stimulus,x.output,t.order==="direct",x.control_fs,t.sta_control_fs,x.prediction.period_fs]);
    for(const c of api.corners)assert.deepEqual(p.sta[c],t.sta_period_fs[c].map(v=>v[0]));
    for(const c of api.corners) {
      const points=[p.controlSdf[c],p.controlSta[c],...p.sdf[c].flat(),...p.sta[c]];
      const [lo,hi]=api.domain(points);
      for (const v of points) assert((Math.min(v-lo,hi-v)/(hi-lo))*109>7);
    }
    for(const radius of [0,25,50]) {
      const rating=api.assess(p,radius);
      const a=t.joint.sensitivity[radius];
      assert.deepEqual([rating.H,rating.W,rating.least],[t.joint.control_fs,t.joint.separation_fs,t.joint.score_fs]);
      assert.equal(rating.sdf,t.sdf.sensitivity[radius].qualifies);
      assert.equal(rating.sta,t.sta.sensitivity[radius].qualifies);
      assert.equal(rating.pass,a.qualifies);
      assert.equal(rating.literal,a.literal);
      for(const c of api.corners){
        const d=rating.details[c];
        if(a.literal){
          const ref=a.intervals[c];
          assert.deepEqual([d.lower,d.upper,d.upper+d.lower,d.upper-d.lower],[ref.lower_fs,ref.upper_fs,ref.midpoint_twice_fs,ref.half_width_twice_fs]);
        }
      }
      scenarios.push({ref:row.case,m,radius,rating});
    }
  }
}
for(const radius of [0,25,50,100]){
  const rows=api.csv(dataset,radius).trim().split("\r\n");
  assert.equal(rows.length,481);
  assert(rows.every(x=>x.split(",").length===23));
  assert(rows.slice(1).every(x=>x.endsWith(",false")));
}
assert.throws(()=>api.assess(dataset.rows[0].probes.executed,2.5));
assert.throws(()=>api.assess(dataset.rows[0].probes.executed,-1));
assert.equal(scenarios.filter(x=>x.radius===25&&x.rating.pass).length,2);
console.log("PASS 120 registered decisions and 360 corner intervals. Simulated values only.");
module.exports={api,dataset,scenarios};
