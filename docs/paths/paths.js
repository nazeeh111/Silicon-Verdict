"use strict";
(() => {
  const data = window.SV_PATHS;
  const $ = id => document.getElementById(id);
  const ns = ps => (ps / 1000).toFixed(3);
  const title = text => text[0].toUpperCase() + text.slice(1);
  const ln = n => String(n).padStart(2, "0");
  let lane = 10, mode = "static", path = [];
  const canvas = $("chip"), ctx = canvas.getContext("2d");
  const bg = document.createElement("canvas");
  bg.width = canvas.width;
  bg.height = canvas.height;
  function rect(index) {
    const [x,y,w] = data.cells[index];
    return [x / 200, canvas.height - (y + 3780) / 200, w / 200, 3780 / 200];
  }
  const backdrop = bg.getContext("2d");
  backdrop.fillStyle = "#0a1f33";
  backdrop.fillRect(0, 0, bg.width, bg.height);
  data.cells.forEach((area, i) => {
    const [x,y,w,h] = rect(i);
    backdrop.fillStyle = ["#27465f","#3d7187","#36586e","#30485f"][area[3]];
    backdrop.fillRect(x+.6, y+.7, w-1.2, h-1.4);
  });
  function draw(){
    const pos = +$("step").value;
    ctx.drawImage(bg,0,0);
    ctx.beginPath();
    path.forEach((id, i) => {
      const [x,y,w,h] = rect(id);
      if (!i) ctx.moveTo(x+w/2,y+h/2);
      else ctx.lineTo(x+w/2,y+h/2);
    });
    ctx.lineJoin = "round";
    ctx.strokeStyle = "#0d162e";
    ctx.lineWidth = 10;
    ctx.stroke();
    ctx.lineWidth = 5;
    ctx.strokeStyle = "#ffc660";
    ctx.stroke();
    path.forEach((id,i)=>{
      const [x,y,w,h] = rect(id);
      ctx.fillStyle = i === pos ? "#fff" : "#ffbf57";
      ctx.fillRect(x+1, y+1, w-2, h-2);
    });
    const [x,y,w,h] = rect(path[pos]);
    ctx.beginPath();
    ctx.arc(x+w/2,y+h/2,Math.max(w/2+4,21),0,Math.PI*2);
    ctx.lineWidth=5;
    ctx.strokeStyle="#fff";
    ctx.stroke();
    const [name,kind]=data.labels[path[pos]];
    const role = pos === 0 ? "Launch" : pos === path.length-1 ? "Capture" : "Gate " + pos;
    $("cellLabel").textContent=role+" · "+name+" · "+kind;
    $("cellCount").textContent=(pos+1)+" / "+path.length;
    $("step").setAttribute("aria-valuetext",$("cellLabel").textContent);
    canvas.setAttribute("aria-label","Lane "+lane+", "+path.length+" cell path. "+$("cellLabel").textContent);
  }
  function render(){
    const corner = data.corners[$("corner").value], add = $("function").value === "add";
    const lanes = add ? [2,3,4,5,6,7] : [8,9,10,11,12,13];
    const periods = [corner.control, ...lanes.map(n=>corner.lanes[n].period)];
    const lo = Math.floor((Math.min(...periods)-40)/100)*100;
    const hi = Math.ceil((Math.max(...periods)+40)/100)*100;
    const point = p => ((p-lo)*100/(hi-lo)).toFixed(4)+"%";
    $("limit").textContent=ns(corner.control)+" ns";
    const group=$("comparison");
    group.style.setProperty("--limit",point(corner.control));
    group.replaceChildren();
    lanes.forEach(n=>{
      const entry = corner.lanes[n], button=document.createElement("button");
      button.className="lane";
      button.setAttribute("aria-pressed", String(n===lane));
      button.id="lane-"+n;
      button.style.setProperty("--time",point(entry.period));
      button.innerHTML='<span class="id">'+ln(n)+'</span><span>'+title(entry.name)+'</span><span class="track" aria-hidden="true"></span><output>'+ns(entry.period)+'</output>';
      button.setAttribute("aria-label","Lane "+n+", "+entry.name+", "+ns(entry.period)+" ns"+(entry.blocked?", control censored":""));
      button.addEventListener("click",()=>{
        lane=n;
        render();
        $("lane-"+n).focus({preventScroll:true});
      });
      group.append(button);
    });
    const axis=document.createElement("div");
    axis.className="axis";
    axis.innerHTML="<span>"+ns(lo)+"</span><span>"+ns(hi)+"</span>";
    group.append(axis);
    const current=corner.lanes[lane], w=current.witness[+$("endpoint").value];
    $("lane-title").textContent="Lane "+ln(lane)+" · "+title(current.name);
    const a=$("decision");
    a.classList.toggle("blocked",current.blocked);
    const delta = Math.round(Math.abs(current.period-corner.control));
    a.innerHTML=current.blocked?
      "<strong>Control censored · Lane "+ln(lane)+"</strong>The counter needs "+delta+" ps longer. A failed sweep cannot isolate this circuit at the predicted limit.":
      "<strong>Static margin · "+delta+" ps</strong>This lane needs a longer period than the counter. Delivered pulses and all controls still need independent checks.";
    const [a0,b0,a1,b1]=w.operand;
    const output=(a,b)=>((add?a+b:3*a+5*b)&255);
    const block=(name,v,t)=>"<div><small>"+name+"</small><b>"+v+" → "+t+"</b></div>";
    $("stimulus").innerHTML='<div class="numbers">'+block("Operand A",a0,a1)+block("Operand B",b0,b1)+block("Output",output(a0,b0),output(a1,b1))+
      '</div><p>Flip '+(w.bit<8?"A":"B")+'['+(w.bit%8)+'] to make output bit '+w.output+' '+w.edge+'. This path scores <b>'+ns(w.period[0])+'–'+ns(w.period[1])+' ns</b> under the delay tables.</p>';
    $("unresolved").textContent="The single-transition test traced "+(100*current.certified/current.total).toFixed(1)+
      "% of changed output bits. "+(current.total-current.certified).toLocaleString("en-US")+" changes remain unresolved.";
    for (const value of ["static","directed"]) $(value).setAttribute("aria-pressed",String(mode===value));
    path=mode==="static" ? current.path : w.path;
    $("step").max=path.length-1;
    $("step").value=0;
    draw();
  }
  $("step").addEventListener("input",draw);
  $("function").addEventListener("change",()=>{lane=$("function").value==="fir35"?10:2; render();});
  $("corner").addEventListener("change",render);
  $("endpoint").addEventListener("change",()=>{mode="directed";render();});
  for(const value of ["static","directed"]) $(value).addEventListener("click",()=>{mode=value;render();});
  render();
})();
