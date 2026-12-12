"use strict";
// All delays come from immutable, archived engineering records. The control
// slider is a sensitivity analysis. It never generates observations.
const titles={
 reference:"SV1 · original", counter_two:"Johnson counter", plain:"Area · binary",
 ring:"Area · Johnson", phase_two:"Area · select", dual:"Area · select + Johnson",
 phase_four_area:"4 tiles · area + select", phase_four:"4 tiles · delay + select"
};
const corners={tt:"Typical",ff:"Fast",ss:"Slow"};
const actions={held:"Held command · period",reg:"Unrestricted · period",select:"Select lead time"};
const pairNames={add_draw:"Add · Skew",add_search:"Add · Select",fir_draw:"FIR 3, 5 · Select",fir_search:"FIR 3, 5 · Split"};
const cases={add_draw:[2,7,3,6],add_search:[2,7,4,5],fir_draw:[8,13,9,12],fir_search:[8,13,10,11]};
let buildID="reference", operation="held", point="tt", radius=25, libTask="fir35", mapper="standard", libraryCorner="tt", loadFF="0";
function readLayoutState(parts){
 const [id,what,where,bound]=parts;
 if(Object.hasOwn(D.matrix.modes,id)){
  buildID=id;
  operation=Object.hasOwn(D.matrix.modes[id].modes,what)?what:"reg";
 }
 if(Object.hasOwn(corners,where))point=where;
 if(/^\d{1,3}$/.test(bound)&&Number(bound)<=150)radius=Number(bound);
}
function rememberLayout(){
 history.replaceState(null,"",`#layouts/${buildID}/${operation}/${point}/${radius}`);
}
function diagnosis(data,u){
 const reasons=data.reasons;
 if(reasons.includes("electrical"))return "Electrical fault";
 if(reasons.includes("control"))return "Control limit";
 if(reasons.includes("discordant_or_tied"))return "Copies or corners differ";
 if(data.radius_limit_ps<=u)return "Within uncertainty";
 return data.direction==="direct"?"Direct shorter":"Alternative shorter";
}
function countChoices(data,u){
 return Object.values(data.arms).filter(v=>!v.reasons.length&&v.radius_limit_ps>u).length;
}
function layoutRows(){
 const selected=D.matrix.modes[buildID];
 const detail=selected.modes[operation];
 const control=detail.controls[point];
 const times=detail.lanes[point];
 const groups=Object.entries(cases);
 const peak=Math.max(...times,control.control_ps)+180;
 const floor=Math.max(0,Math.min(...times.slice(2,14),control.control_ps)-180);
 const pos=x=>100*(x-floor)/(peak-floor);
 const namesByLane=["Echo","XOR","Add · Direct","Add · Skew","Add · Select","Add · Select","Add · Skew","Add · Direct","FIR · Direct","FIR · Select","FIR · Split","FIR · Split","FIR · Select","FIR · Direct","XOR"];
 const range=x=>`left:${pos(x-radius)}%;width:${pos(x+radius)-pos(x-radius)}%`;
 const marking=(k,alt)=>`<span class="timing-mark ${alt?"alt-mark":""}" title="Lane ${k} · ${namesByLane[k]} · ${times[k].toFixed(3)} ps" style="left:${pos(times[k])}%"></span><span class="envelope ${alt?"alt-band":""}" style="${range(times[k])}"></span>`;
 $("windowLabel").textContent=radius+" ps";
 $("window").setAttribute("aria-valuetext",radius+" picoseconds on each path");
 $("laneLegend").innerHTML=`<span class="ref keyline">Direct</span><span class="focus keyline">Alternative</span><span class="control-key">Control · ${fmt(control.control_ps)} ns</span>`;
 $("windows").innerHTML=groups.map(([arm,[i,j,k,l]])=>{
  const stats=detail.arms[arm];
  const copies=[[i,k],[j,l]];
  const message=diagnosis(stats,radius);
  return `<div class="arm-block"><div class="lineup"><strong>${pairNames[arm]}</strong>
   <span class="decision-flag ${message.endsWith("shorter")?"clear":""}">${message}</span></div>
   ${copies.map(([a,b],idx)=>`<div class="copy-row">
   <span>${a} vs ${b}</span>
   <div class="race" aria-hidden="true"><i class="control-band" style="${range(control.control_ps)}"></i>
   <i class="limit" style="left:${pos(control.control_ps)}%"></i>${marking(a,false)}${marking(b,true)}</div>
   <span class="copy-values" aria-label="Direct ${fmt(times[a])}, alternative ${fmt(times[b])} nanoseconds">${fmt(times[a])} <b>${fmt(times[b])}</b></span></div>`).join("")}</div>`;
 }).join("");
 $("axisText").innerHTML=`<span>${fmt(floor)} ns</span><span>${fmt(peak)} ns</span>`;
 const n=countChoices(detail,radius);
 $("qualified").textContent=n+" / 4";
 $("screening-note").textContent=(selected.electrical_exceptions.max_fanout?"This mapping fails the independent fanout check. ":"")+
  "The "+corners[point].toLowerCase()+" view is plotted. The result uses all three corners and both copies. "+(control.possible_veto.length?"The control may fail first for lanes "+control.possible_veto.join(", ")+".":"No lane crosses this control at zero uncertainty in this view.");
 $("comparisonBody").innerHTML=Object.entries(D.matrix.modes).filter(([id,b])=>b.modes[operation]).map(([id,b])=>{
  const m=b.modes[operation], n=countChoices(m,radius);
  return `<tr class="${id===buildID?"selected":""}"><td><button data-build="${id}">${titles[id]}</button></td>
   <td>${b.tiles==="1x2"?2:4}</td><td>${b.registers}</td><td>${b.logic_cells.toLocaleString("en-US")}</td>
   <td>${b.hold_slack_ns.toFixed(3)}</td><td>${m.minimum_control_gap_ps.toFixed(1)}</td>
   <td>${b.electrical_exceptions.max_fanout?"Fanout fault":n+" / 4"}</td></tr>`;
 }).join("");
 document.querySelectorAll("[data-build]").forEach(el=>el.onclick=()=>{
  buildID=el.dataset.build; rememberLayout(); renderKeep("macro");
  $("macro").scrollIntoView({block:"center",behavior:"instant"});
 });
}
function libraryRows(){
 const g=D.library.filter(r=>r.task===libTask&&r.mapper===mapper&&r.scenario===libraryCorner+"_"+loadFF).sort((a,b)=>+a.required_ps-b.required_ps);
 $("libRows").innerHTML=g.map((r,i)=>`<tr><td>${captions[r.method]}</td><td>${(+r.area_um2).toFixed(1)}</td><td>${r.cells}</td>
  <td>${fmt(r.required_ps)}</td><td>${fmt(r.hold_margin_ps)}</td><td>${+r.setup_path_clips?"Setup path":+r.clipped?"Elsewhere":"None"}</td></tr>`).join("");
 $("lib-message").textContent=g.some(r=>+r.setup_path_clips)?"At least one setup path uses a clamped lookup. Treat its ranking as diagnostic only.":"No selected setup path uses a clamped lookup. Other arcs may still clip.";
}
function layouts(){
 const target=D.matrix.modes[buildID];
 const endpoints=Object.fromEntries(Object.entries(actions).filter(([k])=>k in target.modes));
 if(!Object.hasOwn(endpoints,operation))operation="reg";
 const title=operation==="select"?"Select lead time":"Required period";
 $("screen").innerHTML=intro("ASIC timing","Which pairs clear the static timing screen?",`<button id="exportLayout" class="action">${downloadIcon} Export pairs</button>`)+
  `<div class="controls layout-controls">
   <label>Macro<select id="macro">${options(Object.fromEntries(Object.keys(titles).filter(k=>k in D.matrix.modes).map(k=>[k,titles[k]])),buildID)}</select></label>
   <label>Endpoint<select id="operation">${options(endpoints,operation)}</select></label>
   <label>View<select id="point">${options(corners,point)}</select></label></div>
  <div class="paired"><section>
   <div class="lineup"><h2>${title} · ns</h2><span class="muted small">Shorter to the left</span></div>
   <div id="laneLegend" class="legend"></div>
   <div id="windows"></div><div class="chart-foot axis" id="axisText"></div>
   <p class="help">Each row is a pair of lane addresses on one copy. The two numbers show the estimates for Direct and its alternative. Shaded spans show the assumed uncertainty on each path.</p></section>
   <section class="detail">
    <h2>Measurement sensitivity</h2>
    <label for="window" class="lineup gap">Uncertainty radius <output for="window" id="windowLabel"></output></label>
    <input type="range" id="window" min="0" max="150" step="1" value="${radius}">
    <div class="chart-foot slider-labels"><span>0 ps</span><span>150 ps</span></div>
    <div class="gap" aria-live="polite"><strong id="qualified"></strong><span> comparisons clear the static screen</span></div>
    <p id="screening-note"></p>
    <p class="help">At ±25 ps, none of the four clocked comparisons across these layouts could exercise every limiting path with certified stable side inputs.</p>
    <p><a href="decisions/index.html">Test the one-bit redesign →</a> · <a href="tile/index.html">Inspect the one-tile study →</a></p>
    <p class="help">Both copies must favor the same design. The pair and control gaps must each exceed twice the chosen radius at every corner. This is a hypothetical error bound.</p>
    <p class="help">${operation==="select"?"The injection experiment measures how early UI0 must change relative to the capture edge. This value cannot be converted into clock frequency.":operation==="held"?"Command 6 stays in broadcast for the launch and capture pair. This analysis fixes the control pins to that mode.":"This view includes register paths that may be inactive in a real trial. Use Held command to inspect the periodic experiment."}</p>
    <p class="gap"><a href="${target.run}">View hardening run ↗</a> · <a href="${repo}/tree/${target.tree}">Reports ↗</a></p>
   </section></div>
   <section class="section"><div class="lineup"><h2>Compare implementations</h2><span class="muted small">SG13CMOS5L · ${title}</span></div>
   <button class="wideToggle" aria-controls="buildTable" aria-expanded="false">Show all columns</button><div id="buildTable" class="scroll collapse-table" tabindex="0" aria-label="Physical design comparison"><table><thead><tr><th>Layout</th><th>Tiles</th><th>Registers</th><th>Cells</th><th>Hold · ns</th><th>Min. control gap · ps</th><th>Clear</th></tr></thead><tbody id="comparisonBody"></tbody></table></div>
   <p class="help">Choose a layout to inspect it. The control gap is the minimum across all lanes and library corners. A negative value flags a potential control failure. Cell counts exclude fill. Voltages and temperatures describe library views only.</p>
   <p><a href="exercise/index.html">Check path coverage →</a> · <a href="paths/index.html">Inspect SV1 paths and vectors →</a> · <a href="${repo}/tree/main/manufacturing">Manufacturing records ↗</a></p></section>
   <section class="section"><div class="lineup"><h2>Before layout · 672 modeled cases</h2>
   <button class="action" id="exportLib">${downloadIcon} Export cases</button></div>
   <p>These separate SG13G2 estimates use isolated cell delays under assumed wire loads. None is a measurement or a layout of the CMOS5L macro.</p>
   <div class="controls gap layout-controls"><label>Function<select id="libTask">${options(names,libTask)}</select></label>
   <label>Mapper<select id="mapper">${options({standard:"Standard",fast:"Fast"},mapper)}</select></label>
   <label>Corner<select id="libCorner">${options(corners,libraryCorner)}</select></label>
   <label>Wire load<select id="loadFF">${options({"0":"Pins only","3":"+3 fF / net"},loadFF)}</select></label></div>
   <button class="wideToggle" aria-controls="gateTable" aria-expanded="false">Show all columns</button><div id="gateTable" class="scroll collapse-table" tabindex="0" aria-label="Isolated gate model"><table><thead><tr><th>Recipe</th><th>Area · µm²</th><th>Cells</th><th>Setup · ns</th><th>Hold · ns</th><th>Clipping</th></tr></thead><tbody id="libRows"></tbody></table></div>
   <p class="help" id="lib-message"></p><p><a href="${repo}/tree/main/characterization">Read model assumptions ↗</a></p></section>`;
 for(const [id,setter] of Object.entries({macro:v=>buildID=v,operation:v=>operation=v,point:v=>point=v})){
  bind(id,v=>{setter(v);renderKeep(id);rememberLayout();});
 }
 for(const [id,setter] of Object.entries({libTask:v=>libTask=v,mapper:v=>mapper=v,libCorner:v=>libraryCorner=v,loadFF:v=>loadFF=v})){
  bind(id,v=>{setter(v);libraryRows();});
 }
 $("window").oninput=e=>{radius=Number(e.target.value);layoutRows();rememberLayout();};
 $("exportLayout").onclick=()=>download(D.contrasts,"routed-contrasts");
 $("exportLib").onclick=()=>download(D.library,"mapped-cases");
 document.querySelectorAll(".wideToggle").forEach(el=>el.onclick=()=>{
   const opened=$(el.getAttribute("aria-controls")).classList.toggle("expanded");
   el.setAttribute("aria-expanded",String(opened));
   el.textContent=opened?"Compact columns":"Show all columns";
 });
 layoutRows(); libraryRows();
}
