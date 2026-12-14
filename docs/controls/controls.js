"use strict";
(() => {
  const { tasks, units, physical } = window.SV_CONTROLS;
  if (physical !== false || units !== "fs" || tasks.length !== 4) throw Error("Incorrect evidence");
  const id = s => document.getElementById(s);
  const counters = ["binary", "johnson"];
  const views = ["ff", "tt", "ss"];
  const title = { ff:"Fast", tt:"Typical", ss:"Slow", binary:"Binary", johnson:"Johnson" };
  const method = { direct:"Direct", select:"Carry-select", ripple:"Ripple", prefix:"Prefix", graph:"Graph" };
  const arms = [0,1,2,2,1,0];
  const shape = k => k === "binary" ? "circle" : "diamond";
  const marker = k => '<i aria-hidden="true" class="'+shape(k)+'"></i>';
  const ps = v => (v < 0 ? "−" : "") + (Math.abs(v) / 1000).toFixed(3);
  const sign = v => (v>0?"+":"") + ps(v);
  let selected = 0;
  let lane = 0;
  const form = () => ({
    mode: id("mode").value,
    corner: id("corner").value,
    radius: Number(id("radius").value)
  });
  function inspect(task, key, options) {
    const selectedViews = options.corner === "all" ? views : [options.corner];
    const byCorner = task[key][options.mode];
    const margin = options.radius * 2000;
    const readings = arms.map((_, i) => {
      const values = selectedViews.map(c => {
        const v = byCorner[c];
        const gap = v.lanes[i]-v.control;
        return { corner:c, candidate:v.lanes[i], control:v.control, reference:v.role,
          gap, clear:gap>margin };
      });
      return values.reduce((a,b)=>a.gap<=b.gap?a:b);
    });
    const comparisons = [1,2].map(index => {
      const pair = [index,5-index];
      if ([0,5,...pair].some(i => !readings[i].clear)) return "Control limit";
      const gaps = selectedViews.flatMap(c => {
        const values = byCorner[c].lanes;
        return [values[index]-values[0], values[5-index]-values[5]];
      });
      if (gaps.every(v => v < -margin)) return method[task.methods[index]];
      if (gaps.every(v => v > margin)) return "Direct";
      return "Unresolved";
    });
    return { readings, n:readings.filter(x=>x.clear).length, comparisons };
  }
  const collect = options => tasks.map(task => ({
    ...task, binary:inspect(task,"binary",options), johnson:inspect(task,"johnson",options)
  }));
  function button(text, position, label, pressed) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = text;
    b.setAttribute("aria-pressed",String(pressed));
    b.setAttribute("aria-label",label);
    b.dataset.index=position;
    return b;
  }
  function drawTasks(items) {
    id("tasks").replaceChildren(...items.map((t,i) => {
      const summary = counters.map(k => title[k]+" "+t[k].n+" of 6").join(", ");
      const b = button("task",i,t.name+", lanes clear, "+summary,i===selected);
      b.innerHTML='<strong>'+t.name+'</strong><span class="summary">'+marker("binary")+
        t.binary.n+'/6 <span aria-hidden="true">→</span> '+marker("johnson")+t.johnson.n+
        '/6</span><small>Lanes clear</small>';
      b.addEventListener("click", () => {
        selected=i;
        lane=0;
        render();
        id("tasks").children[i].focus({preventScroll:true});
      });
      return b;
    }));
  }
  function chart(task,options){
    const active=counters.flatMap(k=>task[k].readings.map(v=>v.gap));
    const extent=Math.max(200000,Math.ceil((Math.max(...active.map(Math.abs))+20000)/100000)*100000,
      2000*options.radius+30000);
    const pad=Math.ceil(extent/100000)*100000;
    const at=value=>50+50*value/pad;
    const board=id("comparison");
    board.style.setProperty("--zero","50%");
    board.style.setProperty("--boundary",at(options.radius*2000)+"%");
    board.innerHTML='<div class="axis"><span>Lane / recipe</span><span class="ruler"><span>−'+
      pad/1000+'</span><span>0</span><span>+'+pad/1000+'</span></span></div>';
    for (let i=0;i<6;i++) {
      const number=task.first+i;
      const name=method[task.methods[arms[i]]];
      const summary=counters.map(k=>title[k]+" "+sign(task[k].readings[i].gap)+" ps").join(", ");
      const b=button("lane",i,"Lane "+number+", "+name+", "+summary,i===lane);
      const x=counters.map(k=>at(task[k].readings[i].gap));
      const overlap=Math.abs(x[1]-x[0])<10;
      b.innerHTML='<span class="label"><b>'+number+'</b>'+name+'</span><span class="track" aria-hidden="true">'+
        '<em style="--low:'+Math.min(...x)+'%;--span:'+Math.abs(x[1]-x[0])+'%"></em>'+
        counters.map((k,j)=>'<i class="'+shape(k)+(overlap?" overlap":"")+'" style="--x:'+x[j]+'%"></i>').join("")+'</span>';
      b.title=summary;
      b.addEventListener("click", () => {
        lane=i;
        board.querySelectorAll("button").forEach((el,index)=>el.setAttribute("aria-pressed",String(index===lane)));
        detail(task,options);
      });
      board.append(b);
    }
  }
  function table(label,rows){
    return '<table aria-label="'+label+'"><thead><tr><th scope="col">'+rows[0][0]+'</th>'+
      counters.map(k=>'<th scope="col">'+marker(k)+title[k]+'</th>').join("")+'</tr></thead><tbody>'+
      rows.slice(1).map(r=>'<tr><th scope="row">'+r[0]+'</th><td>'+r[1]+'</td><td>'+r[2]+'</td></tr>').join("")+'</tbody></table>';
  }
  function detail(task,options){
    const readings=counters.map(k=>task[k].readings[lane]);
    const n=task.first+lane;
    const name=method[task.methods[arms[lane]]];
    id("laneTitle").textContent="Lane "+n+" · "+name;
    id("laneName").textContent=task.name+" · copy "+(lane<3?1:2);
    const quantities=[
      ["Corner", v=>title[v.corner]],
      ["Lane, ps",v=>ps(v.candidate)],
      ["Control, ps",v=>ps(v.control)],
      ["Gap, ps",v=>sign(v.gap)],
      ["Status",v=>v.clear?'<span class="pass">Clear</span>':'<span class="fail">Blocked</span>']
    ];
    id("detail").innerHTML=table("Lane "+n+" timing",[["Quantity",...counters],
      ...quantities.map(([text,apply])=>[text,...readings.map(apply)])]);
    const describe=r=>r==="counter"?"counter":r==="inputs"?"input storage":
      r.startsWith("capture_")?"reference "+Number(r.slice(-2)):"launch bank "+Number(r.slice(-2));
    id("lesson").textContent="The limiting control is the "+describe(readings[0].reference)+
      " on the original and the "+describe(readings[1].reference)+" on the revision. "+
      (options.corner==="all"?"Each column shows its own weakest corner.":"Only the selected corner is shown.");
  }
  function render(){
    const options=form();
    const items=collect(options);
    const t=items[selected];
    id("gap").textContent="Above "+(options.radius*2)+" ps";
    id("reading").value="±"+options.radius+" ps";
    id("radius").setAttribute("aria-valuetext","plus or minus "+options.radius+" picoseconds");
    for (const [name,k] of [["original","binary"],["revised","johnson"]]) {
      const total=items.filter(t=>t[k].n===6).length;
      id(name).textContent=total+" of 4 tasks";
    }
    drawTasks(items);
    id("chosen").textContent=t.name;
    chart(t,options);
    detail(t,options);
    id("winners").innerHTML=table("Candidate compared to direct synthesis",[["Alternative",...counters],
      ...[1,2].map((i)=>[method[t.methods[i]],...counters.map(k=>t[k].comparisons[i-1])])]);
  }
  function save(){
    const opts=form();
    const rows=["evidence,endpoint,view,radius_ps,task,lane,method,monitor,corner,control,period_fs,control_fs,gap_fs,clear"];
    for(const t of collect(opts)) for (const k of counters) {
      t[k].readings.forEach((v,i)=>rows.push(["asic_estimate",opts.mode,opts.corner,opts.radius,t.key,
        t.first+i,t.methods[arms[i]],k,v.corner,v.reference,v.candidate,v.control,v.gap,v.clear].join(",")));
    }
    const a=document.createElement("a");
    a.download="control-margins-"+opts.mode+"-"+opts.corner+"-"+opts.radius+"ps.csv";
    a.href=URL.createObjectURL(new Blob([rows.join("\r\n")+"\r\n"],{type:"text/csv"}));
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),2000);
  }
  id("radius").addEventListener("input",render);
  for (const k of ["corner","mode"]) id(k).addEventListener("change", render);
  id("reset").addEventListener("click",()=>{
    id("mode").value="held";id("corner").value="all";id("radius").value=25;
    selected=lane=0;render();
  });
  id("download").addEventListener("click",save);
  render();
})();
