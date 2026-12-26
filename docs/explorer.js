// The site reads a generated data bundle. It makes no analytics or API requests.
"use strict";
const D = window.SV;
const hosts={macos:"macOS · arm64",linux:"Linux · x86-64"};
let host="macos";
const byHost={macos:D.groups,linux:JSON.parse(JSON.stringify(D.groups))};
for(const {task,method,field,linux_ps} of D.hosts.period_changes){
 byHost.linux[task][method][field]=linux_ps;
}
const $ = id => document.getElementById(id);
const views = ["rankings","holdout","chip","join","layouts"];
const captions={direct:"Direct",ripple:"Ripple",prefix:"Prefix",select:"Select",skew:"Skew",compress:"Compress",split:"Split"};
const sources={model:"Model proposal",textbook:"Textbook",synthesis:"Synthesis"};
const labels = {ticks:"Unit delay",depth:"Mapped depth",route_ps:"FPGA route",lut:"LUTs",carry:"Carry cells",gates:"Gates"};
const names={add:"Addition",sub:"Subtraction",fir35:"FIR 3, 5",fir57:"FIR 5, 7",fir93:"FIR 9, 3",fir117:"FIR 11, 7",fir1311:"FIR 13, 11",fir197:"FIR 19, 7"};
const repo="https://github.com/nazeeh111/Silicon-Verdict";
const downloadIcon='<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 2v11m-5-5 5 5 5-5M3 13v4h14v-4"/></svg>';
let mode="rankings",task="fir35",ref="direct",alt="split",sort="route_ps",ascending=true;
let lens="depth",filter="all",policy="ridge",compact=window.innerWidth<=650;
const fmt=v=>(Number(v)/1000).toFixed(3);
const pct=v=>(100*v).toFixed(1)+"%";
const sgn=(v,unit)=>v===0?"tie":(v>0?"+":"−")+fmt(Math.abs(v))+unit;
function options(map,selected,disabled){
 return Object.entries(map).map(([id,value])=>`<option value="${id}" ${id===selected?"selected":""} ${id===disabled?"disabled":""}>${value}</option>`).join("");
}
function bind(name,callback){
 $(name).addEventListener("change",event=>{callback(event.target.value);});
}
function renderKeep(name){
 render();
 if($(name)) $(name).focus({preventScroll:true});
}
function go(){
 const hash="#"+[mode,...(mode==="rankings"?[task,ref,alt,lens,filter,host]:[])].join("/");
 history.replaceState(null,"",hash);
}
function restore(){
 const [m,t,a,b,l,f,h]=location.hash.slice(1).split("/");
 if(m==="main")return;
 host=h==="linux"?"linux":"macos";
 mode=views.includes(m)?m:"rankings";
 if(mode==="layouts")readLayoutState([t,a,b,l]);
 if(Object.hasOwn(D.tasks,t))task=t;
 if(D.methods.includes(a)&&D.methods.includes(b)&&a!==b){ref=a;alt=b;}
 if(["ticks","depth"].includes(l))lens=l;
 if(["all","sampled","pilot_sampled","pilot_enriched","distinct_cones","consistent_seeds"].includes(f))filter=f;
 render();
}
function download(records,name){
 if(!records.length)return;
 const keys=Object.keys(records[0]);
 const cell=v=>'"'+String(v??"").replaceAll('"','""')+'"';
 const csv=[keys.join(","),...records.map(r=>keys.map(k=>cell(r[k])).join(","))].join("\n")+"\n";
 const link=document.createElement("a");
 const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));
 link.href=url;link.download=name+".csv";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
const metric=(title,value,note)=>`<div><span>${title}</span><b>${value}</b><small>${note}</small></div>`;
const intro=(heading,desc,extra="")=>`<div class="heading"><div><h1>${heading}</h1><p>${desc}</p></div>${extra}</div>`;
function render(){
 document.querySelectorAll("nav a").forEach(a=>{
  if(a.dataset.tab===mode)a.setAttribute("aria-current","page");
  else a.removeAttribute("aria-current");
 });
 $("breadcrumb").textContent={rankings:"SV1  /  Arithmetic and DSP",holdout:"SV1 – SV4  /  Predictions",chip:"SV1  /  Measurement design",layouts:"IHP  /  Extracted timing",join:"SV Open 01  /  Submissions"}[mode];
 ({rankings,holdout,chip,join,layouts})[mode]();
 document.title="Silicon Verdict · "+$("screen").querySelector("h1").textContent;
}
function ordered(key){
 return D.methods.slice().sort((a,b)=>byHost[host][task][a][key]-byHost[host][task][b][key]);
}
function ranks(){
 const g=byHost[host][task], keys=["ticks","depth","route_ps"];
 const w=compact?350:600, x=compact?[72,170,266]:[112,288,467], start=42, gap=compact?33:36;
 const y=(k,m)=>start+ordered(k).indexOf(m)*gap;
 const color=m=>m===alt?"#185bb5":m===ref?"#17191c":"#bfc5cc";
 const p=compact?28:58;
 const header=keys.map((k,i)=>`<text x="${x[i]}" y="13" text-anchor="middle" class="axis">${compact?["Ticks","Depth","Route · ns"][i]:["Settling · ticks","Depth · gates","Route · ns"][i]}</text><path class="guide" d="M${x[i]} 23V${start+6*gap+16}"/>`).join("");
 const groups=[...D.methods.filter(m=>m!==ref&&m!==alt),ref,alt];
 return `<svg role="img" aria-label="Order of seven circuits across three stages, fastest at the top. Full values in the table." class="chart rank" viewBox="0 0 ${w} ${start+6*gap+25}">${header}${groups.map(m=>{
   let pos=keys.map(k=>y(k,m)),active=m===alt||m===ref;
   let line=`M${x[0]} ${pos[0]} C${x[0]+p} ${pos[0]} ${x[1]-p} ${pos[1]} ${x[1]} ${pos[1]} S${x[2]-p} ${pos[2]} ${x[2]} ${pos[2]}`;
   let style=`stroke="${color(m)}" stroke-width="${active?2.6:1.4}" fill="none"`;
   return `<g data-method="${m}"><title>${captions[m]} · ${g[m].ticks} ticks, ${g[m].depth} gates, ${fmt(g[m].route_ps)} ns</title>
    <path d="${line}" stroke="transparent" stroke-width="14" fill="none"/>
    ${active?`<path d="${line}" stroke="white" stroke-width="6" fill="none"/>`:""}
    <path class="route" d="${line}" ${style}/>
    ${keys.map((k,i)=>{
      const tied=D.methods.filter(n=>g[n][k]===g[m][k]).length>1;
      const value=k==="route_ps"?fmt(g[m][k]):g[m][k];
      return `<rect x="${x[i]-(i===2?28:17)}" y="${pos[i]-10}" rx="4" width="${i===2?56:34}" height="20" fill="${m===alt?"#ebf3ff":"white"}"/>
       <text x="${x[i]}" y="${pos[i]+4}" text-anchor="middle" class="${m===alt?"key":active?"point":"axis"}">${tied?"=":""}${value}</text>`;
    }).join("")}
    <text x="0" y="${pos[0]+4}" class="${m===alt?"key":active?"point":"axis"}">${compact&&m==="compress"?"Comp.":captions[m]}</text>
    <text x="${w-1}" text-anchor="end" y="${pos[2]+4}" class="${m===alt?"key":active?"point":"axis"}">${compact&&m==="compress"?"Comp.":captions[m]}</text>
   </g>`;
 }).join("")}</svg>`;
}
function outcome(a,b,key){
 let delta=a[key]-b[key];
 return delta===0?"Tie":captions[delta<0?a.method:b.method];
}
function pairDetail(){
 const g=byHost[host][task],a=g[ref],b=g[alt],delta=b.route_ps-a.route_ps;
 const first=outcome(a,b,lens), last=outcome(a,b,"route_ps");
 const title=first==="Tie"||last==="Tie"?"Tied at one or both stages":first!==last?"The order reverses":"The order holds";
 const seeds=[11,29,47], ts=seeds.flatMap(s=>[a["seed_"+s+"_ps"],b["seed_"+s+"_ps"]]);
 const lo=Math.min(...ts),hi=Math.max(...ts);
 const pos=v=>lo===hi?50:6+88*(v-lo)/(hi-lo);
 const rows=seeds.map(s=>{
  let v="seed_"+s+"_ps",x=pos(a[v]),y=pos(b[v]);
  return `<div class="range-row" title="${captions[ref]} ${fmt(a[v])} ns · ${captions[alt]} ${fmt(b[v])} ns">
    <span>Seed ${s}</span><div class="track"><i style="left:${Math.min(x,y)}%;width:${Math.abs(x-y)}%"></i><b class="dot" style="left:${x}%"></b><b class="dot alt" style="left:${y}%"></b></div>
    <span style="text-align:right">${sgn(b[v]-a[v],"")}</span></div>`;
 }).join("");
 return `<h2>Compare a pair</h2>
    <div class="selectors"><label>Reference<select id="reference">${options(captions,ref,alt)}</select></label><label>Challenger<select id="challenger">${options(captions,alt,ref)}</select></label></div>
    <div aria-live="polite"><div class="result">${title}</div>
    <p class="subtle">${labels[lens]} · ${first}. FPGA timing · ${last}. ${delta===0?"The median periods match.":captions[alt]+" needs "+fmt(Math.abs(delta))+" ns "+(delta>0?"more":"less")+" per cycle."}</p></div>
    <div class="gap lineup"><strong>Placement seeds</strong><span class="muted small">Δ period · ns</span></div>
    ${rows}<div class="legend"><span class="ref keyline">${captions[ref]}</span><span class="focus keyline">${captions[alt]}</span></div>
    <p class="help">${a.cone_sha256===b.cone_sha256?"The two generic mapped logic fingerprints match.":"Each mark shows one routed estimate. Lower is faster."}</p>`;
}
function table(){
 const rows=Object.values(byHost[host][task]).sort((a,b)=>(ascending?1:-1)*(a[sort]-b[sort]));
 const keys=["ticks","depth","gates","lut","carry","route_ps"];
 return `<table><thead><tr><th>Design</th><th class="text">Strategy</th>${keys.map(k=>`<th ${k===sort?'aria-sort="'+(ascending?"ascending":"descending")+'"':""}><button data-sort="${k}">${k==="route_ps"?"Median · ns":k==="ticks"?"Ticks":k==="depth"?"Depth":labels[k]} ${k===sort?(ascending?"↑":"↓"):""}</button></th>`).join("")}<th>Seed range · ns</th></tr></thead>
 <tbody>${rows.map(r=>{
  const v=[r.seed_11_ps,r.seed_29_ps,r.seed_47_ps];
  return `<tr class="${r.method===alt?"selected":r.method===ref?"reference":""}">
    <td><button data-method="${r.method}" aria-label="Compare ${captions[r.method]}">${captions[r.method]}</button></td><td class="text muted">${sources[r.source]}</td>
    ${keys.map(k=>`<td>${k==="route_ps"?fmt(r[k]):r[k]}</td>`).join("")}<td>${fmt(Math.min(...v))} – ${fmt(Math.max(...v))}</td></tr>`;
 }).join("")}</tbody></table>`;
}
function rankings(){
 const [a,b]=D.tasks[task],symbol=(a===1?"":a)+"a "+(b<0?"− ":"+ ")+(Math.abs(b)===1?"":b)+"b";
 const lensName=labels[lens].toLowerCase();
 const scopeNames={all:"All pairs",sampled:"Random draw",pilot_sampled:"Chip · random",pilot_enriched:"Chip · disagreement",distinct_cones:"Distinct logic",consistent_seeds:"Stable route order"};
 const stat=(host==="macos"?D.summary:D.hosts.linux).by_stratum[filter][lens+"_vs_route_ps"];
 const display=stat.resolved?stat.reversals+" / "+stat.resolved:"—";
 const where=Object.hasOwn(D.draw,task)?"Included on SV1":D.freeze.holdout?.includes(task)||D.freeze.tasks[task]?"Held out for SV1":"Development set";
 $("screen").innerHTML=intro("Circuit rankings","Follow seven equivalent designs from ideal logic to routed FPGA timing.",'<button class="action" id="csv">'+downloadIcon+' Export task</button>')+
 `<div class="controls"><label>Function<select id="task" class="wide">${options(names,task)}</select></label><span class="formula">(${symbol}) mod 256</span><label>Build<select id="host">${options(hosts,host)}</select></label><span class="muted subtle end">${where}</span></div>
 <div class="paired"><section><div class="lineup"><h2>Order by stage</h2><span class="muted small">Faster estimates at the top</span></div>
 ${ranks()}<div class="chart-foot"><span>= equal value · shown in source order</span><span>UP5K · SG48 · 3 seeds</span></div></section>
 <section class="detail">${pairDetail()}</section></div>
 <section class="section"><div class="lineup"><h2>${names[task]} implementations</h2><span class="muted subtle">7 proofs passed · 65,536 inputs each</span></div>
 <div class="scroll" tabindex="0" aria-label="Implementation comparison">${table()}</div>
 <p class="help">Select a design to compare it with the reference. The route column shows the median estimated register period. The seed range is descriptive.</p></section>
 <details class="host-note gap"><summary>Do these rankings reproduce across hosts?</summary>
 <p>The median order of all 168 pairs matched. Nine seed results and three medians changed. For FIR 3, 5 the Split implementation beats Direct by 66 ps at Linux seed 11, though it loses at all three macOS seeds. Use the Build menu to compare records. <a href="${repo}/tree/main/data/linux-x64">Inspect both builds ↗</a></p></details>
 <section class="section"><div class="lineup"><h2>Across the pilot</h2><span class="small muted">8 functions · 56 implementations</span></div>
 <div class="controls"><label>Compare<select id="lens">${options({depth:"Mapped depth",ticks:"Unit delay"},lens)}</select></label><span>with FPGA route</span><label class="end">Sample<select id="filter">${options(scopeNames,filter)}</select></label></div>
 <div class="metricstrip">${metric("Reversals",display,"Strict pairs only") + metric("Ties",stat.ties,"Of "+stat.pairs+" pairs") + metric("All three seeds",stat.stable_reversals,"Reversals with stable sign")}</div>
 <p>${scopeNames[filter]} · ${stat.fraction===null?"No resolved comparisons.":pct(stat.fraction)+" of resolved pairs switch order between "+lensName+" and FPGA routing."} Pairs share designs. The randomly drawn comparisons and the disagreement search answer different questions.</p>
 <details><summary>What does each stage measure?</summary><p>Unit delay counts settling ticks on 346 transitions in a primitive gate simulation. Mapped depth counts the longest path in a generic ABC logic network. The FPGA column uses a registered iCE40 wrapper. None measures a fabricated device.</p></details></section>`;
 for(const [id,setter] of Object.entries({task:v=>task=v,host:v=>host=v,reference:v=>ref=v,challenger:v=>alt=v,lens:v=>lens=v,filter:v=>filter=v})){
   bind(id,v=>{setter(v);go();renderKeep(id);});
 }
 document.querySelectorAll("[data-method]").forEach(el=>el.addEventListener("click",()=>{
  const m=el.dataset.method;if(m===ref)[ref,alt]=[alt,ref];else alt=m;
  go();render();
  if(el.tagName.toLowerCase()==="button")document.querySelector('button[data-method="'+m+'"]').focus({preventScroll:true});
 }));
 document.querySelectorAll("[data-sort]").forEach(el=>el.addEventListener("click",()=>{
   ascending=sort===el.dataset.sort?!ascending:true;sort=el.dataset.sort;render();
   document.querySelector('[data-sort="'+sort+'"]').focus({preventScroll:true});
 }));
 $("csv").onclick=()=>download(Object.values(byHost[host][task]),task+"-sv1"+(host==="macos"?"":"-linux"));
}
function holdout(){
 const rules={direct:"Direct inference",ticks:"Fewest ticks",depth:"Smallest depth",lut:"Fewest LUTs",conventional:"Conventional · depth",ridge:"Residual model",oracle_conventional:"Conventional oracle",oracle_all:"Full oracle"};
 const show=D.losses.filter(r=>r.rule===policy);
 const g=D.summary.average_regret;
 const rows=Object.entries(rules).map(([id,name])=>{
  let r=D.losses.filter(x=>x.rule===id);
  return `<tr class="${id===policy?"selected":""}"><td><button data-policy="${id}">${name}</button></td>${r.map(x=>`<td>${captions[x.choice]}</td><td>${pct(x.regret)}</td>`).join("")}<td><span class="meter" style="width:${Math.round(g[id]*250)}px"></span></td><td>${pct(g[id])}</td></tr>`;
 }).join("");
 $("screen").innerHTML=intro("Held-out decisions","Did the selector pick the shortest routed period on unseen coefficient pairs?",'<button class="action" id="csv">'+downloadIcon+' Export losses</button>')+
 `<div class="metricstrip">${metric("Mean model regret",pct(g.ridge),"Versus each task’s best median") + metric("Direct inference",pct(g.direct),"Mean regret on two tasks")+metric("Prediction freeze","2 tasks","Six training functions")}</div>
 <div class="lineup"><h2>Cost of each choice</h2><span class="small muted">Select any rule to see both decisions</span></div>
 <div class="scroll" tabindex="0"><table><thead><tr><th>Selection rule</th><th>FIR 13, 11</th><th>Regret</th><th>FIR 19, 7</th><th>Regret</th><th></th><th>Mean regret</th></tr></thead><tbody>${rows}</tbody></table></div>
 <p class="help">The oracles use known outcomes. We recorded the other choices locally before routing the two held-out functions and published them later.</p>
 <section class="section"><div class="lineup"><h2>${rules[policy]}</h2><a href="${repo}/blob/main/data/freeze.json">Prediction file ↗</a></div>
 <div class="steps">${show.map(r=>`<div><h3>${names[r.task]} · ${captions[r.choice]}</h3><p class="result ${+r.excess_ps?"focus":""}">${fmt(r.period_ps)} ns</p>
 <p>${+r.excess_ps?fmt(r.excess_ps)+" ns slower than "+captions[r.oracle]:"Tied with the best available period"}. Seed-level regret spans ${pct(r.seed_min_regret)} to ${pct(r.seed_max_regret)}.</p>
 <div class="gap"><a class="action" href="#rankings/${r.task}/direct/${r.choice==="direct"?"skew":r.choice}">Inspect ranking →</a></div></div>`).join("")}</div></section>
 ${D.transfer?transfer():""}
 <section class="section"><div class="lineup"><h2>SV3 · Four ways to implement a filter</h2><a id="sv3" class="action" href="recoding/index.html">Compare 12 filters →</a></div>
 <p>On a third, held-out set of coefficients, a signed-digit expansion reached the best estimated period on eleven tasks, including two ties. The discrepancy model did so on seven. A local language model chose Skew on all twelve and missed every winner. Inspect each selection, its prompts and the effects of changing the routing seed.</p></section>
 <section class="section"><div class="lineup"><h2>SV4 · From FPGA to ASIC</h2><a id="sv4" class="action" href="portability/index.html">Follow the rankings →</a></div>
 <p>On twelve new filters, FPGA and ASIC timing models disagreed on 15 of 72 circuit pairs. The pre-placement ASIC rule picked ten winners. Its learned correction made all the same choices.</p></section>
 <section class="section"><div class="lineup"><h2>How many layouts decide a winner?</h2><a id="mirror" class="action" href="mirror/index.html">Reveal a placement →</a></div>
 <p>Choose among six implementations of each of 51 filters. Try the queries in any order and see when another layout could change the result. For one function, a missing wire in the timing model prevents a decision.</p></section>
 <section class="section"><h2>Interpretation</h2><p>Regret is the chosen period divided by the fastest period, minus one. In the first test, direct synthesis won on both tasks. The residual model learned from FPGA implementation estimates. This small test cannot establish performance on other generators, devices or silicon.</p></section>`;
 $("csv").onclick=()=>download(D.losses,"sv1-holdout");
 document.querySelectorAll("[data-policy]").forEach(el=>el.onclick=()=>{
    policy=el.dataset.policy;holdout();document.querySelector('[data-policy="'+policy+'"]').focus({preventScroll:true});
 });
 if($("sv2csv")){
   $("sv2csv").onclick=()=>download(D.transfer.regret,"sv2-holdout");
   bind("sv2rule",v=>{transferRule=v;transferChart();});
   transferChart();
 }
}
let transferRule="ridge";
const ruleNames={ridge:"Refitted model",guarded:"Guarded rule",frozen_sv1:"Original model",ticks:"Fewest ticks",depth:"Smallest depth",lut:"Fewest LUTs",conventional:"Conventional depth"};
function points(v){
 return (v>0?"+":"")+(100*v).toFixed(2);
}
function transferChart(){
 const {regret,summary}=D.transfer, stats=summary[transferRule];
 const base=regret.filter(r=>r.rule==="direct");
 const compared=regret.filter(r=>r.rule===transferRule).map(r=>{
  const d=base.find(o=>o.task===r.task);
  return {...r,delta:r.regret-d.regret,direct:d.period_ps};
 }).sort((a,b)=>a.delta-b.delta);
 const extent=Math.max(.01,...compared.map(x=>Math.abs(x.delta)));
 $("sv2stats").innerHTML=metric("Difference in mean regret",points(stats.mean_minus_direct)+" pp","Selected rule minus direct")+
 metric("95% paired interval",stats.paired_bootstrap.map(points).join(" to "),"Percentage points · task resampling")+
 metric("Faster than direct",compared.filter(r=>r.delta<0).length+" / 24",compared.filter(r=>!r.delta).length+" identical periods");
 $("sv2rows").innerHTML=compared.map(r=>{
   const pct=46*Math.abs(r.delta)/extent;
   const coefficients=r.task.slice(1).split("x").map(Number);
   return `<tr><td>FIR ${coefficients.join(", ")}</td><td>${captions[r.method]}</td><td>${fmt(r.direct)}</td><td>${fmt(r.period_ps)}</td><td>
    <div class="difference"><i style="left:${r.delta<0?50-pct:50}%;width:${pct}%;background:${r.delta<0?"var(--blue)":"var(--ink)"}"></i></div>
   </td><td>${points(r.delta)}</td></tr>`;
 }).join("");
}
function transfer(){
 const g=D.transfer.summary;
 return `<section class="section"><div class="lineup"><h2>SV2 · 24 new coefficient pairs</h2><button class="action" id="sv2csv">${downloadIcon} Export SV2</button></div>
 <p>We froze the choices publicly, then routed all 168 implementations with three seeds each. The refit uses all eight SV1 tasks. The guarded rule switches only when the predicted advantage exceeds a margin learned on those tasks.</p>
 <div class="scroll gap" tabindex="0" aria-label="SV2 decision summaries"><table><thead><tr><th>Rule</th><th>Switches</th><th>Best choices</th><th>Mean regret</th><th>Worst case</th></tr></thead><tbody>
 ${Object.entries({direct:"Direct",...ruleNames,oracle_conventional:"Conventional oracle",oracle_all:"Full oracle"}).map(([k,label])=>`<tr><td>${label}</td><td>${g[k].switches}</td><td>${g[k].hits} / 24</td><td>${(100*g[k].mean).toFixed(2)}%</td><td>${pct(g[k].worst)}</td></tr>`).join("")}</tbody></table></div>
 <div class="lineup gap"><h3>Which decisions changed the outcome?</h3><label>Rule <select id="sv2rule">${options(ruleNames,transferRule)}</select></label></div>
 <div id="sv2stats" class="metricstrip" aria-live="polite"></div>
 <p>Negative differences favor the selected rule. The interval covers resampled task mixes. For the refit and guarded rule it includes zero, leaving an advantage over direct synthesis uncertain.</p>
 <div class="scroll decision-list gap" tabindex="0" aria-label="All 24 paired decisions"><table>
 <thead><tr><th>Function</th><th>Choice</th><th>Direct · ns</th><th>Chosen · ns</th><th>Faster ← 0 → Slower</th><th>Δ regret · pp</th></tr></thead>
 <tbody id="sv2rows"></tbody></table></div>
 <p class="help"><a href="${repo}/commit/13f456666c75af9ff0484e1eef438f79b3f2d3c5">Public forecast ↗</a> · <a href="${repo}/actions/runs/48938807417">Route run ↗</a> · <a href="${repo}/blob/main/docs/transfer.md">Protocol ↗</a></p>
 </section>`;
}

const hex=x=>Number(x).toString(16).padStart(2,"0").toUpperCase();
function wave(){
 const lines=[["Phase",r=>["Reset","Load A₀","Load B₀","Load A₁","Load B₁","Prime","Prime","Launch","Capture","Read"][r.pre_edge]],
 ["Input",r=>hex(r.ui_in)],["Control",r=>hex(r.uio_in)],["Output",r=>hex(r.uo_out)]];
 return `<div class="scroll" tabindex="0"><table><thead><tr><th>Before edge</th>${D.trace.map(r=>`<th>${+r.pre_edge===9?"Stopped":r.pre_edge}</th>`).join("")}</tr></thead><tbody>${lines.map(([label,m])=>`<tr class="${label==="Output"?"selected":""}"><td>${label}</td>${D.trace.map(r=>`<td class="${label!=="Phase"?"mono":""}">${m(r)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
function chip(){
 $("screen").innerHTML=intro("Test chip","Explore the byte-level oracle for the paired launch and capture experiment.",`<a class="action" href="paths/index.html">Explore routed paths →</a>`)+
 `<div class="metricstrip">${metric("Competing lanes","12","6 designs × 2 copies")+metric("Mapped registers",D.map.cells.sg13cmos5l_dfrbpq_1,"Includes measurement logic")+metric("IHP cell area",Math.round(D.map.lef_area_um2).toLocaleString("en-US")+" µm²","LEF sum before routing")}</div>
 <div class="lineup"><h2>Broadcast trial</h2><span class="muted subtle">Logical addresses · computed values</span></div>
 <div class="fields">${["A₀","B₀","A₁","B₁"].map((l,i)=>`<label>${l}<input id="operand${i}" type="number" min="0" max="255" value="${[126,1,127,1][i]}"></label>`).join("")}
 <button id="previous">Prime</button><button class="primary" id="capture">Capture</button><button id="reverse">Reverse</button></div>
 <p id="event" role="status"></p>
 <div id="lanes" class="lanegrid"></div>
 <p class="help">Values in hex. The launch and capture clocks are followed by stopped-clock readback. Repeated source designs let us test whether the ranking survives a change of location and synthesis context.</p>
 <section class="section"><div class="lineup"><h2>FPGA wrapper simulation · lane 8</h2><button id="trace" class="action">Export trace</button></div>${wave()}
 <p>The trace above is a saved RTL simulation. The first filter value is 0x11 and the captured byte is 0x45. A fixed-clock UART bridge replays the transaction for each lane. There is no board readout in this trace.</p></section>
 <section class="section"><div class="lineup"><h2>New experiments</h2></div>
 <p><a href="feedback/index.html">Inspect two simulated clock pulses in SV5 →</a></p>
 <p><a href="tile/index.html">Compare five one-tile placements →</a> · <a href="charging/index.html">Inspect clock and data charging →</a></p>
 <p class="help">The single-edge test measures a different endpoint from a paired clock. The charging study models the two-tile design. Both still await hardware.</p></section>
 <section class="section"><div class="lineup"><h2>From RTL to a routed layout</h2><a href="#layouts/reference/reg/tt/25">Compare ASIC timing →</a></div>
 <div class="metricstrip">${metric("Setup slack",D.macro.builds[0].setup_slack_ns.toFixed(3)+" ns","20 ns macro constraint")+metric("Hold slack",Math.round(1000*D.macro.builds[0].hold_slack_ns)+" ps","Worst of three library corners")+metric("Rebuilt outputs",D.macro.exact_files+" / "+D.macro.total_files,"Byte-identical files")}</div>
 <p>The other 16 records match after accounting for dates, run metadata and tool runtimes. Magic and the separate KLayout precheck reported no geometry violations. Netgen found a unique macro-level match with standard cells treated as black boxes.</p>
 <p class="gap"><a href="${repo}/tree/main/manufacturing">Archive and limits ↗</a> · <a href="${repo}/blob/main/characterization/results/forecast.json">Engineering forecasts ↗</a></p></section>
 <section class="section"><h2>Evidence limits</h2><p>SV1 has a direct two-edge design and a separate experimental select-to-capture variant. Each has its own timing endpoint. No manufactured device has been measured. A result outside the qualified sweep range stays censored.</p>
 <div class="gap"><a class="action" href="${repo}/tree/main/bench">Measurement guide ↗</a> <a class="action" href="${repo}/blob/main/src/project.v">Read RTL ↗</a></div></section>`;
 let picked=1;
 function sample(){
   let v=Array.from({length:4},(_,i)=>$("operand"+i).valueAsNumber);
   if(!v.every(x=>Number.isInteger(x)&&x>=0&&x<=255)){
    $("event").textContent="Each input must be a whole number from 0 through 255.";$("lanes").replaceChildren();return;
   }
   const [a,b]=v.slice(picked*2);
   $("event").textContent=(picked?"After capture · edge 8":"After prime · edge 6")+" · A = "+a+", B = "+b;
   $("lanes").innerHTML=D.lanes.map((name,k)=>{
     const [type,method]=name.split("_");
     let y=k===0?a:k===1||k===14?(a^b):k<8?(a+b)&255:k<14?(3*a+5*b)&255:picked?8:6;
     return `<div class="lane ${(k===4||k===5||k===10||k===11)?"active":""}"><span>Lane ${k}</span>
      <b>${hex(y)}</b><small>${method?(type==="add"?"Add":"FIR")+" · "+captions[method]:({echo:"Echo",xor:"XOR",counter:"Edges"})[type]}</small></div>`;
   }).join("");
 }
 $("previous").onclick=()=>{picked=0;sample();};
 $("capture").onclick=()=>{picked=1;sample();};
 $("reverse").onclick=()=>{for(let i=0;i<2;i++){let a=$("operand"+i),b=$("operand"+(i+2));[a.value,b.value]=[b.value,a.value];}sample();};
 document.querySelectorAll(".fields input").forEach(el=>el.oninput=sample);
 $("trace").onclick=()=>download(D.trace,"lane8-rtl");
 sample();
}
function join(){
 $("screen").innerHTML=intro("Submit a circuit","SV Open 01 accepts byte-wide arithmetic graphs and forecasts through GitHub.",`<a class="action primary" href="studio/index.html">Build an entry →</a>`)+
 `<div class="steps"><section><h2>Try the example</h2>
 <p>This example implements the two-tap filter as 4(a + b) − (a − b). Download the example and run the validator at the project root.</p>
 <pre>python3 benchmark/entry.py example.json</pre>
 <div class="gap"><button class="action" id="sample">Download example</button> <a href="${repo}/blob/main/benchmark/README.md">View rules ↗</a></div></section>
 <section><h2>Replicate a result</h2><p>Independently reproduce a timing estimate, test the FPGA design on an authorized board or offer a qualified measurement lab. Report a discrepancy even when a run fails.</p>
 <div class="gap"><a class="action" href="${repo}/issues/new?template=replication.yml">Open a replication issue ↗</a></div></section></div>
 <section class="section"><h2>What happens to an entry?</h2><p>Each eligible graph is checked against all 65,536 input pairs. The implementation track adds a formal proof and three FPGA routes. The <a href="https://github.com/nazeeh111/Silicon-Verdict/blob/main/benchmark/vehicle.md">draw rehearsal</a> compiles entries into a paired macro. Physical selection needs a verified layout, capacity and explicit approval.</p>
 <p>The worked example is ineligible for ranking. No hardware slots are reserved. Physical forecasts remain pending until an eligible measurement is available.</p>
 <div class="gap"><a href="${repo}/blob/main/benchmark/standings.csv">View the standings ↗</a> · <a href="${repo}/issues/2">Open round ↗</a> · <a href="${repo}/issues/1">Replication call ↗</a></div></section>`;
 $("sample").onclick=()=>{
  const url=URL.createObjectURL(new Blob([JSON.stringify(D.example,null,2)+"\n"],{type:"application/json"}));
  const a=document.createElement("a");a.href=url;a.download="example.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 };
}
window.addEventListener("hashchange",()=>{restore();if(location.hash!=="#main")window.scrollTo(0,0);});
window.addEventListener("resize",()=>{
 if(compact!==(innerWidth<=650)){compact=innerWidth<=650;if(mode==="rankings")render();}
});
restore();

// The directory is a static list even with scripting disabled. Filtering
// never overwrites a deep link to a task, host, comparator or holdout.
{
 const query=$("catalog-query"),groups=[...$("catalog-list").querySelectorAll("section")];
 const jump=$("catalog-open"),back=$("catalog-return");
 const catalog=document.querySelector(".catalog");
 function updateCatalog(){
  const words=query.value.toLowerCase().trim().split(/\s+/);
  let visible=0,total=0;
  for(const section of groups){
   let count=0;
   for(const link of section.querySelectorAll("a")){
    const text=[section.querySelector("h3").textContent,link.textContent,link.dataset.keywords||"",link.getAttribute("href").split("/")[0]].join(" ").toLowerCase();
    link.hidden=!words.every(word=>text.includes(word));
    if(!link.hidden)count++;
    total++;
   }
   section.hidden=!count;visible+=count;
  }
  $("catalog-count").textContent=!visible?"No matches. Try another term.":visible===total?total+" interactive studies":visible+" of "+total+" studies";
 }
 jump.hidden=query.parentElement.hidden=back.hidden=false;
 jump.addEventListener("click",()=>{
  query.focus({preventScroll:true});catalog.scrollIntoView({block:"start"});
 });
 back.addEventListener("click",()=>{jump.focus({preventScroll:true});window.scrollTo(0,0);});
 query.addEventListener("input",updateCatalog);
 query.addEventListener("keydown",e=>{
  if(e.key==="Escape"){e.preventDefault();query.value="";updateCatalog();}
 });
 updateCatalog();
}
