// Execute the shipped decision code in Node. All thresholds come from the
// verified calculation in thresholds.csv. This test does not render CSS.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const vm = require("node:vm");
const read = name => fs.readFileSync(path.join(__dirname, name),"utf8");
const html = read("../../../../../docs/wires/index.html");
const csv = read("thresholds.csv");
const records = html.split('id="records">')[1].split("</script>")[0];
const data = JSON.parse(records);
const proof = JSON.parse(read("availability.json"));
const code = html.split("<script>\n")[1].split("</script>")[0];
const core = code.split("// UI bindings")[0];
const calc = vm.runInNewContext(core+"\n({inspect,assess,decimal,compact,parseError,fits,serialize})",{},{timeout:4000});
const plans=calc.inspect(data);
const check = (a,b) => assert.deepEqual(JSON.parse(JSON.stringify(a)),b);
assert.equal(data.csv,crypto.createHash("sha256").update(csv).digest("hex"));
const exportAll=process.argv.includes('--lines');
const ids = [...html.matchAll(/ id="([^"]+)"/g)].map(m=>m[1]);
assert.equal(ids.length,new Set(ids).size);
for(const token of code.matchAll(/(?<!\.)\b(?:get|text)\("([^"]+)"/g))assert(ids.includes(token[1]),token[1]);
assert.doesNotMatch(html,/\b(?:fetch|XMLHttpRequest|sendBeacon|WebSocket|localStorage|sessionStorage|innerHTML|outerHTML|insertAdjacentHTML)\b/);
assert.doesNotMatch(html,/<script\b[^>]*\bsrc=/);
for(const raw of ["-1","1e-3",".","1.0000000000001","2x","NaN","0.1\n"," 2","1000","Infinity",""])assert.equal(calc.parseError(raw),null);
assert.equal(calc.parseError(".01"),10**10);
for(const value of [0,1,10,10**12-1,10**12,999999999999999]){
  assert.equal(calc.parseError(calc.compact(value)),value);
  assert.equal(calc.parseError(calc.decimal(value)),value);
}
const ticks = raw => Number(raw.replace(".",""));
let sets=0,decisions=0;
for(const [id,p] of Object.entries(plans)){
  const named=proof[id];
  check(p.common.map(i=>p.nets[i][0]),named.common);
  check((p.backup?.group||[]).map(i=>p.nets[i][0]),named.pool);
  assert.equal(calc.assess(p,"loss",null,0).keep,named.survivors);
  if(p.backup){
    const weakest=p.a.sets[p.backup.worst];
    assert.equal(calc.decimal(weakest[0]),named.worst_ff);
    assert.equal(calc.assess(p,"reserve",null,weakest[1]-1).keep,p.backup.group.length);
    assert(calc.assess(p,"reserve",null,weakest[1]).keep<p.backup.group.length);
  }
  const saved = csv.trimEnd().split("\n").slice(1).filter(row=>row.startsWith(p.o.code+","));
  const candidates = [...p.a.sets,...p.b.sets];
  assert.equal(saved.length,candidates.length);
  for(let j=0;j<saved.length;j++){
    const [prefix,wires]=saved[j].split('"');
    const cols=prefix.split(",");
    const [lo,hi,keys]=candidates[j];
    assert.equal(ticks(cols[6]),lo);
    assert.equal(ticks(cols[7]),hi);
    check(keys.map(i=>p.nets[i][0]),wires.split(","));
    assert(calc.fits(candidates[j],hi-1));
    assert(!calc.fits(candidates[j],hi));
    sets++;
  }
  for(const view of ["small","extra","loss",...(p.backup?["reserve"]:[])]){
    const base=calc.assess(p,view,null,0);
    for(const selected of base.group){
      const state=calc.assess(p,view,selected,0);
      const value=state.result?.[1]||0;
      if(view==="loss")assert.equal(calc.decimal(state.result?.[0]||0),named.lost[p.nets[selected][0]]);
      for(const e of new Set([0,1,10**10,Math.max(0,value-1),value,value+1,999999999999999])){
        const s=calc.assess(p,view,selected,e);
        const doc=calc.serialize(data,id,s,e);
        if(exportAll)process.stdout.write(JSON.stringify(doc)+'\n');
        assert.equal(doc.error_ff,calc.compact(e));
        assert.equal(doc.strict_sign,e<value);
        assert.equal(doc.measurements,0);
        assert.equal(doc.physical,false);
        assert.equal(doc.decision,"HOLD");
        if(s.outage){
          assert(!s.reads.includes(selected));
          assert.equal(doc.missing,p.nets[selected][0]);
          assert.equal(doc.single_losses.filter(v=>v.strict_sign).length,s.keep);
          for(const loss of doc.single_losses)assert(!loss.reference_set.includes(loss.missing));
        }
        decisions++;
      }
    }
  }
}
assert.equal(sets,167);
assert.throws(()=>calc.inspect({...data,physical:true}));
assert.throws(()=>calc.inspect({...data,decision:"GO"}));
assert.throws(()=>calc.assess(plans.direct112,"reserve",0,0));
assert.throws(()=>calc.assess(plans.direct112,"small",0,-1));
if(!exportAll)console.log("Verified",sets,"CSV limits,",decisions,"decisions and all single-wire removals.");

// A minimal event fixture runs the actual handlers, exports, focus restoration
// and bad-input transitions with no network or files besides the study.
class Element {
  constructor(tag="div",val=""){
    this.tag=tag;this.value=val;this.children=[];this.attrs={};this.dataset={};
    this.style={};this.classList={toggle:()=>{}};this.textContent="";
  }
  append(...c){this.children.push(...c);}
  replaceChildren(...c){this.children=c;}
  setAttribute(k,v){this.attrs[k]=String(v);}
  contains(c){return c===this||this.children.some(n=>n.contains(c));}
  focus(){dom.activeElement=this;}
  add(option){this.append(option);}
  click(){if(!this.disabled)this.onclick?.();}
  remove(){}
}
const el=Object.fromEntries(ids.map(key=>[key,new Element()]));
el.records.textContent=records;
el.quick.children=["0","0.01","0.04"].map(n=>new Element("button",n));
const dom={activeElement:null,getElementById:key=>el[key],createElement:t=>new Element(t),
  createElementNS:(_,t)=>new Element(t),body:new Element("body")};
const location={hash:""};
const events={};
let exported;
const sandbox={
  document:dom,location,history:{replaceState:(_,__,hash)=>{location.hash=hash;}},
  URLSearchParams,Option:Element,Blob,URL:{createObjectURL:b=>{exported=b;return "#download";},revokeObjectURL(){}},
  setTimeout:fn=>fn(),addEventListener:(name,fn)=>{events[name]=fn;}
};
vm.runInNewContext(code,sandbox,{timeout:4000});
assert.equal(el.app.hidden,false,el.problem.textContent);
assert.match(el.headline.textContent,/9 readings/);
assert.match(el.why.textContent,/53\.70/);
el.loss.click();
assert.equal(el.list.children.length,9);
const hit=el.drawing.children.find(e=>e.attrs["data-route"]==="4");
assert(hit);
hit.click();
assert.match(el.picked.textContent,/clknet_3_0_0_clk/);
assert.equal(el.list.children[2].attrs["aria-pressed"],"true");
el.quick.children[0].click();
assert.match(el.headline.textContent,/Only 1/);
el.list.children[2].focus();
el.list.children[2].click();
assert.equal(dom.activeElement,el.list.children[2]);
assert.match(el.picked.textContent,/clknet_3_0_0_clk/);
el.quick.children[1].click();
el.high.click();
assert.equal(el.case.value,"neural108");
assert.equal(el.list.children.length,5);
assert.match(el.headline.textContent,/Any one wire/);
el.save.click();
const prev=exported;
el.error.value="0.0000000000001";
el.error.oninput();
assert(el.save.disabled&&el.result.hidden&&!el.issue.hidden);
el.save.click();
assert.equal(exported,prev);
el.reset.click();
assert(!el.result.hidden&&!el.save.disabled);
el.high.click();
assert.match(el.headline.textContent,/allow zero/);
el.low.click();
assert.match(el.headline.textContent,/establish a decrease/);
location.hash="#model=neural108&view=loss&error=0.01&wire=clknet_5_24__leaf_clk";
events.hashchange();
assert.match(el.why.textContent,/allows zero/);
assert.match(el.headline.textContent,/3 of 4/);
location.hash="#model=constructor&view=reserve&error=broken";
events.hashchange();
assert(el.save.disabled&&el.result.hidden);
el.quick.children[1].click();
for(const choice of el.cases.children){
  choice.click();
  for(const tab of [el.small,el.extra,el.loss,el.reserve]){
    if(tab.hidden)continue;
    tab.click();
    for(let j=0;j<el.list.children.length;j++){
      el.list.children[j].click();
      assert(el.drawing.children.length>2);
      assert.equal(el.list.children.filter(b=>b.attrs["aria-pressed"]==="true").length,1);
    }
  }
}
prev.text().then(raw=>{
  const decision=JSON.parse(raw);
  if(exportAll)process.stdout.write(JSON.stringify(decision)+'\n');
  assert.equal(decision.view,"reserve");
  assert(decision.single_losses.every(row=>row.strict_sign));
  assert.equal(decision.pool.length,5);
  if(!exportAll)console.log("Verified offline controls, precision errors, focus, hash restoration and exported outage records.");
});
