/* Durations are integer half-fs. Only the final display uses floating point. */
"use strict";
(function(){
 const budgets = {integer17:17, fixed15:15, integer25:25, both25:25};
 const labels = ["Active","Stored"], views = ["Fast","Typical","Slow"];
 const reference = [
  ["executed/ff",2708749,2600872,2783828,214938],
  ["executed/tt",4071134,3899964,4181302,580154],
  ["executed/ss",6475175,6218592,6634582,1228946],
  ["stored/ff",2168000,2137062,2208608,214938],
  ["stored/tt",3275000,3226554,3350284,580154],
  ["stored/ss",5197000,5100564,5336832,1228946]
 ];
 function valid(data){
  return data?.physical===false && data.decision==="HOLD" && data.evidence==="sampling_assumptions_only" &&
   data.rate_limit===401 && Object.keys(data.counts||{}).length===24 &&
   data.point==="8f6c7c78523a41fa42c0351d9f420a13c560cd3d1047185d8a6eb39270bdc1db" &&
   data.band==="5ca4353e54455fa641425436dd061e4768cab88679dd9953157e078731881af4" &&
   data.digital==="38866da2292dafaa315cf904b31bb168985da614defb81429994930b7771d2e9" &&
   JSON.stringify(data.inputs)===JSON.stringify(reference) &&
   Object.keys(budgets).every(p=>[0,1,2].every(w=>[0,50].every(e=>
    /^[0-6]{401}$/.test(data.counts[p+"/"+w+"/"+e]))));
 }
 // For each endpoint compare the limiting one-sided value with the band end.
 // The pair [numerator, denominator] is the exact required radius in half-fs.
 function required(period,rate,uncertain,ppm){
  const unit=2000000000000n, low=BigInt(rate*(1e6-ppm)), high=BigInt(rate*(1e6+ppm));
  const p=BigInt(period), c=BigInt(1+uncertain), a=p-4000n, b=p+4000n;
  const i=a*low/unit, j=(b*low+unit-1n)/unit;
  const candidates=[];
  if(i<=c) candidates.push([(p+6000n)*low-(i-c)*unit,low]);
  else if((i+1n)*unit<=a*high) candidates.push([(p+6000n)*(i+1n)-(i-c)*a,i+1n]);
  else candidates.push([(p+6000n)*high-(i-c)*unit,high]);
  candidates.push([(j+c)*unit-(p-6000n)*low,low]);
  if(j*unit<b*high) candidates.push([(j+c+1n)*b-(p-6000n)*j,j]);
  return candidates.reduce((x,y)=>x[0]*y[1]>=y[0]*x[1]?x:y);
 }
 function compare(a,b){return a[0]*b[1]<b[0]*a[1];}
 function ceilPS(v){return Number((v[0]+2n*v[1]-1n)/(2n*v[1]))/1000;}
 function compute(data,policy,w,ppm,rate){
  if(!Object.hasOwn(budgets,policy)||![0,1,2].includes(w)||![0,50].includes(ppm)||
    !Number.isSafeInteger(rate)||rate<1||rate>401)throw Error("unavailable scenario");
  const limit=budgets[policy]*2000, adjustable=policy.startsWith("integer");
  const rows=data.inputs.map(([key,old,lo,hi,hold])=>{
   const choices=[];
   if(hold>limit && adjustable){
    for(let p=(Math.floor((lo+limit)/2000)+1)*2000;p<hi-limit;p+=2000)choices.push(p);
    choices.sort((a,b)=>Math.abs(a-old)-Math.abs(b-old)||a-b);
   }else if(Math.min(old-lo,hi-old,hold)>limit)choices.push(old);
   let nearest=null;
   for(const p of choices){
    const cost=required(p,rate,w,ppm);
    const result={key,ps:p/2000,needed:ceilPS(cost),pass:cost[0]<=BigInt(limit)*cost[1],cost};
    if(result.pass)return result;
    if(!nearest||compare(cost,nearest.cost))nearest=result;
   }
   return nearest||{key,ps:null,needed:null,pass:false};
  });
  const path=policy+"/"+w+"/"+ppm, profile=data.counts[path];
  const n=rows.filter(row=>row.pass).length, first=1+profile.indexOf("6");
  const last=profile.endsWith("6") ? profile.replace(/6+$/,"").length+1 : 0;
  if(n!==Number(profile[rate-1]))throw Error("different timing or sampling inputs");
  return {rows,n,first,last,profile};
 }
 if(typeof module!=="undefined")module.exports={valid,compute,required};
 if(typeof document==="undefined")return;
 const data=window.svRateScreen;
 if(!valid(data))return;
 const get=id=>document.getElementById(id);
 const set=(id,value)=>{get(id).textContent=value;};
 const rate=get("rate");
 let path="";
 function chart(s){
  const parts=["",""];
  for(let i=0;i<s.length;i++){
   const height=Number(s[i]);
   if(height)parts[Number(height===6)]+="M"+i+" 6v-"+height+"h1v"+height+"Z";
  }
  get("partial").setAttribute("d",parts[0]);get("six").setAttribute("d",parts[1]);
 }
 const presets=Array.from(document.querySelectorAll("button[data-rate]"));
 function show(){
  const policy=get("policy").value, w=Number(get("widths").value),ppm=Number(get("band").value),v=rate.valueAsNumber;
  const state=compute(data,policy,w,ppm,v);
  if(path!==state.profile){path=state.profile;chart(path);}
  get("cursor").style.left=(100*(v-0.5)/401)+"%";
  set("count",state.n+" / 6");get("count").className="figure "+(state.n===6?"yes":"");
  set("number",v+" GSa/s");rate.setAttribute("aria-valuetext",v+" gigasamples per second, "+state.n+" of six");
  for(const element of presets)element.setAttribute("aria-pressed",String(v===Number(element.dataset.rate)));
  for(const [id,field,bound] of [["first","initial",state.first],["stable","last",state.last]]){
   get(id).disabled=!bound;get(id).value=bound;set(field,bound?bound+" GSa/s":"No solution");
  }
  const missing=state.rows.filter(q=>q.ps===null).length;
  const total=budgets[policy];
  const adjustable=policy.startsWith("integer");
  set("description",state.first ?
    "Blue bars show partial coverage. Green reaches six. Each column is one integer rate. The darker line marks your selection." :
    "The circuit limits rule out "+(missing===1?"one test":"two tests")+" before sampling. No rate can bring this selection to six.");
  set("rule",(adjustable ? "Try whole-ps periods closest to each original. " :
    "Keep the six original periods, including fractional values. ")+"Allow up to ±"+total+" ps per reading.");
  const table=get("rows");table.replaceChildren();
  for(const [i,row] of state.rows.entries()){
   const tr=document.createElement("tr");
   const entries=[labels[Math.floor(i/3)],views[i%3],row.ps??"—",row.needed??"—",
      row.pass?"Fits":row.ps===null?"Timing":"Scope"];
   entries.forEach((text,j)=>{
    const cell=document.createElement(j===0?"th":"td");
    if(j===0)cell.scope="row";
    cell.textContent=text;tr.append(cell);
   });
   tr.lastChild.className=row.pass?"yes":"no";table.append(tr);
  }
  let note;
  if(v===125 && policy==="integer17" && w===0){
   note=ppm ? "Stored at Fast loses its last setting. At exactly 125 GSa/s, 1086 ps fits. Even a small rate change can raise the required allowance to 21 ps." :
     "Stored at Fast fits exactly at the 17 ps limit. Choose ±50 parts per million to test whether that decision survives.";
  }else if(state.n===6){
   note=adjustable?"Each case has a candidate at this rate. The six periods are separate requests. Each needs its own calibrated measurement." :
    "The modeled reader could verify all six reference periods. The campaign interface can only request whole picoseconds.";
  }else if(missing){
   note="Timing means the requested clock has no candidate within both builds. A different digitizer alone cannot fix that.";
  }else if(v===16){
   note="At 16 GSa/s, samples are 62.5 ps apart. Even two clear crossings need at least that much timing allowance.";
  }else{
   note="Scope means the measurement bracket can extend outside the allowance. For each failed case the table shows the period requiring the least allowance.";
  }
  set("message",note);
 }
 function update(){
  try{show();get("experiment").hidden=false;get("fallback").hidden=true;}
  catch(e){get("fallback").hidden=false;get("experiment").hidden=true;throw e;}
 }
 function move(n){rate.value=String(n);update();}
 rate.addEventListener("input",update);
 for(const id of ["widths","band","policy"])get(id).addEventListener("change",update);
 for(const preset of presets)preset.addEventListener("click",()=>move(preset.dataset.rate));
 for(const key of ["first","stable"])get(key).addEventListener("click",()=>move(get(key).value));
 get("hit").addEventListener("click",event=>{
  const box=get("hit").getBoundingClientRect();
  move(1+Math.floor((event.clientX-box.left)*401/box.width));
 });
 update();
})();
