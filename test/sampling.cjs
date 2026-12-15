"use strict";
const assert=require("node:assert/strict");
const path=require("node:path");
const fs=require("node:fs");
const crypto=require("node:crypto");
const root=path.resolve(__dirname,"..");
const base=path.join(root,"docs/sampling");
const {compute,valid}=require(path.join(base,"rates.js"));
const json=name=>JSON.parse(fs.readFileSync(path.join(root,"bench/lineage/sampling",name),"utf8"));
const raw=fs.readFileSync(path.join(base,"counts.js"),"utf8");
const data=JSON.parse(raw.trim().split(" = ")[1].slice(0,-1));
const rate=(policy,w,f,rate)=>compute(data,policy,w,f,rate);
function run(){
 assert.ok(valid(data));
 const ref=json("result.json"),band=json("band.json");
 for (const [n,v] of [["result.json",data.point],["band.json",data.band]]){
   const b=fs.readFileSync(path.join(root,"bench/lineage/sampling",n));
   assert.equal(crypto.createHash("sha256").update(b).digest("hex"),v);
 }
 for (const [name,p,a,b,h] of data.inputs){
   const val=ref.windows.both[name];
   assert.deepEqual([p,a,b,h],[val.fixed,val.start,val.stop,val.hold]);
 }
 const csv=fs.readFileSync(path.join(base,"rates.csv"),"utf8").trim().split("\n").slice(1);
 assert.equal(csv.length,9624);
 const items=new Set();let agreements=0;let decisions=0;
 for (const line of csv){
   const [budget,grid,width,ppm,r,n,physical,gate]=line.split(",");
   assert.deepEqual([physical,gate],["false","HOLD"]);
   const key=(grid==="whole_ps"?"integer":budget==="25"?"both":"fixed")+budget;
   items.add([key,width,ppm,r].join("/"));
   const rec=rate(key,+width,+ppm,+r);
   assert.equal(rec.n,+n);
   const label=["clear","single","both"][+width];
   const test=ref.scenarios[key].reader[label];
   const bandCase=band.cases[key+"/"+label];
   const example=+ppm===0?test.illustrations[r+"000"]?.choices:bandCase?.examples[r];
   if(example){
     const picked=Object.fromEntries(rec.rows.filter(v=>v.pass).map(v=>[v.key,Math.round(2000*v.ps)]));
     assert.deepEqual(picked,example);
     agreements++;
   }
   if(+ppm===0){
     assert.equal(rec.first,test.min_integer_gsa??0);assert.equal(rec.last,test.all_integers_from_gsa??0);
   }else if(bandCase){
     assert.equal(rec.first,bandCase.first.gsa);assert.equal(rec.last,bandCase.all_integers_from_gsa);
   }
   for (const row of rec.rows){
     assert.equal(row.pass,row.needed!==null&&row.needed<=+budget);
     if(row.ps!==null){
       const u=ref.windows.both[row.key],x=row.ps*2000;
       assert.ok(Math.min(x-u.start,u.stop-x,u.hold)>2000*budget);
       if(grid==="whole_ps") assert.ok(Number.isInteger(row.ps));else assert.equal(x,u.fixed);
     }
     decisions++;
   }
 }
 assert.equal(items.size,9624);assert.equal(decisions,57744);
 assert.equal(rate("integer17",0,0,125).rows[3].needed,17);
 assert.equal(rate("integer17",0,50,125).rows[3].pass,false);
 for(const op of [s=>s.physical=true,s=>s.decision="APPROVED",s=>s.inputs[0][2]++,s=>s.counts["integer17/1/0"]="6",s=>s.digital=""]){
    const x=structuredClone(data);op(x);assert.equal(valid(x),false);
 }
 for(const params of [["fixed15",0,0,0],["fixed15",0,0,402],["integer17",0,50,125.01],["bad",0,0,125],
    ["integer17",-1,0,100],["integer17",2,-1,15]])assert.throws(()=>rate(...params));
 console.log("PASS",items.size,"profiles at nominal rates,",decisions,"individual decisions,",agreements,"exact choice replays");
}
if(require.main===module)run();
module.exports={data,base,rate};
