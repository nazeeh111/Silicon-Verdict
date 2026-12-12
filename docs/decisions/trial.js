"use strict";
const $ = id => document.getElementById(id);
const alternatives={add_draw:"Skew",add_search:"Select",fir_draw:"Select",fir_search:"Split"};
const names={area:"Development",delay:"Transfer"};
const cornerNames={ff:"Fast",tt:"Typical",ss:"Slow"};
const ps=fs=>(fs/1000).toFixed(3);
const ns=fs=>(fs/1000000).toFixed(3);
const stages=()=>Object.entries(DECISIONS.stages);
const escapeHtml=value=>String(value).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
let selected="add_draw",corner="tt",radius=25,lane=0;

function read(){
 const parts=location.hash.slice(1).split("/");
 selected=Object.hasOwn(alternatives,parts[0])?parts[0]:"add_draw";
 corner=Object.hasOwn(cornerNames,parts[1])?parts[1]:"tt";
 radius=/^\d{1,3}$/.test(parts[2])&&+parts[2]<=200?+parts[2]:25;
 lane=/^[0-3]$/.test(parts[3])?+parts[3]:0;
 $("delivered").value=/^\d{1,2}$/.test(parts[4])&&+parts[4]<=80?+parts[4]:10;
 $("anchor").value=/^\d{1,2}$/.test(parts[5])&&+parts[5]<=50?+parts[5]:10;
}
function remember(){
 const hash="#"+[selected,corner,radius,lane,$("delivered").value,$("anchor").value].join("/");
 if(location.hash!==hash)history.replaceState(null,"",hash);
}
function word(x){return x.toString(2).padStart(8,"0");}
function bits(name,a,b,target){
 const octet=v=>`<div class="octet" aria-label="Binary ${word(v)}">${word(v).split("").map((x,i)=>{
    const bit=7-i,cls=bit===target?"target":(a^b)&(1<<bit)?"changed":"";
    return `<span class="${cls}" title="Bit ${bit}">${x}</span>`;
 }).join("")}</div>`;
 return `<div><div class="bitrow"><span>${name}</span><b>${a} → ${b}</b></div>${octet(a)}${octet(b)}</div>`;
}
function inspectStimulus(arm){
 const [a,b,c,d]=arm.stimulus, fir=selected.startsWith("fir");
 const f=(u,v)=>fir?(3*u+5*v)&255:(u+v)&255;
 const winner=arm.predicted_faster==="direct"?"Direct":alternatives[selected];
 $("bits").innerHTML=`<div class="bits">${bits("Input A",a,c,0)}${bits("Result",f(a,b),f(c,d),arm.target_bit)}</div>`;
 $("meaning").textContent=`B stays at ${b}. ${fir?"3A + 5B":"A + B"} wraps at 256. Dark blue marks the toggled input and result bit ${arm.target_bit}, counting from zero on the right.`;
 $("forecast").innerHTML=`<strong>${winner} needs less lead</strong>Frozen prediction · ${arm.exact_classes} path classes evaluated on the development layout.`;
}
function stageRows(arm){
 const available=stages().filter(([,d])=>d.arms[selected]);
 if(!available.length){$("comparisons").textContent="No common stimulus.";return;}
 const values=available.flatMap(([,s])=>[...s.arms[selected].t[corner],s.control[corner]]);
 const pad=Math.max(160000,radius*1000+60000);
 const lo=Math.min(...values)-pad,hi=Math.max(...values)+pad;
 const pos=x=>100*(x-lo)/(hi-lo);
 const marker=(x,k)=>`<span class="interval ${k}" style="left:${pos(x-radius*1000)}%;width:${pos(x+radius*1000)-pos(x-radius*1000)}%"></span><span class="point ${k}" style="left:${pos(x)}%"></span>`;
 $("comparisons").innerHTML=stages().map(([id,d])=>{
  const choice=d.arms[selected];
  if(!choice)return `<p class="stage">${names[id]} · No joint path certificate</p>`;
  const t=choice.t[corner],ctl=d.control[corner];
  return `<section class="stage" data-stage="${id}"><div class="line"><h3>${names[id]} <small>· ${d.mapping}</small></h3><small>Control ${ns(ctl)} ns</small></div>`+
    [0,1].map(k=>{
     const x=t[k],y=t[k+2],u=arm.lanes[k],v=arm.lanes[k+2];
     return `<div class="match" aria-label="Lane ${u} Direct ${ps(x)} ps, lane ${v} ${alternatives[selected]} ${ps(y)} ps"><span>${u} vs ${v}</span>
      <div class="track" aria-hidden="true"><i class="ceiling" style="left:${pos(ctl)}%"></i><i class="bar" style="left:${pos(Math.min(x,y))}%;width:${Math.abs(pos(y)-pos(x))}%"></i>${marker(x,"direct")}${marker(y,"other")}</div>
      <div class="numbers"><span>${ns(x)}</span><b>${ns(y)}</b></div></div>`;
    }).join("")+`</section>`;
 }).join("")+`<div class="scale"><span>${ns(lo)}</span><span>${ns(hi)}</span></div>`;
}
function ordering(row,arm,threshold){
 const sign=arm.predicted_faster==="direct"?1:-1;
 const gaps=Object.values(row.t).flatMap(t=>[sign*(t[2]-t[0]),sign*(t[3]-t[1])]);
 if(Math.min(...gaps)!==row.pair)throw Error("Inconsistent direction in the archived pair margins");
 if(gaps.every(x=>x<0))return "Order reversed";
 if(Object.values(row.t).every(t=>(t[2]-t[0])*(t[3]-t[1])<0))return "Copies disagree";
 if(gaps.some(x=>x<0)&&gaps.some(x=>x>0))return "Order varies";
 if(row.pair<=threshold)return "Gap too small";
 if(row.floor<=threshold)return "Control limit";
 return "Clears screen";
}
function verdicts(){
 drawGrid(corner,radius);
 const threshold=radius*2000;
 const n=Object.keys(DECISIONS.arms).length;
 const count=(stage,metric)=>Object.values(stage.arms).filter(row=>row&&row[metric]>threshold).length;
 $("summary").innerHTML=stages().map(([id,d])=>`<span><strong>${count(d,"score")} of ${n}</strong> ${id==="area"?"pass on the development layout":"transfer to the second layout"} <small>· SDF ${count(d,"sdf")} of ${n}</small></span>`).join("");
 $("test").textContent=`Required gap > ${radius*2} ps`;
 const number=(n,label)=>`<div><small>${label}</small>${ps(n)} ps</div>`;
 $("verdicts").innerHTML=["area","delay"].map(id=>{
    const stage=DECISIONS.stages[id];
    if(!stage)return '<p class="caption">Transfer results pending. The four predicted orderings are locked.</p>';
    const row=stage.arms[selected];
    if(!row)return `<p class="caption">${stage.mapping} · No joint path certificate for this stimulus. The unresolved comparison stays in the denominator.</p>`;
    const pass=row.score>threshold;
    const result=ordering(row,DECISIONS.arms[selected],threshold);
    const veto=row.floor<=threshold&&result!=="Control limit"?"<small>Control also fails</small>":"";
    return `<div class="verdict"><strong class="${pass?"good":"warn"}">${result}${veto}</strong><div><small>${names[id]}</small><a href="${stage.run}">${stage.mapping} ↗</a></div>${number(row.pair,"Minimum pair gap")}${number(row.floor,"Control margin")}${number(row.sdf,"SDF margin")}</div>`;
 }).join("");
}
function showRoute(){
 $("trace").innerHTML=stages().map(([,d])=>{
  if(!d.arms[selected])return "";
  const edges=d.arms[selected].chains[lane];
  return `<div class="trace"><h3>${d.mapping} <span class="small">· ${edges.length} nets</span></h3><div class="rail">${edges.map(([a,b,reverse])=>`<span class="${reverse?"fall":"rise"}">${escapeHtml(a)} <b aria-label="${reverse?"falling":"rising"}">${reverse?"↓":"↑"}</b> ${escapeHtml(b)}</span>`).join("")}</div></div>`;
 }).join("");
}
function render(){
 const arm=DECISIONS.arms[selected];
 $("arm").value=selected;
 $("alt").textContent=alternatives[selected];
 $("corner").value=corner;
 $("radius").value=radius;
 $("value").textContent=`±${radius} ps`;
 $("lane").innerHTML=arm.lanes.map((k,i)=>`<option value="${i}">${k} · ${i<2?"Direct":alternatives[selected]}</option>`).join("");
 $("lane").value=lane;
 inspectStimulus(arm);stageRows(arm);verdicts();showRoute();remember();
}
function download(){
 const rows=[["stage","mapping","arm","output_bit","a0","b0","a1","b1","corner","lane","role","lead_fs","control_fs","predicted_shorter","minimum_margin_fs","sdf_margin_fs","radius_ps","qualified","gds_sha256"]];
 for(const [id,d] of stages())for(const [key,a] of Object.entries(DECISIONS.arms)){
  const item=d.arms[key];
  for(const c of ["ff","tt","ss"])a.lanes.forEach((n,i)=>rows.push([id,d.mapping,key,a.target_bit,...a.stimulus,c,n,i<2?"direct":alternatives[key],
    item?item.t[c][i]:"",d.control[c],a.predicted_faster,item?.score??"",item?.sdf??"",radius,item?item.score>radius*2000:"unresolved",d.gds]));
 }
 const url=URL.createObjectURL(new Blob([rows.map(v=>v.join(",")).join("\n")+"\n"],{type:"text/csv"}));
 const link=document.createElement("a");
 link.href=url;link.download="silicon-verdict-one-bit.csv";link.click();
 setTimeout(()=>URL.revokeObjectURL(url),1000);
}
$("arm").onchange=e=>{selected=e.target.value;lane=0;render()};
$("corner").onchange=e=>{corner=e.target.value;render()};
$("lane").onchange=e=>{lane=+e.target.value;showRoute();remember()};
$("radius").oninput=e=>{
 radius=+e.target.value;
 $("value").textContent=`±${radius} ps`;
 stageRows(DECISIONS.arms[selected]);verdicts();remember();
};
$("delivered").oninput=$("anchor").oninput=()=>{drawGrid(corner,radius);remember()};
$("export").onclick=download;
addEventListener("hashchange",()=>{read();render()});
read();render();
