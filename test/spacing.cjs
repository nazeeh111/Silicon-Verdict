const fs=require("node:fs");
const path=require("node:path");
const assert=require("node:assert/strict");
const root=path.resolve(__dirname,"..");
const base=path.join(root,"docs/spacing");
const study=path.join(root,"bench/lineage/spacing");
const read=f=>fs.readFileSync(f,"utf8");
const freeze=JSON.parse(read(path.join(study,"frozen.json")));
const csv=read(path.join(base,"crossings.csv")).trim().split("\n").slice(1).map(l=>l.split(","));
const model=JSON.parse(read(path.join(base,"probes.js")).split(" = ")[1].split(";")[0]);
const {summarize}=require(path.join(base,"pulse.js"));

function test(){
  assert.equal(model.rows.length,6);
  assert.equal(csv.length,144);
  const ids=new Set();
  let precocious=0;
  assert.equal(model.evidence,"reduced_circuit_simulation");
  const stats={midpoint:[0,0,0,0],scale:[0,0,0,0],subtract:[0,0,0,0]};
  for(const r of model.rows){
    const entry=freeze.cases[r.input];
    const cfg=entry.corner[r.view];
    assert.deepEqual(r.pins,entry.stimulus);
    assert.deepEqual(r.target,cfg.bits.target);
    assert.deepEqual(r.window_fs,[cfg.window.lower_fs,cfg.window.upper_fs]);
    assert.deepEqual([r.old,r.new],[entry.old,entry.new]);
    for(const rule of Object.keys(stats)){
      const key=r.input+"-"+r.view+"-"+rule;
      assert.ok(!ids.has(key));
      ids.add(key);
      const forecast=cfg.conditions[rule];
      const v=stats[rule];
      for(const setting of ["center","fine"]){
        const {test,wave,split,matches,lateCapture}=summarize(r,rule,setting);
        const mode=setting==="center"?rule:rule+"-fine";
        const receipt=JSON.parse(read(path.join(study,"records",r.view,mode,"transient-spacing.json")));
        assert.equal(test.ps,forecast.period_ps);
        assert.equal(test.slack2,Math.min(...Object.values(forecast.slack_twice_fs)));
        assert.equal(wave.raw,receipt.pin.commit);
        assert.match(wave.raw,/^[a-f0-9]{40}$/);
        assert.deepEqual(test.failed,forecast.failed);
        assert.equal(test.category==="target",matches===4);
        assert.equal(test.category==="split",split);
        precocious+=lateCapture.filter(Boolean).length;
        if(setting==="center"){
          v[0]+=Number(matches===4);
          v[1]+=Number(test.slack2>0);
          v[2]+=Number(split);
          v[3]+=matches;
        }
        const lines=csv.filter(line=>line[1]===r.input&&line[2]===r.view&&line[3]===rule&&line[4]===setting);
        assert.equal(lines.length,4);
        for(const [i,line] of lines.entries()){
          assert.equal(line[0],model.evidence);
          assert.equal(Number(line[6]),entry.lanes[i]);
          assert.equal(Number(line[7]),r.target[i]);
          assert.equal(Number(line[8]),test.captured[i]);
          assert.ok(Math.abs(Number(line[9])*1000-wave.fs[i])<=0.500001);
          assert.equal(line[12],wave.raw);
          assert.equal(line[13],model.result);
        }
      }
    }
  }
  assert.equal(ids.size,18);
  assert.equal(precocious,2);
  assert.deepEqual(stats,{midpoint:[6,6,0,24],scale:[6,0,0,24],subtract:[3,0,2,20]});
  assert.throws(()=>summarize(model.rows[0],"shift","center"));
  assert.throws(()=>summarize(model.rows[0],"scale","wide"));
  console.log("PASS 18 pulse choices, 36 solver checks, both early misses and all 144 lane records");
}
if(require.main===module)test();
module.exports={model,summarize,base};
