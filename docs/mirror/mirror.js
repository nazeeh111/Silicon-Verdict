/* Decision arithmetic is shared with the exhaustive browser-view replay. */
(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const ui=SV_MIRROR, methods=ui.methods, ids=methods.map((_,i)=>i);
  const label=i=>methods[i][0].toUpperCase()+methods[i].slice(1);
  const ps=x=>x===null?'—':(x/1000).toFixed(3);
  const pct=x=>Number(x).toFixed(3)+'%';
  const formula=t=>Number(t.id.slice(1,3))+'A + '+Number(t.id.slice(4,6))+'B';
  const selected=()=>ui.tasks.find(t=>t.id===$('task').value);
  const revealed=new Map();
  const text=(id,s)=>{$(id).textContent=s};
  const parameters=new URLSearchParams(location.hash.slice(1));
  for(const t of ui.tasks) $('task').add(new Option(formula(t)+'  mod 256'+(t.unavailable.length?' · incomplete':''),t.id));
  $('task').value=ui.tasks.some(t=>t.id===parameters.get('task')) ? parameters.get('task'):ui.example;
  if(parameters.get('policy')==='learned')$('policy').value='learned';
  for(const e of Object.keys(ui.margins))$('radius').add(new Option('±'+e+' ps',e));
  const preset=parameters.get('ps');
  $('radius').value=Object.hasOwn(ui.margins,preset)?preset:'25';
  const radius=()=>Number($('radius').value);
  const recommendation=()=>inspectCosts(selected().left,revealed,selected()[$('policy').value],1000*radius());

  function open(i) {
    if(i!==null && ids.includes(i) && !revealed.has(i) && !selected().unavailable.includes(i))revealed.set(i,selected().right[i]);
  }
  function draw() {
    const t=selected(),order=t[$('policy').value], q=recommendation(), count=revealed.size;
    const ready=t.status==="qualified_model"&&!t.unavailable.length;
    const lo=Math.max(0, Math.min(...t.left,...revealed.values())-60000);
    const hi=Math.max(...t.left,...revealed.values())+60000;
    const position=x=>2+96*(x-lo)/(hi-lo);
    const pc=x=>position(x).toFixed(4)+'%';
    const costs=[...ids].sort((i,j)=>t.left[i]-t.left[j]||i-j);
    const body=$('rows');
    body.replaceChildren();
    for(const i of costs) {
      const seen=revealed.has(i),lead=ready&&i===q.leader,next=ready&&q.next===i;
      const tr=document.createElement('tr');
      if(lead)tr.className='leader';
      const l=t.left[i],r=revealed.get(i);
      const pair=seen?Math.max(l,r):null;
      const mark=(seen && Math.abs(position(l)-position(r))<5)?' close':'';
      const line=seen?'<i class="rail" style="left:'+pc(Math.min(l,r))+';width:'+Math.abs(position(l)-position(r)).toFixed(4)+'%"></i>':'';
      const cut=q.upper!==null?'<i class="cut" style="left:'+pc(q.upper)+'"></i>':'';
      const square=seen?'<i class="square" style="left:'+pc(r)+'"></i>':'';
      const status=t.unavailable.includes(i)?'Rejected':!ready?'':lead?'Best pair':(next?'Next':(!seen && q.upper!==null && l>=q.upper?'No faster':''));
      tr.innerHTML='<th scope="row">'+label(i)+'<span>'+status+'</span></th>'+
        '<td class="tracks" aria-hidden="true"><div class="track">'+cut+line+
        '<i class="dot'+mark+'" style="left:'+pc(l)+'"></i>'+square+'</div></td>'+
        '<td>'+ps(l)+'</td><td></td><td>'+ps(pair)+'</td>';
      const cell=tr.children[3];
      if(t.unavailable.includes(i)){
        tr.className='missing';cell.textContent='Missing';tr.lastElementChild.textContent='—';
      } else if(seen)cell.textContent=ps(r);
      else{
        const button=document.createElement('button');
        button.textContent='Reveal';
        button.setAttribute('aria-label','Reveal right cost for '+label(i));
        if(next)button.className='suggest';
        button.onclick=()=>{open(i);draw();(q.active.length>1&&!$('next').disabled?$('next'):$('undo')).focus()};
        cell.append(button);
      }
      body.append(tr);
    }
    $('decision').classList.toggle('won',q.certified&&ready);
    $('decision').classList.toggle('unresolved',!ready);
    $('meter').innerHTML=ids.map(i=>!ready&&i===5?'<span class="lost"></span>':i<count?'<span class="used"></span>':'<span></span>').join('');
    text('progress',count+' of 6 right placements revealed');
    text('upper',q.upper===null?'Unknown':ps(q.upper)+' ps');
    text('lower',ps(q.lower)+' ps');
    const up=q.leader===null ? 'Unbounded':(Math.ceil(100000*(q.upper-q.lower)/q.lower)/1000).toFixed(3)+'%';
    text('loss',up);
    const left=q.active.length;
    text('headline',q.certified ? label(q.leader)+' is optimal' : (count ? label(q.leader)+' leads so far':'Start with '+label(order[0])));
    text('explain',!count?
      'A second placement can make a circuit slower. Reveal the suggested cost or choose any row.':
      q.certified ? 'No remaining placement can beat '+ps(q.upper)+' ps. '+(q.gap===0?'A tie is possible.':'') :
      left+(left===1?' circuit could still win.':' circuits could still win.')+' The next suggested check is '+label(q.next)+'.');
    const threshold=2*radius();
    let note='A unique lead must exceed '+threshold+' ps. Each missing period may be any positive value.';
    if(count && !q.certified)note='The current cost exceeds the lower bound by '+ps(-q.gap)+' ps.';
    if(q.certified){
      note=q.strict?'The gap is at least '+ps(q.gap)+' ps. It exceeds '+threshold+' ps, twice the assumed error.':
        (q.marginNext!==null?'A lead above '+threshold+' ps is still uncertain. Check '+label(q.marginNext)+' before stopping.':
        'A unique lead above '+threshold+' ps cannot be established from these pairs.');
    }
    text('sensitivity',note);
    $('marginCall').hidden=!ready||q.marginNext===null;
    if(q.marginNext!==null)text('marginCall','Check '+label(q.marginNext)+' for the margin');
    text('eligibility',t.status==='qualified_model'?'':'Diagnostic only. This function failed a routing screen.');
    text('floorNote',q.certified?'Further reveals test the margin or expose ties.':'Each left period bounds the slower placement from below.');
    $('next').disabled=q.next===null;
    text('next',q.next===null?'Optimality proved':'Reveal '+label(q.next));
    $('undo').disabled=$('reset').disabled=count===0;
    $('reveal').disabled=count===ids.length;
    if(ready){
      const [needed,survives]=t.stability[radius()];
      text('specific',formula(t)+' needs at least '+t.minimum+' right-side '+(t.minimum===1?'query':'queries')+' for optimality and '+needed+' in total to settle stability at ±'+radius()+' ps. '+(survives?'The lead survives.':'The lead is too small.'));
    }
    if(!ready){
      text('progress',count+' of '+(6-t.unavailable.length)+' usable right placements revealed');
      text('headline','No certificate');
      text('explain','Signed has an incomplete resistor network on the right. The rejected delay is withheld. Both policies stopped at this request.');
      text('loss','Unavailable');
      text('sensitivity','The remaining periods can be inspected individually. They cannot establish a six-way winner.');
      text('eligibility','Open “Why one decision is missing” to trace the affected wire.');
      text('floorNote','Periods shown here are diagnostic.');
      $('next').disabled=true;text('next','Unavailable');
      $('reveal').disabled=count===ids.length-t.unavailable.length;
      text('specific',formula(t)+' remains unresolved. Its complete-case row is excluded.');
    }
    try {
      const query=new URLSearchParams({task:t.id,ps:radius(),policy:$('policy').value,seen:[...revealed.keys()].join('')});
      history.replaceState(null,'','#'+query);
    }catch{ /* A local reader can disable history updates. */ }
  }

  function aggregate() {
    const complete=$('cohort').value==='complete',m=ui.matched,r=m.resources;
    const s=complete?{minimum:r.exact_minimum,first:r.priorities.baseline.calls,fitted:r.priorities.learned.calls,strict:r.robust_when_all_seen,rules:m.rules,switches:ui.stats.switches}:ui.stats;
    const n=complete?r.groups:ui.tasks.length,all=6*n;
    text('sampleNote',complete?
      'The secondary comparison includes '+n+' functions with all twelve placements checked. One function failed. Selecting complete cases can favor easier designs.':
      'The locked 51-function table includes one rejected delay. All counts and regrets below are diagnostic calculations with that delay. They cannot certify all 51 choices.');
    const bars=[['Minimum with hindsight',s.minimum],['Shortest left first',s.first],['Predicted worst first',s.fitted],['Full second sweep',all]];
    const ext=ui.margins[radius()];
    if(complete)bars.splice(3,0,['Minimum including stability',ext.minimum]);
    $('calls').innerHTML=bars.map(([k,v])=>'<div><div class="line"><span>'+k+'</span><strong>'+v+'</strong></div><div class="bar" aria-hidden="true"><i style="width:'+(100*v/all)+'%"></i></div></div>').join('');
    text('totals',complete?
       'Both rules used the same '+r.union_executed+' queries after '+all+' initial routes. At ±'+radius()+' ps, '+ext.positive+' of '+n+' winners withstand the error. Settling every lead costs at least '+ext.minimum+' queries in a replay. The two orders use '+ext.baseline+' and '+ext.learned+'.':
       'The summed counts use all estimates, including the rejected one. The stability study is restricted to the checked set.');
    const names={baseline:'Shortest left',learned:'Learned',ideal:'Pre-placement',fpga:'FPGA',direct:'Direct',binary:'Binary',signed:'Signed',skew:'Skew',shared:'Shared',joint:'Joint'};
    const html=Object.entries(names).map(([k,name])=>{
      const r=s.rules[k];return '<tr><th scope="row">'+name+'</th><td>'+r.best+'</td><td>'+pct(r.mean_pct)+'</td><td>'+pct(r.worst_pct)+'</td></tr>';
    });
    $('rules').innerHTML=html.join('');
    text('studyNote','Best includes ties. Mean and worst show excess period before any right-side query. Learning changed '+s.switches+' of 51 initial choices. A correction can move a forecast without changing the winner.');
  }
  $('cohort').onchange=aggregate;
  $('radius').onchange=()=>{aggregate();draw()};
  $('marginCall').onclick=()=>{open(recommendation().marginNext);draw();if($('marginCall').hidden)$('radius').focus()};
  $('examine').onclick=()=>{$('task').value='k27x31';clear();$('task').focus();$('task').scrollIntoView({block:'center'})};
  function clear(){revealed.clear();draw()}
  $('task').onchange=clear;
  $('policy').onchange=clear;
  $('reset').onclick=clear;
  $('next').onclick=()=>{open(recommendation().next);draw()};
  $('undo').onclick=()=>{revealed.delete([...revealed.keys()].at(-1));draw()};
  $('reveal').onclick=()=>{ids.forEach(open);draw()};
  $('save').onclick=()=>{
    const lines=['task,method,left_typical_fs,right_typical_fs,target_fs,learned_fs,status,right_usable'];
    for(const t of ui.tasks)for(const i of ids)lines.push([t.id,methods[i],t.left[i],t.unavailable.includes(i)?'':t.right[i],t.unavailable.includes(i)?'':Math.max(t.left[i],t.right[i]),t.predicted[i],t.status,Number(!t.unavailable.includes(i))].join(','));
    const url=URL.createObjectURL(new Blob([lines.join('\n')+'\n'],{type:'text/csv;charset=utf-8'}));
    const a=document.createElement('a');
    a.href=url;a.download='paired-placements.csv';a.click();
    setTimeout(()=>URL.revokeObjectURL(url),2000);
  };
  const init=parameters.get('seen')||'';
  if(/^[0-5]{0,6}$/.test(init)) for(const i of init)open(Number(i));
  aggregate();draw();
})();
