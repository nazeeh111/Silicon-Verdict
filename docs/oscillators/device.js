"use strict";
const $=id=>document.getElementById(id);
const D=OSCILLATORS,R=D.stages;
const names=["Central","Nearest","Additive","Fitted"];
const id=n=>String(n).padStart(2,"0");
const pct=x=>(100*x).toFixed(4)+"%";
const signed=x=>(x>0?"+":"")+x.toFixed(4);
let rule=3,key="07-09",pos=0,points=[],visible=[],chosen=[],current=null;

function rows(group,omit,minGap){
 const result=[];
 D.devices.forEach((a,i)=>D.devices.slice(i+1).forEach(b=>{
    if(a===omit||b===omit)return;
    const j=D.devices.indexOf(b), pair=id(a)+"-"+id(b);
    for(const [g,v,n,p,f,forecast] of D.settings){
     if(g!==group)continue;
     const left=Number(f[i]),right=Number(f[j]);
     const gap=(left-right)/Math.min(left,right);
     if(minGap&&Math.abs(gap)<=minGap)continue;
     const observed=left>right?a:b;
     const choices=forecast.map(q=>Number(q[i])>=Number(q[j])?a:b);
     const losses=choices.map(k=>Math.max(left,right)/(k===a?left:right)-1);
     result.push({pair,g,v,n,p,left,right,observed,gap,a,b,choices,losses});
    }
 }));
 return result;
}
function score(items,i){
 const n=items.length;
 return {rate:n?items.reduce((s,r)=>s+r.losses[i],0)/n:0,n,
         wrong:items.reduce((s,r)=>s+(r.losses[i]>0),0)};
}
function selected(){
 return [$("group").value,$("omit").value,$("cut").value,R[rule],key,pos].join("/");
}
function save(){history.replaceState(null,"","#"+selected());}
function read(){
 const [group,omit,cut,method,pair,idx]=location.hash.slice(1).split("/");
 for(const [name,v] of Object.entries({group,omit,cut})){
  const select=$(name);
  select.selectedIndex=Math.max(0,Array.from(select.options).findIndex(o=>o.value===v));
 }
 rule=R.includes(method)?R.indexOf(method):3;
 key=pair||"07-09";pos=/^\d{1,4}$/.test(idx)?Number(idx):0;
 render();
}
function render(){
 const drop=Number($("omit").value);
 visible=rows($("group").value,drop,+$("cut").value/1000);
 const scores=R.map((_,i)=>score(visible,i));
 const high=Math.max(...scores.map(r=>r.rate),1e-12);
 $("rules").innerHTML=scores.map((r,k)=>`<button type="button" class="row" data-rule="${k}" aria-pressed="${k===rule}"><span>${names[k]}</span><span>${r.wrong}</span><span><i class="scaleBar"><i style="width:${100*r.rate/high}%"></i></i><b>${r.n?pct(r.rate):"—"}</b></span></button>`).join("");
 for(const b of $("rules").children)b.onclick=()=>{rule=+b.dataset.rule;render();$("rules").children[rule].focus({preventScroll:true});};
 const delta=100*(scores[3].rate-scores[0].rate);
 $("result").innerHTML=visible.length?`<strong>${signed(delta)} pp</strong> Fitted minus central mean regret. ${Math.abs(delta)<1e-11?"The two rules have the same average cost.":delta<0?"The fitted rule has less loss here.":"The central reading has less loss here."}`:"No comparisons pass the filter.";
 const attempted=($("group").value==="biased"?340:14)*(drop?6:10);
 $("coverage").textContent=`${visible.length.toLocaleString("en-US")} of ${attempted.toLocaleString("en-US")} comparisons retained. ${drop?"Four devices remain.":"Five devices share these settings."} Excluding a device removes every pair that uses it.`;
 const groups=new Map();
 for(const item of visible){
   if(!groups.has(item.pair))groups.set(item.pair,[]);
   groups.get(item.pair).push(item);
 }
 const order=[...groups.keys()];
 if(!groups.has(key))key=order.sort((a,b)=>score(groups.get(b),rule).wrong-score(groups.get(a),rule).wrong)[0]||"";
 const peak=Math.max(1,...order.map(k=>score(groups.get(k),rule).wrong));
 $("pairs").innerHTML=order.sort().map(k=>{
   const s=score(groups.get(k),rule);
   return `<button class="pair" data-pair="${k}" aria-pressed="${key===k}"><span>${k.replace("-"," × ")}</span><span><i class="ticks" style="width:${100*s.wrong/peak}%"></i></span><span>${s.wrong} / ${s.n}</span></button>`;
 }).join("");
 for(const b of $("pairs").children)b.onclick=()=>{key=b.dataset.pair;pos=0;render();document.querySelector(`[data-pair="${key}"]`).focus({preventScroll:true});};
 $("policy").textContent=names[rule]+" rule";
 $("pairName").textContent=key?"DUT "+key.replace("-"," vs "):"No retained pairs";
 $("index").disabled=!key;
 chosen=(groups.get(key)||[]).sort((a,b)=>a.v-b.v||a.n-b.n||a.p-b.p);
 pos=Math.max(0,Math.min(pos,chosen.length-1));
 $("index").max=Math.max(0,chosen.length-1);
 $("index").value=pos;
 plot();
}
function plot(){
 if(!chosen.length){
  $("chart").replaceChildren();$("readout").textContent="Change the gap filter."; $("position").textContent=""; save();return;
 }
 const w=Math.max(255,Math.floor($("chart").clientWidth)),h=w<400?203:244;
 const left=w<400?49:56,right=w-17,bottom=h-32,mid=(bottom+12)/2;
 const max=Math.max(...chosen.map(r=>Math.abs(100*r.gap)),0.001)*1.08;
 const axes=Array.from({length:5},(_,i)=>{
   const y=12+(bottom-12)*i/4, val=max-i*max/2;
   return `<line x1="${left}" x2="${right}" y1="${y}" y2="${y}" class="${i===2?"baseline":"axis"}"/><text x="${left-6}" y="${y+4}" text-anchor="end">${val.toFixed(max<1?2:1)}%</text>`;
 }).join("");
 const xScale=v=>left+(right-left)*((v-71.5)/17);
 const labels=[72,76,80,84,88].map(v=>`<text x="${xScale(v)}" y="${h-10}" text-anchor="middle">${(v/100).toFixed(2)}</text>`).join("");
 points=chosen.map(r=>[xScale(r.v),mid-100*r.gap/max*(mid-12)]);
 const dots=points.map(([x,y],i)=>chosen[i].losses[rule]>0?
   `<path class="point-wrong" d="M ${x} ${y-4} l 4 4 -4 4 -4 -4 Z"/>`:
   `<circle class="point-ok" cx="${x}" cy="${y}" r="3"/>`).join("");
 $("chart").innerHTML=`<svg role="img" aria-label="Frequency gap by supply setting for ${key}" viewBox="0 0 ${w} ${h}">${axes}${labels}${dots}<circle class="focus" r="7" id="highlight"/></svg>`;
 $("chart").firstElementChild.onclick=e=>{
  const box=e.currentTarget.getBoundingClientRect(),x=(e.clientX-box.left)*w/box.width,y=(e.clientY-box.top)*h/box.height;
  const distances=points.map(q=>(q[0]-x)**2+(q[1]-y)**2);
  pos=distances.indexOf(Math.min(...distances));$("index").value=pos;readout();
 };
 readout();
}
function readout(){
 current=chosen[pos];
 $("position").textContent=`${pos+1} of ${chosen.length}`;
 const [x,y]=points[pos];
 $("highlight").setAttribute("cx",x);$("highlight").setAttribute("cy",y);
 const {v,n,p,choices,losses,observed,gap}=current;
 $("readout").innerHTML=`<small>Supply ${v/100} · VBBN ${n/100} · VBBP ${p/100}</small><b>${names[rule]} chose ${id(choices[rule])}. DUT ${id(observed)} was faster.</b><br>Frequency gap ${signed(gap*100)}% · Excess period ${pct(losses[rule])}`;
 save();
}
function download(){
 const output=[["evidence","group","vdd","vbbn","vbbp","dut_i","dut_j","record_i","record_j","observed_faster","rule","choice","period_regret_fraction"]];
 for(const r of visible)output.push([D.evidence,r.g,r.v/100,r.n/100,r.p/100,r.a,r.b,r.left,r.right,r.observed,R[rule],r.choices[rule],r.losses[rule].toFixed(15)]);
 const url=URL.createObjectURL(new Blob([output.map(r=>r.join(",")).join("\n")+"\n"],{type:"text/csv"}));
 const link=document.createElement("a");link.href=url;link.download="external-darus-"+R[rule]+".csv";link.click();
 setTimeout(()=>URL.revokeObjectURL(url),1000);
}
for(const id of ["group","omit","cut"])$(id).onchange=()=>{pos=0;render()};
$("index").oninput=()=>{pos=+$("index").value;readout()};
$("export").onclick=download;
addEventListener("resize",plot);
addEventListener("hashchange",read);
read();
