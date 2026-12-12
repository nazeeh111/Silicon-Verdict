/* Drill down into the frozen exercise evidence. All values are generated locally. */
"use strict";
(() => {
 const $ = id => document.getElementById(id);
 const data = window.SV_EXERCISE;
 const layouts = {
  counter_two:"2 tiles · Johnson · delay",dual:"2 tiles · Johnson + select · area",
  reference:"2 tiles · Original · delay",plain:"2 tiles · Binary · area",
  ring:"2 tiles · Johnson · area",phase_two:"2 tiles · Binary + select · area",
  phase_four_area:"4 tiles · Binary + select · area",phase_four:"4 tiles · Binary + select · delay"
 };
 const strategies=["Direct","Skew","Select","Select","Skew","Direct",
                    "Direct","Select","Split","Split","Select","Direct"];
 const armNames={add_draw:"adder, Skew",add_search:"adder, Select",fir_draw:"filter, Select",fir_search:"filter, Split"};
 for(const [key,name] of Object.entries(layouts)) $("layout").add(new Option(name,key));
 const methods=["common","single","free"];
 const corners=["tt","ff","ss"];
 let layout,corner,method,index;
 const view=()=>data[layout].views[corner];
 const active=r=>method==="common" ? r[6]>0 : method==="single" ? r[7]>0 : r[10]===3;
 const label=i=> (i<48?"Add":"FIR")+" · "+strategies[Math.floor(i/8)];
 const lane=i=>Math.floor(i/8)+2;
 const head=i=>"Lane "+lane(i)+" · Bit "+(i%8);
 const hex=str=>str.toUpperCase().match(/../g).join(" ");
 function selectFromURL(){
  const [a,b,c,d]=location.hash.slice(1).split("/");
  layout=Object.hasOwn(layouts,a)?a:"counter_two";
  corner=corners.includes(b)?b:"tt";
  method=methods.includes(c)?c:"common";
  index=/^\d{1,2}$/.test(d) && Number(d)<96 ? Number(d) : view().findIndex(r=>r[1]);
  $("layout").value=layout; $("corner").value=corner; $("population").value=method;
  render();
 }
 function save(){
  const hash=[layout,corner,method,index].join("/");
  if(location.hash!=="#"+hash) location.replace("#"+hash);
 }
 function details(){
  const r=view()[index], ok=active(r);
  const [fs,limiting,source,edges,q,d,n,one,common,single,sense,requery,added]=r;
  const pair=method==="common"?(common||added):single;
  const all=[
   "No ordered pair produces all the specified data directions at the settled endpoints.",
   "A pair can produce the directions, but at least one other gate input must change.",
   "Other inputs can start and end at the same values. An intermediate change could still occur.",
   "A one-bit transition can exercise this path with stable side inputs."
  ];
  const text= ok ? "Every listed pin changes in the required direction. The gate-level simulation also checked the other inputs before and after launch." :
    sense===3 ? "None of the 383 original pairs reaches this path under the stability rule. Switch to all one-bit changes for a tested example." : all[sense];
  const polarity=[...edges].map(s=>s==="0"?"↑":"↓").join("");
  const description=[...edges].map(s=>s==="0"?"rise":"fall").join(", ");
  $("details").innerHTML=`
   <div class="label">${head(index)}</div>
   <h2>${label(index)}${limiting?" · Limiting":""}</h2>
   <div class="big">${(fs/1e6).toFixed(4)} <span>ns</span></div>
   <div class="small">Reported setup requirement</div>
   <span class="result ${ok?"hit":"miss"}">${ok?"Exercised":"Uncovered"} in this input set</span>
   <p>${text}</p>
   ${pair ? `<div class="probe"><div class="small">Verified operands · A B in hexadecimal</div>
      <div class="stimulus">${hex(pair.slice(0,4))} → ${hex(pair.slice(4))}</div>
      <div class="small">${added?"Supplementary trial · outside the original 383":method==="common"?"First match in the frozen workload":"First matching one-bit example"}</div></div>` : ""}
   <dl>
    <div><dt>Launch input</dt><dd>${source<8?"A":"B"} [${source%8}]</dd></div>
    <div><dt>Frozen matches</dt><dd>${n} / 383</dd></div>
    <div><dt>One-bit matches</dt><dd>${one.toLocaleString("en-US")} / 65,536</dd></div>
    <div><dt>Launch pin</dt><dd><code>${q}</code></dd></div>
    <div><dt>Capture pin</dt><dd><code>${d}</code></dd></div>
   </dl>
   <div class="small">Data wires from launch to capture</div>
   <div class="arrows" aria-label="${description}">${polarity}</div>
   <div class="small">↑ Rising · ↓ Falling</div>
   ${requery==="same"?"":'<p>A second timing query selected a different sequence. The original path is shown here.</p>'}
  `;
 }
 function render(){
  const rows=view(),stats=data[layout];
  $("parent").href="../index.html#layouts/"+layout+"/held/"+corner+"/25";
  $("excluded").hidden=!stats.excluded;
  const limit=rows.filter(r=>r[1]);
  $("fraction").textContent=limit.filter(active).length+" / "+limit.length+" limiting paths";
  const matrix=$("matrix");
  matrix.replaceChildren(); matrix.className="grid";
  const field=(tag,cls,word="")=>{
   const part=document.createElement(tag); part.className=cls; part.textContent=word; matrix.append(part); return part;
  };
  field("span","name","Lane");
  for(let b=7;b>=0;b--) field("span","num",String(b));
  for(let l=0;l<12;l++){
   if(l===6) field("div","break");
   const name=field("span","name"+(Math.floor(index/8)===l?" current":""));
   name.innerHTML=`<b>${String(l+2).padStart(2,"0")}</b><span class="long">${label(l*8)}</span><span class="short">${strategies[l].slice(0,3)}</span>`;
   for(let b=7;b>=0;b--){
    const i=l*8+b,r=rows[i],hit=active(r);
    const el=field("button",(hit?"hit":"miss")+(r[1]?" lim":""),hit?"✓":"–");
    el.type="button"; el.dataset.bit=i;
    el.setAttribute("aria-pressed",String(i===index));
    el.setAttribute("aria-label",head(i)+" · "+label(i)+(r[1]?" · limiting":"")+(hit?" · exercised":" · uncovered"));
    el.tabIndex=i===index?0:-1;
    el.addEventListener("click",()=>pick(i,true));
    el.addEventListener("keydown",ev=>{
      const x={ArrowRight:b?i-1:i,ArrowLeft:b<7?i+1:i,ArrowDown:l<11?i+8:i,ArrowUp:l?i-8:i}[ev.key];
      if(Number.isInteger(x)){ev.preventDefault();pick(x,false);}
    });
   }
  }
  details();
  $("outcome").textContent=stats.excluded?"Excluded by electrical checks":stats.static.length?"No complete comparison passes the path test":"No comparison clears the static screen";
  $("reason").textContent=stats.excluded?"This four-tile design violated the fanout limit. Its paths are retained for diagnosis.":
   stats.static.length ? "The timing-only screen retained "+stats.static.length+" of four comparisons ("+stats.static.map(s=>armNames[s]).join(" and ")+"). Each lacks at least one exercised limiting path when both copies and all three corners are required, even allowing every operand pair.":
   "The copies, corners and control margins already fail to support a common ranking. A path witness cannot repair those limits.";
 }
 function pick(i,scroll){
  index=i;
  render();
  const b=document.querySelector('[data-bit="'+i+'"]');
  b.focus({preventScroll:true});
  if(scroll && matchMedia("(max-width:880px)").matches) $("details").scrollIntoView({block:"nearest"});
  else b.scrollIntoView({block:"nearest"});
  last=[layout,corner,method,index].join("/"); save();
 }
 let last=location.hash.slice(1);
 window.addEventListener("hashchange",()=>{
   if(location.hash.slice(1)!==last){last=location.hash.slice(1);selectFromURL();}
 });
 for(const id of ["layout","corner","population"]) $(id).addEventListener("change",()=>{
    layout=$("layout").value;corner=$("corner").value;method=$("population").value;
    if(id!=="population") index=view().findIndex((r,i)=>lane(i)===lane(index)&&r[1]);
    render();last=[layout,corner,method,index].join("/");save();
 });
 $("export").addEventListener("click",()=>{
  const names="layout,corner,lane,bit,required_fs,limiting,launch_bit,edge_0rise_1fall,source,destination,common_hits,single_hits,common_hex,single_hex,evidence_level,requery,supplement_hex";
  const csv=[names,...view().map((r,i)=>[layout,corner,lane(i),i%8,...r.map((s,j)=>j===10?["no_direction","direction","settled","stable"][s]:s)].join(","))].join("\n")+"\n";
  const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));
  a.download=layout+"-"+corner+"-paths.csv";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
 });
 selectFromURL();
})();
