'use strict';
(() => {
 const data=window.SV_RECODING;
 if(data.device_tested!==false||data.evidence!=='fpga_routing_estimate')throw Error('Wrong endpoint');
 const $=id=>document.getElementById(id);
 const programs=['direct','binary','signed','skew'];
 const titles={qwen_rotated:'Qwen · four rotations',residual:'Discrepancy model',direct:'Direct',signed:'Signed digits',
  textbook:'Fewer add/subtract terms',binary:'Binary shifts',skew:'Skew',qwen_first:'Qwen · first rotation',
  lut:'Fewest LUTs',ticks:'Fewest settling ticks',depth:'Smallest depth',draw:'Hash draw'};
 const label={direct:'Direct',signed:'Signed',binary:'Binary',skew:'Skew'};
 const entries=Object.entries(data.tasks);
 const filters=['rule','base','seed','task','variant'];
 const pct=n=>n.toFixed(2)+'%';
 const sign=n=>(n===0?'':n<0?'−':'+')+Math.abs(n).toFixed(2);
 const period=t=>(t/1000).toFixed(3);
 const pairName=t=>t.x+', '+t.y;
 const taskName=t=>'('+t.x+'a + '+t.y+'b) mod 256';
 const opts=arr=>arr.map(([k,title])=>`<option value="${k}">${title}</option>`).join('');
 for(const id of ['rule','base'])$(id).innerHTML=opts(Object.entries(titles));
 $('task').innerHTML=opts(entries.map(([name,t])=>[name,pairName(t)]));
 function decide(task,rule){
   const t=data.tasks[task];
   const seed=+$('seed').value;
   const cost=m=>t.formats[m].periods[seed];
   const choice=t.picks[rule],ps=cost(choice),best=Math.min(...programs.map(cost));
   return {task,choice,ps,best,excess:ps-best,regret:100*(ps-best)/best};
 }
 function drawPanel(){
   const table=[$('rule').value,$('base').value];
   const rows=entries.map(([id])=>table.map(k=>decide(id,k)));
   $('ruleTitle').textContent=titles[table[0]];
   $('baseTitle').textContent=titles[table[1]];
   const means=table.map((_,i)=>rows.reduce((s,r)=>s+r[i].regret,0)/rows.length);
   $('counts').innerHTML=means.map((m,i)=>`<div><b>${pct(m)}</b><span class="note">Mean loss · ${rows.filter(r=>!r[i].excess).length}/12 best</span></div>`).join('');
   const max=Math.max(5,...rows.flat().map(r=>r.regret));
   const focus=document.activeElement?.dataset.filter;
   $('pairs').innerHTML=rows.map(([a,b])=>{
    const name=pairName(data.tasks[a.task]);
    const tracks=[a,b].map(r=>`<i class="${r.excess?'':'zero'}" style="width:${100*r.regret/max}%"></i>`).join('');
    const desc='Filter '+name+'. '+titles[table[0]]+' '+pct(a.regret)+'. '+titles[table[1]]+' '+pct(b.regret);
    return `<button data-filter="${a.task}" title="${desc}" aria-label="${desc}" aria-pressed="${a.task===$('task').value}"><span>${name}</span><span class="tracks">${tracks}</span><span class="right">${sign(a.regret-b.regret)}</span></button>`;
   }).join('');
   $('pairs').querySelectorAll('button').forEach(btn=>{
    btn.onclick=()=>{$('task').value=btn.dataset.filter; draw();};
    if(btn.dataset.filter===focus)btn.focus({preventScroll:true});
   });
   let note='Mean difference '+sign(means[0]-means[1])+' points. ';
   if(table[0]===table[1])note+='Both sides use the same rule.';
   else if($('seed').value!=='0')note+='Single-seed sensitivity check. The registered comparison uses medians.';
   else if(table[1]==='direct'){
     const v=data.intervals[table[0]];
     note+='95% paired interval '+v.map(sign).join(' to ')+' points.';
   }else note+='Choose Direct as the comparison to see the paired interval.';
   $('comparison').textContent=note;
 }
 function detail(){
   const id=$('task').value,t=data.tasks[id],r=decide(id,$('rule').value),b=decide(id,$('base').value);
   const value=m=>t.formats[m].periods[+$('seed').value];
   const sorted=programs.slice().sort((m,n)=>value(m)-value(n));
   $('formula').textContent=taskName(t);
   const barMax=Math.max(...programs.map(value));
   $('periods').innerHTML=sorted.map(m=>`<div class="route ${value(m)===r.best?'fast':''} ${m===r.choice?'chosen':''}"><span>${label[m]}</span><i style="width:${100*value(m)/barMax}%"></i><span>${period(value(m))} ns</span></div>`).join('');
   const result=a=>label[a.choice]+(a.excess?' costs '+a.excess.toLocaleString('en-US')+' ps ('+pct(a.regret)+')':' is a best choice');
   $('cost').textContent=result(r)+'. '+(r.choice===b.choice?'The rules agree on this filter.':result(b)+'.');
   $('identity').textContent=t.formats.binary.cone===t.formats.signed.cone?
    'Binary and Signed have matching generic logic fingerprints. Treat this tie as a possible collapse.':
    'Four distinct generic logic fingerprints. The timing estimate includes routing.';
   const i=+$('variant').value;
   const p=t.rotations[i],total=programs.map(m=>t.rotations.reduce((s,a)=>s+a.scores[m],0));
   $('rotation').innerHTML=`<table aria-label="Logit by rotation and implementation"><thead><tr><th>Run</th>${programs.map(m=>'<th>'+label[m]+'</th>').join('')}</tr></thead><tbody>`+
    t.rotations.map((r,j)=>`<tr class="${j===i?'hot':''}"><th scope="row">${j+1} · ${r.letter}</th>${programs.map(m=>`<td class="${m===r.pick?'high':''}">${r.scores[m].toFixed(2)}</td>`).join('')}</tr>`).join('')+
    `<tr><th scope="row">Sum</th>${total.map((v,j)=>`<td class="${programs[j]===t.picks.qwen_rotated?'high':''}">${v.toFixed(2)}</td>`).join('')}</tr></tbody></table>`;
   $('prompt').textContent=p.prompt;
   $('top').textContent='Top letter '+p.letter+' · '+label[p.pick];
 }
 function draw(){
   drawPanel();detail();
   history.replaceState(null,'','#'+filters.map(id=>$(id).value).join('/'));
 }
 function restore(){
   const parts=location.hash.slice(1).split('/');
   filters.forEach((id,i)=>{
    $(id).value=Array.from($(id).options).some(o=>o.value===parts[i])?parts[i]:
      ['qwen_rotated','signed','0','k05x31','0'][i];
   });
   draw();
 }
 $('export').onclick=()=>{
   const records=[['evidence','task','condition','rule','method','period_ps','best_ps','excess_ps','regret_pct']];
   for(const [name] of entries)for(const rule of Object.keys(titles)){
     const r=decide(name,rule);
     records.push([data.evidence,name,['median','seed_11','seed_29','seed_47'][+$('seed').value],
      rule,r.choice,r.ps,r.best,r.excess,r.regret.toFixed(9)]);
   }
   const a=document.createElement('a');
   a.href=URL.createObjectURL(new Blob([records.map(row=>row.join(',')).join('\n')+'\n'],{type:'text/csv'}));
   a.download='sv3-'+records[1][2]+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
 };
 filters.forEach(id=>$(id).onchange=draw);
 addEventListener('hashchange',restore);
 restore();
})();
