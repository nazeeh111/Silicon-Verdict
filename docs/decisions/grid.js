"use strict";

// Separate renderer from the Python certificate generator. Inputs are integer
// femtoseconds from the conditional timing records. Grid coordinates use ps.
function sweepPlan(corners, radiusPs, errorPs, anchorPs){
 const stage=DECISIONS.stages.area;
 const absolute=anchorPs===null;
 const guard=1000*(radiusPs+errorPs+(absolute?0:anchorPs));
 const h=2*errorPs+1, above=x=>Math.floor(x/1000)+1, below=x=>Math.ceil(x/1000)-1;
 let floor=-Infinity,first=Infinity,last=-Infinity;
 const windows=[];
 for(const c of corners){
  const shift=absolute?0:stage.control[c];
  floor=Math.max(floor,stage.control[c]-shift);
  for(const [key,item] of Object.entries(stage.arms)){
   const t=item.t[c].map(v=>v-shift);
   const off=DECISIONS.arms[key].predicted_faster==="direct"?0:2;
   first=Math.min(first,...t);
   last=Math.max(last,...t);
   for(let i=0;i<2;i++){
    windows.push([above(t[i+off]+guard),below(t[i+2-off]-guard),2]);
   }
  }
 }
 const lo=above(floor+guard), hi=above(last+guard)+h;
 if(lo>below(first-guard))return {reason:"Control conflicts with first failure"};
 windows.push([lo,below(first-guard),1],[hi-h,hi,1]);
 if(windows.some(([l,r,k])=>r-l<(k-1)*h))return {reason:"Too little room between boundaries"};

 // Difference constraints in prefix counts. Edge relaxations alternate between
 // window quotas, suffix monotonicity and the upper limit of one per h sites.
 const n=hi-lo+1;
 const counts=new Int32Array(n+1);
 for(let i=0;i<=n;i++){
  let changed=false;
  function grow(j,v){if(counts[j]<v){counts[j]=v;changed=true;}}
  for(const [a,b,q] of windows)grow(Math.min(b,hi)-lo+1,counts[Math.max(0,a-lo)]+q);
  for(let j=1;j<=n;j++)grow(j,counts[j-1]);
  for(let j=n;j>0;j--)grow(Math.max(0,j-h),counts[j]-1);
  if(counts[0])break;
  if(!changed){
   const grid=[];
   for(let j=1;j<=n;j++)if(counts[j]>counts[j-1])grid.push(lo+j-1);
   if(!windows.every(([a,b,q])=>grid.filter(v=>v>=a&&v<=b).length>=q) ||
      grid.some((x,k)=>k&&x-grid[k-1]<h))throw Error("Invalid lead grid");
   return {grid};
  }
 }
 return {reason:"Incompatible spacing"};
}

function drawGrid(view,radius){
 const e=Number(document.getElementById("delivered").value);
 const a=Number(document.getElementById("anchor").value);
 document.getElementById("deliveredValue").textContent="±"+e+" ps";
 document.getElementById("anchorValue").textContent="±"+a+" ps";
 document.getElementById("modelValue").textContent="±"+radius+" ps";
 const all=["ff","tt","ss"];
 const rows=[
  ["Fixed lead",cornerNames[view]+" only",sweepPlan([view],radius,e,null)],
  ["Fixed lead","All three corners",sweepPlan(all,radius,e,null)],
  ["Relative lead","All three corners",sweepPlan(all,radius,e,a)]
 ];
 document.getElementById("sweeps").innerHTML=rows.map(([name,scope,r])=>{
   const result=r.grid?`<strong class="good">${r.grid.length} levels</strong><small>${8*r.grid.length+18} events with two repeats</small>`:
       `<strong class="warn">No grid</strong><small>${r.reason}</small>`;
   const detail=r.grid?`<div class="grid-points" aria-label="Model levels in picoseconds">${r.grid.map(n=>`<span>${n}</span>`).join("")}</div>`:"";
   return `<div class="sweep"><div><b>${name}</b><small>${scope}</small></div><div>${result}</div>${detail}</div>`;
 }).join("");
}
