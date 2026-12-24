"use strict";
const assert = require("node:assert/strict")
const fs=require("node:fs")
const {createHash}=require("node:crypto")
for(const filename of ["readbacks","signals","engine"]) require("../docs/bit-lab/"+filename+".js")
const lab=globalThis.SV_LAB,data=globalThis.SV_READS
const packed=createHash("sha256"), pad=0x100000000
const states=lab.listing()
let runs=0, senses=0
assert.equal(data.physical,false)
assert.equal(states.length,198)
assert.equal(states.filter(x=>x.targets===0).length,3)
assert.equal(states.reduce((t,x)=>t+x.targets,0),720)
for(const name of data.choices){
 let hits=0
 for(const row of states){
   assert.equal(lab.index(row.f,row.n,row.carry),row.i)
   const ordinary=data.rows[row.i]
   const pair=ordinary.policies[name]
   assert.equal(pair.before.length,54)
   assert.equal(pair.after.length,54)
   for(const l of [0,1]){
     for(const bit of ordinary.bits){
       const v=lab.normalize({i:row.i,l,b:bit,p:name})
       const out=lab.read(v)
       const old=Number.parseInt(out.arm,16)
       const answer=(Number.parseInt(out.a,16)+old+1-row.carry)%pad
       assert.equal(answer,Number.parseInt(out.sum,16))
       const mask=2**bit
       const wanted=((answer&~mask)|(old&mask))>>>0
       assert.equal(wanted,Number.parseInt(out.retained,16))
       assert.equal(wanted!==answer,out.hit)
       hits+=Number(out.hit)
       for (const k of [out.held,out.post]){
          const bytes=Buffer.from(k,"hex")
          packed.update(bytes);packed.update(bytes.reverse())
       }
       runs++
     }
   }
 }
 assert.equal(hits,2*data.counts[name][0])
 const forecast = []
 for (const [m,layout] of data.layouts.entries()) {
   for (const c of ["tt","ff","ss"]){
     for (const row of states)for(const l of [0,1]){
       const v=lab.normalize({m,c,i:row.i,l,p:name,b:-1})
       const target=layout.targets[c][Math.floor(row.i/4)%66][l]
       const item=lab.read(v)
       if (target.length){
         assert.deepEqual([v.b],target);assert.equal(item.target,true)
         forecast.push(+item.hit)
       }else assert.equal(item.target,false)
       senses++
     }
   }
 }
 assert.equal(forecast.length,6885)
 assert.equal(forecast.reduce((s,x)=>s+x,0),data.counts[name][1])
}
const actual=packed.digest("hex")
assert.equal(runs,4320)
assert.equal(actual,data.raw)
const manifest=JSON.parse(fs.readFileSync("bench/carrytile/targets/records/manifest.json","utf8"))
for(const {mode} of data.layouts) assert.equal(actual,manifest.manifest.files["audit/carryline-reports/"+mode+"-faults.bin"])
const sample=lab.normalize({})
assert.equal(lab.csv(sample).length,649)
const none=lab.csv(lab.normalize({i:5}))
assert.equal(none.length,325)
assert.ok(none.slice(1).every(r=>["preload","nominal"].includes(r[9])))
assert.equal(lab.csv({...sample,page:"panel"}).length,199)
let windows=0
for (const [view, group] of globalThis.SV_SIGNALS.entries()){
 assert.equal(group.physical,false)
 for(const d of ["default","neural"]) for(const k of [31,32]){
   const x=lab.normalize({page:"signals",view,k,d})
   const {series}=lab.signals(x)
   assert.equal(lab.csv(x).length,1+series.reduce((n,q)=>n+q.samples.length,0))
   for(const item of series){
     const mid=group.volts*5e5
     let events=0
     for(let i=1;i<item.samples.length;i++){
        const [t0,y0]=item.samples[i-1],[t1,y1]=item.samples[i]
        if((y0<mid)!==(y1<mid)){
           events++
           assert.ok(Math.abs(t0+(mid-y0)*(t1-t0)/(y1-y0)-item.delay)<1.5)
           assert.deepEqual([t0,t1],item.bracket)
        }
     }
     assert.equal(events,1)
     windows++
   }
 }
}
assert.equal(lab.normalize({i:-1,c:"anything",p:"injected",b:90,m:22}).i,253)
console.log({runs,senses,windows,actual})
