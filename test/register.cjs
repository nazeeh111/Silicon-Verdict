const {readFileSync}=require("node:fs");
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const body=readFileSync("docs/register/samples.js","utf8");
const prefix="window.SV_REGISTER=";
assert.ok(body.startsWith(prefix)&&body.endsWith(";\n"));
const data=JSON.parse(body.slice(prefix.length,-2));
const rows=readFileSync("docs/register/crossings.csv","utf8").trim().split("\n").slice(1);
assert.equal(data.scope,"reduced_circuit_simulation");
assert.equal(data.physical,false);
assert.equal(Object.keys(data.records).length,30);
assert.equal(rows.length,120);
const totals={arrival:[0,0],guarded:[0,0],all_new:[0,0]};
let split=0;
const seen=new Set();
const hit=v=>Number(v)%1===0;
for(const [id,x] of Object.entries(data.records)){
  assert.equal([x.arm,x.corner,x.condition].join("/"),id);
  assert.equal(x.lanes.length,4);
  assert.ok(/^[0-9a-f]{40}$/.test(x.source));
  assert.equal(x.supply_mv,{ff:1320,tt:1200,ss:1080}[x.corner]);
  const bits=x.lanes.map(v=>v.bit);
  if(x.condition==="center"){
    if(bits[0]!==bits[1]||bits[2]!==bits[3])split++;
    for(const [rule,key] of Object.entries(totals)){
      const n=x.predictions[rule].filter((b,i)=>b===bits[i]).length;
      key[0]+=Number(n===4);
      key[1]+=n;
    }
    assert.deepEqual(bits,data.records[id.replace("center","fine")].lanes.map(q=>q.bit));
  }
  for(const z of x.lanes){
    const row=[x.arm,x.corner,x.condition,z.lane,x.period_ps,z.capture_fs,z.D_fs,z.bit,x.old,x.new,x.run,x.source].join(",");
    assert.ok(rows.includes(row) && !seen.has(row));
    seen.add(row);
    const pts=z.points;
    assert.ok(pts.length>260 && pts.every(r=>r.length===4&&r.every(hit)));
    assert.equal(Number(pts.at(-1)[3]>x.supply_mv*5),z.bit);
    let rising=0;
    for(let j=1;j<pts.length;j++){
      const prev=pts[j-1], next=pts[j];
      const dt=next[0]-prev[0];
      assert.ok(dt>=0&&dt<=(x.condition==="fine"?4001:8001));
      if(prev[0]<=0&&next[0]>=0&&next[1]>prev[1]){
        const half=5*x.supply_mv;
        if(prev[1]<=half+1&&next[1]>=half-1)rising++;
      }
    }
    assert.ok(rising>0,id);
  }
}
assert.equal(split,1);
assert.deepEqual(totals,{arrival:[4,22],guarded:[3,19],all_new:[2,17]});
for(const [key,pair] of Object.entries(totals))
  assert.deepEqual(data.scores[key],{cells_of_6:pair[0],bits_of_24:pair[1]});
const html=readFileSync("docs/register/index.html","utf8");
for(const name of ["samples.js","scope.js","scope.css","../research.css"]) {
  const hash=createHash("sha256").update(readFileSync("docs/register/"+name)).digest("hex");
  assert.ok(html.includes(name+"?v="+hash.slice(0,12)),name);
}
console.log("PASS 30 simulated waveforms, 120 lanes, split, CSV and prediction totals.");
module.exports={data};
