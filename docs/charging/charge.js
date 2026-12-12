'use strict';
(() => {
 const d=window.SV_CHARGE;
 if(d.physical!==false||d.evidence!=='zero_delay_switching_model'||d.words.length!==383)throw Error('Invalid charging study');
 const $=id=>document.getElementById(id);
 const ids=['layout','arm','copy','load','error','vector'];
 const defaults=['reference','fir_draw','0','reported','5','0'];
 const fixed=(n,p=2)=>n.toFixed(p).replace('-','−');
 const pct=n=>fixed(n*100,1)+'%';
 function state(){
   const [k,a,c,load,e,v]=ids.map(id=>$(id).value);
   const s=d.summary[k], lanes=d.comparisons[a],i=+c;
   const names=['Direct',$('arm').selectedOptions[0].textContent.split(' · ')[1]];
   const selection=[lanes[i],lanes[i+2]];
   return {k,a,s,names,load,v:+v,i,e:+e,selection,rows:selection.map(l=>s.lanes[l]),
       raw:selection.map(l=>d.windows[k][l]),column:load==='reported'?2:4};
 }
 function bar(name,x,y,max,scale,unit){
   return `<div class="roll"><span>${name}</span><span class="rail"><i style="width:${pct(x/max)}"></i><i style="width:${pct(y/max)}"></i></span><span class="number">${fixed((x+y)/scale,scale===1?1:3)} ${unit}</span></div>`;
 }
 function breakdown(q){
   const clock=q.s.clock_network_fj,max=Math.max(...q.rows.map(r=>r.active_fj));
   const total=Math.max(...q.rows.map(r=>r.contrast_fj));
   $('gross').innerHTML=q.rows.map((r,j)=>bar(q.names[j]+' active',clock,r.active_fj-clock,max,1000,'pJ')+
     bar(q.names[j]+' quiet',clock,r.quiet_fj-clock,max,1000,'pJ')).join('');
   $('clock').textContent=`The same ${fixed(clock/1000,3)} pJ of clock load appears in every window. This is ${pct(clock/q.rows[0].active_fj)} of Direct’s active score. Both charts on this side use the SPEF total.`;
   $('residual').innerHTML=q.rows.map((r,j)=>bar(q.names[j]+' · '+q.selection[j],r.capture_cone_contrast_fj,r.outside_contrast_fj,total,1,'fJ')).join('');
   $('fraction').textContent=`Outside the capture cone, ${pct(q.rows[0].outside_contrast_fj/q.rows[0].contrast_fj)} of the Direct contrast and ${pct(q.rows[1].outside_contrast_fj/q.rows[1].contrast_fj)} of the ${q.names[1]} contrast remain. The clock subtraction alone cannot isolate the arithmetic.`;
 }
 function difference(q){
   const rule=q.s.comparisons[q.a][q.load],values=rule.alternative_minus_direct_fj;
   const err=4*q.e,max=Math.max(...values.map(Math.abs))+err+5;
   $('uncertainty').value='±'+q.e+' fJ';
   $('compare').textContent=`${q.names[1]} minus Direct, mean difference in fJ. Left of center favors ${q.names[1]}. Blue intervals show ±${err} fJ.`;
   $('deltas').innerHTML=values.map((v,i)=>`<div class="roll"><span>Copy ${i+1}</span><span class="rail" aria-label="${fixed(v-err,3)} to ${fixed(v+err,3)} fJ"><b style="left:${50+50*(v-err)/max}%;width:${100*err/max}%"></b><i style="left:${50+50*v/max}%"></i></span><span class="number">${v>0?'+':''}${fixed(v,3)}</span></div>`).join('');
   const limit=rule.exclusive_per_window_limit_fj;
   $('verdict').textContent=limit===null?'Copies disagree':limit<=q.e?'Unresolved at this allowance':q.names[rule.lower==='direct'?0:1]+' has the smaller contrast';
   $('why').textContent=limit===null?'The differences point in opposite directions before adding uncertainty.':`A strict result requires an error below ${fixed(limit,3)} fJ per window in this model. The value is rounded for display.`;
 }
 function sample(q){
   const [a,b,c,m]=d.words[q.v];
   $('eventNumber').value=`${q.v+1} of 383`;
   const entries=q.raw.map(r=>r[q.v]);
   const list=[['Active',0],['Quiet',1],['Difference',2],['Inside cone',3],['Grounded Δ',4]];
   $('sample').innerHTML=`<h3>Input bytes</h3><div class="line number"><span>A ${a} → ${c}</span><span>B ${b} → ${m}</span></div>
    <h3>Window scores</h3><div class="ledger"><span>fJ</span><span>Direct</span><span>${q.names[1]}</span>
    ${list.map(([key,col])=>`<span>${key}</span>${entries.map(e=>`<b class="number">${fixed(e[col])}</b>`).join('')}`).join('')}</div>
    <p class="callout">${q.names[1]} minus Direct <strong>${fixed(entries[1][q.column]-entries[0][q.column],3)} fJ</strong></p>`;
 }
 function chart(q){
   const dots=q.raw[0].map((r,i)=>[r[q.column],q.raw[1][i][q.column]]);
   const max=Math.ceil(Math.max(...dots.flat())/400)*400;
   const min=Math.min(0,Math.floor(Math.min(...dots.flat())/400)*400);
   const pos=x=>64+368*(x-min)/(max-min),y=x=>456-pos(x);
   let marks='';
   for(let i=0;i<=4;i++){
     const t=min+i*(max-min)/4;
     marks+=`<path d="M${pos(t)} 24V392 M64 ${y(t)}H432" stroke="#d3dde5" fill="none"/>
       <text x="${pos(t)}" y="413" text-anchor="middle">${t}</text><text x="54" y="${y(t)+4}" text-anchor="end">${t}</text>`;
   }
   const points=dots.map(([a,b],i)=>`<circle cx="${pos(a)}" cy="${y(b)}" r="3" fill="${b<a?'#1261bd':'#30475d'}" opacity=".5"><title>${i+1} · ${fixed(a)} vs ${fixed(b)} fJ</title></circle>`).join('');
   const [a,b]=dots[q.v];
   $('scatter').innerHTML=`<svg viewBox="0 0 464 452" width="464" role="img" aria-label="Direct versus ${q.names[1]} charging contrast for 383 transitions">
      <g font-size="13" fill="#516377">${marks}<text x="248" y="440" text-anchor="middle">Direct · fJ</text>
      <text x="64" y="15">${q.names[1]} · fJ</text><text x="432" y="15" text-anchor="end">Equal contrast ↗</text></g>
      <path d="M64 392L432 24" fill="none" stroke="#8094ab" stroke-dasharray="5 4"/>${points}
      <circle cx="${pos(a)}" cy="${y(b)}" r="8" fill="none" stroke="#9e4904" stroke-width="2.5"/>
     </svg>`;
   const svg=$('scatter').querySelector('svg');
   svg.onclick=e=>{
     const xy=new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse());
     const dist=dots.map(([x,z])=>Math.hypot(pos(x)-xy.x,y(z)-xy.y));
     $('vector').value=dist.indexOf(Math.min(...dist));draw();
   };
   const n=dots.filter(([a,b])=>b<a).length;
   $('count').textContent=`${n} of 383 points fall below equality. Select a point or use the transition slider to inspect the paired windows. This count and the mean difference answer different questions.`;
 }
 function draw(){
   const s=state();
   breakdown(s);difference(s);sample(s);chart(s);
   history.replaceState(null,'','#'+ids.map(id=>$(id).value).join('/'));
 }
 function restore(){
   const parts=location.hash.slice(1).split('/');
   ids.forEach((id,index)=>{
     const el=$(id),v=parts[index];
     if(el.tagName==='SELECT')el.value=[...el.options].some(r=>r.value===v)?v:defaults[index];
     else el.value=/^\d{1,3}(\.5)?$/.test(v)&&+v<=+el.max?v:defaults[index];
   });draw();
 }
 $('export').onclick=()=>{
   const q=state(),data=[['evidence','layout','comparison','copy','lane','vector_index','a0','b0','a1','b1','active_fj','quiet_fj','contrast_fj','capture_cone_contrast_fj','grounded_contrast_fj']];
   q.raw.forEach((list,j)=>list.forEach((arr,i)=>data.push([d.evidence,q.k,q.a,q.i+1,q.selection[j],i,...d.words[i],...arr])));
   const el=document.createElement('a');el.download='charging-'+q.k+'-'+q.a+'.csv';
   el.href=URL.createObjectURL(new Blob([data.map(r=>r.join(',')).join('\n')+'\n'],{type:'text/csv'}));
   el.click();setTimeout(()=>URL.revokeObjectURL(el.href),4000);
 };
 ids.forEach(id=>$(id).addEventListener($(id).type==='range'?'input':'change',draw));
 addEventListener('hashchange',restore);restore();
})();
