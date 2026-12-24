"use strict";
const assert = require("node:assert/strict")
const fs=require("node:fs")
const {createHash}=require("node:crypto")
for(const filename of ["readbacks","signals","cell-data","engine"]) require("../docs/bit-lab/"+filename+".js")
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
const summary=JSON.parse(fs.readFileSync('characterization/transient/preload_exchange/outcomes.json'));
assert.equal(globalThis.SV_SIGNALS.length,6)
assert.equal(createHash("sha256").update(fs.readFileSync('docs/bit-lab/signals.js')).digest("hex"),'fd6cbf3355c8a6b082d7385df64d71221d6888d7c0ca1d85534318a94d35c542')
const hits=new Set()
let failures=0, picks=0
for (const [view,group] of globalThis.SV_SIGNALS.entries()){
 for(const k of [31,32]){
   const ref=summary.endpoint_selection[[group.mode,group.corner,k].join("-")]
   for(const d of ["default","neural"]) for(const pin of [29,30,31]) for(const pair of Object.keys(lab.contrasts)){
     const config=lab.normalize({page:"signals",k,d,view,pin,pair})
     const got=lab.signals(config)
     const {series,delta,interval}=got
     assert.equal(series.length,2)
     assert.ok(interval[0]<=delta && delta<=interval[1])
     for (const item of series) {
       const key=[view,k,d,pin,item.name].join("/")
       hits.add(key)
       assert.equal(item.bit,pin)
       assert.equal(item.samples.length,142)
       const mid=group.volts*500000
       const brackets=item.samples.filter(([t])=>item.bracket.includes(t))
       assert.equal(brackets.length,2)
       const [[ta,ya],[tb,yb]]=brackets
       assert.ok((ya-mid)*(yb-mid)<=0)
       assert.ok(Math.abs(ta+(tb-ta)*(mid-ya)/(yb-ya)-item.delay)<1.5)
       const path="characterization/transient/preload_exchange/records/"+(item.name==="applied"?"retention/":"")+group.mode+"-"+group.corner+".json"
       const src=JSON.parse(fs.readFileSync(path))
       assert.equal(item.source,src.receipt.pin.commit)
       const sample=src.observations[["operands",group.mode,group.corner,k,item.name,"fine"].join("-")]
       assert.equal(item.printed,sample.printed_sha256)
       assert.equal(item.delay,sample.summary.endpoints[got.pin].last_delay_fs)
     }
     const raw=lab.csv(config)
     assert.equal(raw.length,285)
     assert.deepEqual([...new Set(raw.slice(1).map(r=>r[9]))],[...new Set(series.map(s=>s.source))])
     assert.equal(got.gaps[0].delta,ref.gaps_fs.fixed[ref.policies.indexOf(series[1].name)])
     assert.equal(got.gaps[1].delta,ref.gaps_fs.corner[ref.policies.indexOf(series[1].name)])
     if(got.outside){
       failures++
       assert.equal(group.mode,"carryfliptile")
       assert.equal(got.pin,29)
       assert.notEqual(pair,"byte")
       assert.ok(delta < -5000)
     }
     picks++
   }
 }
}
assert.equal(hits.size,216)
assert.equal(failures,12)
assert.equal(picks,216)
assert.equal(lab.normalize({pin:400,pair:"injected"}).pin,0)
console.log({picks,distinctCurves:hits.size,failureComparisons:failures})

const cells=globalThis.SV_CELLS
assert.equal(cells.physical,false)
assert.equal(cells.decision,"HOLD")
assert.equal(cells.unit,"fs")
assert.equal(Object.keys(cells.cases).length,10)
assert.equal(lab.normalize({cell:"bad",mode:"bad"}).cell,"clamp-byte")
assert.equal(lab.normalize({cell:"__proto__",mode:"constructor"}).mode,"short")
const local="characterization/transient/preload_exchange/side_input/receiver/"
const pin=JSON.parse(fs.readFileSync(local+"timing.json"))
assert.equal(createHash("sha256").update(fs.readFileSync(local+"effects.json")).digest("hex"),cells.results)
assert.equal(cells.source,pin.receipt.pin.commit)
assert.equal(createHash("sha256").update(fs.readFileSync("docs/bit-lab/cell-data.js")).digest("hex"),"92c7bc1abee408aa37c532154e9f9845dd2b449d70ab548ab08ed9d3fb062512")
const used=new Set()
let shown=0
for (const cell of Object.keys(cells.cases)) {
  for (const mode of ["original","ramp","short","long"]) {
    const v=lab.normalize({page:"gate",cell,mode})
    const {pair,keys,curves,delta}=lab.gate(v)
    assert.equal(v.page,"gate")
    assert.equal(keys.length,2)
    assert.ok(Math.abs(curves[0].delay-curves[1].delay-delta)<=1)
    assert.equal(keys[0][1]===keys[1][1],mode==="short"||mode==="long")
    const csv=lab.csv(v)
    assert.equal(csv.length,181)
    assert.equal(new Set(csv.map(row=>row.length)).size,1)
    assert.ok(csv.slice(1).every(r=>r[0]==="isolated_nor"&&r.at(-1)===cells.source&&r[1]===cell&&r[2]===pair.corner))
    for (const [i,r] of curves.entries()) {
      const tag="shape-"+cell+"-"+keys[i]+"-half"
      const known=pin.observations[tag]
      assert.equal(r.delay,known.delay_fs)
      assert.deepEqual(r.bracket,known.delay_interval_fs)
      assert.equal(known.slew_fs,pair.slew[Number(keys[i][1])])
      used.add(tag)
      for (const [points,sense,target] of [[r.input,-1,0],[r.output,1,r.delay]]) {
        const crossings=[]
        const mid=cells.scale/2
        for (let j=1;j<points.length;j++){
          const [a,u]=points[j-1],[b,w]=points[j]
          assert.ok(a<b)
          if((u-mid)*sense<0&&(w-mid)*sense>=0)crossings.push(a+(mid-u)*(b-a)/(w-u))
        }
        assert.equal(crossings.length,1)
        assert.ok(Math.abs(crossings[0]-target)<50,tag+" display crossing")
      }
    }
    shown++
  }
}
assert.equal(shown,40)
assert.equal(used.size,60)
console.log({receiverComparisons:shown,receiverRuns:used.size})
