'use strict';
(() => {
 const data=window.SV4;
 if(data.evidence!=='asic_implementation_model'||data.device_tested!==false)throw Error('Wrong evidence');
 const $=id=>document.getElementById(id);
 const programs=['direct','binary','signed','skew'];
 const label=m=>m[0].toUpperCase()+m.slice(1);
 const titles={fpga:'FPGA median',ideal:'Pre-placement ASIC',residual:'Learned correction',
  textbook:'Fewest textbook operations',depth:'Generic depth',ticks:'Simulation ticks',
  lut:'Fewest LUTs',draw:'Hash draw',signed:'Always Signed',binary:'Always Binary',
  direct:'Always Direct',skew:'Always Skew'};
 const tasks=Object.entries(data.tasks);
 const formula=t=>t.coefficients.join('a + ')+'b';
 const percent=n=>n.toFixed(3)+'%';
 const rule=$('rule'),view=$('view'),predictor=$('predictor');
 for(const [id,title] of Object.entries(titles))rule.add(new Option(title,id));
 for(const side of ['left','right'])for(const [cell,title] of [['tt','typical'],['ff','fast'],['ss','slow']]){
  view.add(new Option('Inputs '+side+' · '+title,side+'_'+cell));
 }
 let selected='k19x25';
 const hash=new URLSearchParams(location.hash.slice(1));
 if(Object.hasOwn(data.tasks,hash.get('task')))selected=hash.get('task');
 for(const el of [rule,view,predictor]){
  if([...el.options].some(o=>o.value===hash.get(el.id)))el.value=hash.get(el.id);
  el.onchange=draw;
 }
 function score(t,r){
  const cost=m=>t.circuits[m][view.value];
  const method=t.choices[r],chosen=cost(method),best=Math.min(...programs.map(cost));
  return {method,chosen,best,loss:100*(chosen-best)/best};
 }
 function comparisons(t){
  let reversed=0,ties=0;
  programs.forEach((m,i)=>{
   for(const n of programs.slice(i+1)){
    const delta=key=>t.circuits[m][key]-t.circuits[n][key];
    const product=delta(predictor.value)*delta(view.value);
    if(product<0)reversed++;
    if(product===0)ties++;
   }
  });
  return {reversed,ties};
 }
 function chart(t){
  const {method,chosen,best,loss}=score(t,rule.value);
  const sorted=key=>programs.slice().sort((a,b)=>t.circuits[a][key]-t.circuits[b][key]);
  const a=sorted(predictor.value),b=sorted(view.value);
  const style=m=>m===method?'pick':t.circuits[m][view.value]===best?'win':'';
  const column=(order,key,title)=>'<div><h3>'+title+'</h3>'+order.map(m=>{
   const ns=key==='fpga'?(t.circuits[m][key]/1000).toFixed(3):(t.circuits[m][key]/1e6).toFixed(6);
   return '<div class="rank '+style(m)+'"><b>'+label(m)+'</b><span>'+ns+'</span></div>';
  }).join('')+'</div>';
  const paths=a.slice().sort((x,y)=>Number(x===method)-Number(y===method)).map(m=>{
   const start=a.indexOf(m)*64+32,end=b.indexOf(m)*64+32;
   return '<path class="'+style(m)+'" d="M0 '+start+' C42 '+start+' 58 '+end+' 100 '+end+'"/>';
  }).join('');
  $('chart').innerHTML=column(a,predictor.value,predictor.value==='fpga'?'FPGA':'Pre-placement')+
    '<svg viewBox="0 0 100 256" preserveAspectRatio="none" aria-hidden="true">'+paths+'</svg>'+
    column(b,view.value,'Routed ASIC');
  $('formula').textContent='('+formula(t)+') mod 256';
  const winners=b.filter(m=>t.circuits[m][view.value]===best).map(label).join(' and ');
  $('cost').innerHTML='<strong>'+titles[rule.value]+' chose '+label(method)+'.</strong> '+
    (chosen===best?'It reached the best modeled period.':winners+' led by '+((chosen-best)/1000).toFixed(3)+' ps. The choice cost '+percent(loss)+'.');
  const now=comparisons(t),all=tasks.map(([,v])=>comparisons(v));
  const total=k=>all.reduce((s,r)=>s+r[k],0);
  $('reversals').textContent='Reversed orders on this filter · '+now.reversed+' of '+(6-now.ties)+
   ' strict pairs. Across all filters · '+total('reversed')+' of '+(72-total('ties'))+' strict pairs, '+total('ties')+' ties.';
  const warnings=programs.filter(m=>t.circuits[m].warnings).map(m=>label(m)+' ('+t.circuits[m].warnings+')');
  $('warnings').textContent=(warnings.length?'Pre-placement fanout violations · '+warnings.join(', ')+'.':'No pre-placement fanout violations here.')+
    ' No routed limit violations were reported.';
 }
 function draw(){
  const rows=tasks.map(([id,t])=>({id,t,...score(t,rule.value)}));
  const max=Math.max(...rows.map(x=>x.loss),0.001);
  $('best').textContent=rows.filter(x=>!x.loss).length+'/12 best';
  $('aggregate').innerHTML='<b>'+percent(rows.reduce((s,x)=>s+x.loss,0)/12)+'</b> mean excess · '+
    (view.value==='routed'?'Registered outcome':'Sensitivity check');
  const focus=document.activeElement?.dataset.task;
  $('filters').replaceChildren();
  for(const row of rows){
   const button=document.createElement('button');
   button.dataset.task=row.id;
   button.setAttribute('aria-pressed',String(selected===row.id));
   button.innerHTML='<span>'+formula(row.t)+'</span><span>'+label(row.method)+'</span><span class="loss"><i class="'+
    (row.loss?'':'zero')+'" style="width:'+100*row.loss/max+'%"></i>'+percent(row.loss)+'</span>';
   button.onclick=()=>{selected=row.id;draw()};
   $('filters').append(button);
   if(focus===row.id)button.focus({preventScroll:true});
  }
  chart(data.tasks[selected]);
  const state=new URLSearchParams({task:selected,rule:rule.value,predictor:predictor.value,view:view.value});
  history.replaceState(null,'','#'+state);
 }
 $('exception').onclick=()=>{
  selected='k21x25';rule.value='fpga';view.value='routed';predictor.value='fpga';draw();
  $('formula').scrollIntoView({block:'start'});
 };
 $('export').onclick=()=>{
  const rows=['evidence,view,task,rule,method,cost_fs,best_fs,excess_fs,regret_pct'];
  for(const [id,t] of tasks)for(const r of Object.keys(titles)){
   const s=score(t,r);
   rows.push([data.evidence,view.value,id,r,s.method,s.chosen,s.best,s.chosen-s.best,s.loss.toFixed(10)].join(','));
  }
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([rows.join('\n')+'\n'],{type:'text/csv'}));
  a.download='sv4-'+view.value+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
 };
 draw();
})();
