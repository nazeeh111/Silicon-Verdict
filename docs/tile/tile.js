'use strict';
(() => {
const D=window.SV_TILE;
if(D.evidence!=='asic_timing_model'||D.physical_observations!==0||D.authorized!==false)throw Error('Unexpected study');
const $=k=>document.getElementById(k);
const root='https://github.com/nazeeh111/Silicon-Verdict';
const arms=['add_draw','add_search','fir_draw','fir_search'];
const layouts=['area','area1','area2','area3','clock35'];
const names=['Skew','Select','Select','Split'];
const other=key=>names[arms.indexOf(key)];
const title=key=>(key.startsWith('add')?'Addition':'Filter')+' · '+other(key);
const label=k=>k==='clock35'?'Clock 35':D.layouts[k].rule;
const fmt=x=>(x/1000).toFixed(3).replace('-','−');
const symbol=x=>(x<0?'−':'+')+Math.abs(x/1000).toFixed(Math.abs(x)<10000?1:0);
let arm='add_search',layout='area3';
function restored(){
 const [l,a,q,m,r,f]=location.hash.slice(1).split('/');
 layout=layouts.includes(l)?l:'area3';
 arm=arms.includes(a)?a:'add_search';
 $('question').value=q==='carry'?'carry':'frozen';
 $('model').value=m==='sdf'?'sdf':'sta';
 $('radius').value=/^\d{1,3}$/.test(r)&&+r<=200?r:'25';
 $('focus').value=['logic','clock'].includes(f)?f:'paths';
 draw();
}
function state(){
 return [layout,arm,$('question').value,$('model').value,$('radius').value,$('focus').value].join('/');
}
function test(l,a){
 const r=D.layouts[l].questions[$('question').value][a];
 if(!r.available)return {...r,mark:'—',result:'No shared path',pass:false};
 const source=$('model').value==='sta'?'':'sdf_';
 const pair=r[source+'pair_fs']??r.gap_fs, guard=r[source+'guard_fs'];
 const threshold=2000*Number($('radius').value);
 const margin=Math.min(pair,guard),pass=margin>threshold;
 const opposite=r.status==='opposite_sign'?Math.min(...Object.values(r.leads_fs).flatMap(
   t=>[0,1].map(i=>Math.abs(t[i+2]-t[i])))):0;
 return {...r,margin,pair,guard,pass,mark:symbol(margin),result:pass?'Clears both margins':
   guard<=2000*Number($('radius').value)?'Control clearance fails':
   source?'Delay envelope overlaps':r.status==='opposite_sign'?(opposite>threshold?'Opposite order clears':'Signs reversed, gap unresolved'):
   r.status==='sign_conflict'?'Copies disagree':'Pair gap too small'};
}
function table(){
 const t=$('matrix');
 let s='<div class="matrix-row"><span>Layout</span>'+arms.map(a=>`<span>${a.startsWith('add')?'Add':'FIR'}<small>${other(a)}</small></span>`).join('')+'</div>';
 let passed=0,missing=0,clock=0;
 for(const k of layouts){
  s+=`<div class="matrix-row"><span>${label(k)}<small>${k==='area'?'Reference':k==='clock35'?'AREA 0':'New map'}</small></span>`;
  for(const a of arms){
   const v=test(k,a);
   if(k==='clock35')clock+=+v.pass;
   else if(k!=='area'){passed+=+v.pass;missing+=+!v.available;}
   const desc=label(k)+', '+title(a)+', '+v.result+(v.available?', '+fmt(v.margin)+' ps':'');
   s+=`<button data-k="${k}" data-a="${a}" title="${desc}" aria-label="${desc}" aria-pressed="${a===arm&&layout===k}" class="${!v.available?'':v.pass?'pass':'fail'}">${v.mark}</button>`;
  }
  s+='</div>';
 }
 const refocus=t.contains(document.activeElement);
 t.innerHTML=s;
 t.querySelectorAll('button').forEach(b=>b.onclick=()=>{
    layout=b.dataset.k;arm=b.dataset.a;draw();t.querySelector('[aria-pressed=true]').focus({preventScroll:true});
 });
 if(refocus)t.querySelector('[aria-pressed=true]').focus({preventScroll:true});
 $('tally').innerHTML=`<strong>${passed} of 12</strong> meet the rule across three new mappings. ${missing} lack a shared path. The clock adjustment retains <strong>${clock} of 4</strong>.`;
 $('cut').textContent=(+$('radius').value*2)+' ps';
 $('placement').innerHTML=`<a href="${D.untimed.url}">DELAY 4 ↗</a> stopped at 105.512% utilization. It has no timing score. Clock 35 uses AREA 0 with 35 µm spacing instead of 45 µm.`;
}
let lastMap='';
function map(l,v){
 const choice=$('focus').value;
 const current=[layout,arm,$('question').value,choice].join('/');
 if(current===lastMap)return;
 lastMap=current;
 const lanes=D.lane_ids[arm],first=new Set(),second=new Set();
 let secondary=other(arm);
 const trace=choice==='paths'&&v.available;
 if(trace)v.paths.forEach((cells,i)=>cells.forEach(g=>(i<2?first:second).add(g)));
 const colours=['#cfd9e3','#263a4d','#1261bd','#a24b08'];
 function colour([id,,x,y,w,group]){
  if(choice==='clock')return group===17?2:group===15?1:0;
  if(trace)return first.has(id)?second.has(id)?3:1:second.has(id)?2:0;
  return lanes.slice(0,2).includes(group)?1:lanes.slice(2).includes(group)?2:group===16?3:0;
 }
 const paths=['','','',''];
 for(const row of l.cells){
  const [,,x,y,w]=row;
  paths[colour(row)]+=`M${x+80} ${154980-y-3600}h${w-160}v3420h-${w-160}Z`;
 }
 const modes=choice==='clock'?'Clock buffers and monitor':trace?'Selected paths':'Lane logic';
 $('mapName').textContent=label(layout);
 $('map').innerHTML=`<svg viewBox="0 0 202080 154980" role="img" aria-label="${modes} on the placed one-tile layout of ${l.logic} active and clock cells">${paths.map((p,i)=>p?`<path d="${p}" fill="${colours[i]}"/>`:'').join('')}</svg>`;
 $('key').innerHTML=choice==='clock'?'<span><i></i>Monitor</span><span><i class="other"></i>Clock buffers and loads</span>':
    `<span><i></i>Direct</span><span><i class="other"></i>${secondary}</span><span><i class="both"></i>Shared</span>`;
 const fallback=choice==='paths'&&!v.available?'No common path. Showing full cones instead. ':'';
 $('mapText').textContent=fallback+`${l.logic.toLocaleString('en-US')} cells on 202.08 × 154.98 µm. ${trace?'Highlights show cells on the four directed paths.':choice==='clock'?'Clock and status cells are highlighted.':'Highlights show both copies and signals shared across lanes.'} Placement comes from DEF. Filler cells and wires are omitted.`;
}
function interpret(l,v){
 const [a,b,c]=v.stimulus;
 const competitor=other(arm);
 const predicted=v.direction==='direct'?'Direct':competitor;
 $('selection').textContent=label(layout)+' / '+title(arm);
 $('condition').textContent=`A changes from ${a} to ${c}. B remains ${b}. The forecast favors ${predicted} on output bit ${v.target}.`;
 $('lock').href=root+'/commit/'+($('question').value==='carry'?'d86444cb305e6c91377eec662081f9557ed5c452':'254275b5aeafc2951198c0b7a4536203575009b2');
 if(!v.available){
   $('plot').innerHTML='<p class="note">No certified four-lane result is available for this test. An empty entry has no inferred delay.</p>';
   $('interpretation').innerHTML='<h3>No shared path</h3><p>The input change must reach the selected bit through one switching input at each gate in every copy. This layout lacks that certificate. Correct settled arithmetic is still possible.</p>';
 }else{
   const all=Object.values(v.leads_fs).flat();
   const lo=Math.min(...all),hi=Math.max(...all),pos=x=>5+(x-lo)/Math.max(1,hi-lo)*90;
   let chart=`<div class="pair"><small>View</small><small>Required lead →</small><span class="number">Direct</span><span class="number">${competitor}</span></div>`;
   for(const [key,text] of [['ff','Fast'],['tt','Typical'],['ss','Slow']]){
     const t=v.leads_fs[key];
     for(let j=0;j<2;j++){
       const x=pos(t[j]),y=pos(t[j+2]);
       chart+=`<div class="pair"><span>${text} ${j+1}</span><span class="axis"><i style="left:${Math.min(x,y)}%;width:${Math.abs(x-y)}%"></i><b style="left:${x}%"></b><b style="left:${y}%"></b></span><span class="number" title="${fmt(t[j])} ps">${Math.round(t[j]/1000)}</span><span class="number" title="${fmt(t[j+2])} ps">${Math.round(t[j+2]/1000)}</span></div>`;
     }
   }
   $('plot').innerHTML=chart;
   const u=Number($('radius').value)*2000;
   const cost=fmt(v.largest_loss_fs);
   $('interpretation').innerHTML=`<h3>${v.result}</h3><p>Minimum signed pair gap <strong>${fmt(v.pair)} ps</strong><br>Control clearance <strong>${fmt(v.guard)} ps</strong></p><p>Choosing ${predicted} would cost up to <strong>${cost} ps</strong> of extra lead across these six conditional estimates. With the selected allowance the interval for that maximum is ${fmt(Math.max(0,-v.gap_fs-u))} to ${fmt(Math.max(0,-v.gap_fs+u))} ps.</p><p class="note">The cost uses the conditional calculation even when the envelope is selected. A change in sign can be smaller than the uncertainty.</p>`;
 }
 $('hold').innerHTML=`<strong>${l.markers} density markers remain.</strong> The hierarchical device comparison matched the schematic with ${l.transistors.toLocaleString('en-US')} transistors. The complete block rules flagged M2, M3, M4 and TopMetal1. Full-chip integration, extraction and device tests are pending.`;
 $('records').innerHTML=[[l.build,'Build'],[l.timing,'Timing replay'],[l.device_check,'LVS and DRC'],[root+'/blob/main/asic/accumulator/'+layout+'/selection.json','Pin records']].map(([href,text])=>`<a href="${href}">${text} ↗</a>`).join('');
}
function draw(){
 $('bound').value='±'+$('radius').value+' ps';
 table();
 const v=test(layout,arm),l=D.layouts[layout];
 map(l,v);interpret(l,v);
 history.replaceState(null,'','#'+state());
}
$('export').onclick=()=>{
 const q=$('question').value;
 const csv=[['evidence','set','model','radius_ps','layout','arm','status','pair_fs','control_fs','clear','gds_sha256']];
 for(const k of layouts)for(const a of arms){
   const v=test(k,a);csv.push([D.evidence,q,$('model').value,$('radius').value,k,a,v.result,v.pair??'',v.guard??'',v.pass?1:0,D.layouts[k].gds]);
 }
 const a=document.createElement('a');
 a.download='one-tile-'+q+'.csv';
 a.href=URL.createObjectURL(new Blob([csv.map(row=>row.join(',')).join('\n')+'\n'],{type:'text/csv'}));
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
};
for(const id of ['question','model','radius','focus'])$(id).addEventListener(id==='radius'?'input':'change',draw);
addEventListener('hashchange',restored);restored();
})();
