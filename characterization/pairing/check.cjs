// Exercise the shipped browser arithmetic and hand each report to Python.
"use strict";
const assert=require('node:assert/strict'),fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const page=fs.readFileSync(path.join(__dirname,"../../docs/activity/index.html"),"utf8");
const payload=JSON.parse(page.split('id="source">')[1].split('</script>')[0]);
const script=page.split("<script>\n")[1].split("</script>")[0];
new vm.Script(script);
const model=vm.runInNewContext(script.split("// Document bindings")[0]+"\n({decide,cleanState,exactBudget,address,csvFile})",{URLSearchParams}, {timeout:2500});
const lines=process.argv.includes("--lines");
const ids=[...page.matchAll(/ id="([^"]+)"/g)].map(m=>m[1]);
assert.equal(ids.length,new Set(ids).size);
for(const m of script.matchAll(/(?:el|visible|put|pressed|resultNumber)\("([^"]+)"/g))assert(ids.includes(m[1]),m[1]);
assert.doesNotMatch(page,/\b(?:eval|fetch|innerHTML|sessionStorage|localStorage|XMLHttpRequest|sendBeacon)\b/);
assert(!page.includes("<script src="));
for(const x of ["","1.00001","-1","0e1","a","000","00.1","1.0.1","NaN","100","0."])assert.equal(model.exactBudget(x),null,x);
assert.equal(model.exactBudget(".5").text,"0.5");
assert.equal(model.exactBudget("0.0000").text,"0");
assert.equal(model.exactBudget(" 99.9999 ").units,39999960000);
const clean=h=>model.cleanState(payload,h);
for(const k of ["__proto__","constructor","x/0","toString"])assert.equal(clean("#case="+k).gap,"720");
let n=0,accepted=0;
assert.equal(Object.keys(payload.cases).length,12);
for(const [key,entries] of Object.entries(payload.cases)){
 const [mode,gap]=key.split("/");
 const rows=model.csvFile(payload,key).trim().split("\r\n");
 assert.equal(rows.length,entries.length*2+1);
 for(const line of rows.slice(1)){
    const x=line.split(",");
    assert.equal(x.length,10);assert.equal(x[1],gap);
    assert.equal(x[8],"false");assert.equal(x[9],"0");
    assert(Math.abs(Number(x[5])-Number(x[6])-Number(x[7]))<1e-10);
 }
 for(const err of [0,1,2])for(const lim of ["0","0.0001","0.05","0.1054","0.1055","0.2","7","99.9999"]){
    const b=model.exactBudget(lim);
    const noRead=model.decide(payload,key,b,err,null);
    const indices=noRead.record.events.length?[null,...Array.from({length:noRead.record.events.length+err+1},(_,i)=>i)]:[null];
    for(const reading of indices){
      const row=model.decide(payload,key,b,err,reading).record;
      const config={gap,mode,budget:b,reading,error:err,pair:n%3,port:(n+2)%3};
      assert.equal(model.address(clean(model.address(config))),model.address(config));
      assert.equal(row.count,reading);
      assert(Number.isSafeInteger(row.loss_units));
      if(reading!==null){ assert(row.eligible.length>0); accepted++; }
      if(lines)console.log(JSON.stringify(row));
      n++;
    }
    assert.throws(()=>model.decide(payload,key,b,err,9));
 }
}
assert.equal(Object.keys(payload.waveforms).length,10);
for(const [key,w] of Object.entries(payload.waveforms)){
 assert(w.rows.length>10 && w.rows.every((r,i)=>r.length===7 && (!i||r[0]>w.rows[i-1][0])));
 assert.equal(w.grid.length,64);assert(payload.cases[key]);
}
if(!lines)console.log("Checked",n,"decisions,",accepted,"readings, 12 CSV tables and 10 voltage traces.");
