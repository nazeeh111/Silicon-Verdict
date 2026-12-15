const fs=require("node:fs");
const assert=require("node:assert/strict");
const crypto=require("node:crypto");
const {thermalStudy}=require("../docs/temperature/thermal.js");
const read=name=>fs.readFileSync("docs/temperature/"+name,"utf8").trim();
const doc=JSON.parse(read("panel.js").slice("const TEMPERATURE = ".length,-1));
const report=fs.readFileSync("external/thermal/assessment.json");
assert.equal(doc.source,crypto.createHash("sha256").update(report).digest("hex"));
const assessment=JSON.parse(report);
module.exports={doc,thermalStudy};
if(require.main===module){
 const lines=read("boards.csv").split("\n").slice(1);
 let verified=0;
 for(const k of Object.keys(doc.experiments))for(const rule of assessment.method_order[k]){
  for(const layout of Object.keys(doc.experiments[k][rule].boards)){
    const study=thermalStudy(doc,k,rule,layout);
    const selected=lines.filter(x=>x.startsWith([k,rule,layout,""].join(",")));
    assert.deepEqual(selected.map(line=>line.split(",").slice(3).map(Number)),doc.experiments[k][rule].boards[layout]);
    assert.equal(study.ranked.length,25);
    assert.ok(study.ranked.every((r,j,a)=>Math.abs(r[2]-r[3]-r[4])<1.51e-8&&(!j||a[j-1][4]<=r[4])));
    const source=assessment.summary[k];
    const want=layout==="all"?source.rules[rule].regret_pct:source.layout_regret_pct[layout][rule];
    assert.ok(Math.abs(Number(want)*10000-study.cost)<.000006);
    if(layout==="all"){
      const exp=source.rules[rule];
      for(const key of ["wins","losses","errors","strict"]) assert.equal(study[key],exp[key]);
      assert.equal(study.flips,exp.reversals);
      assert.deepEqual(study.limits,exp.versus_local.paired_95_pp.map(v=>Number((Number(v)*1e4).toFixed(8))));
      assert.equal(study.total,41200);
    }else assert.equal(study.limits,null);
    verified++;
  }
 }
 assert.equal(verified,105);
 assert.equal(lines.length,2625);
 assert.throws(()=>thermalStudy(doc,"45","nearer","all"));
 assert.throws(()=>thermalStudy({...doc,measured_project_boards:1},"55","scaled","all"));
 const p=thermalStudy(doc,"55","scaled","all");
 assert.deepEqual([p.changed,p.better,p.worse,p.errors,p.wins,p.losses],[514,17,8,795,276,232]);
 console.log(verified,"configuration, target and rule combinations, 2625 anonymous rows, primary",p.delta);
}
