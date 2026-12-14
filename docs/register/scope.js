"use strict";

function applyScope(data) {
  if (data.physical !== false || data.scope !== "reduced_circuit_simulation" ||
      Object.keys(data.records).length !== 30) throw new Error("Trace provenance");
  const byId = id => document.getElementById(id);
  const content = (id, text) => { byId(id).textContent = text; };
  const el = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const svg = byId("plot"), cursor = byId("cursor");
  const fixed = (v,n=2) => String(Number(v.toFixed(n))).replace("-","−");
  const delta = fs => (fs > 0 ? "+" : "") + fixed(fs / 1000,3) + " ps";
  const name = arm => arm === "conventional" ? "Prefix" : "Graph";
  const high = ["CLK","D","Q"];
  const colors = ["#9acfef","#ffbd82","#70ebcf"];
  const rules = {guarded:"Guarded",arrival:"Arrival",all_new:"All new"};
  let current, selected = 0, span = 1200, samples, mark, dots, xPos, yPos, box, step;
  let selectedTime = 0;
  function history() {
    const channels = current.lanes, bits = channels.map(p=>p.bit);
    const changed = bits.filter(x=>x===current.new).length;
    const split = bits[0]!==bits[1] || bits[2]!==bits[3];
    const scored = ["center","fine"].includes(current.condition);
    content("copies",bits.join(" ")+"   ·   Bit 7");
    content("verdict",split?"Copies split":(changed===4?"All new":changed===0?"All old":"Designs separate"));
    byId("verdict").dataset.split = String(split);
    content("setup","A = 0. Bit 7 changes from "+current.old+" to "+current.new+
      ". The two active clock edges are "+current.period_ps+" ps apart at the input.");
    byId("receipt").href="https://github.com/nazeeh111/Silicon-Verdict/tree/"+current.source+"/audit/transient/reports/aperture";
    const container = byId("forecasts");
    container.replaceChildren();
    const line = (items, values) => {
      const row = el("div", undefined, "rule");
      for (const [i,item] of items.entries()) {
        const error=values&&i>=1&&i<=4&&bits[i-1]!==item;
        const x=el("span",item,error?"different":undefined);
        if (error) x.setAttribute("aria-label",String(item)+", differs from simulated Q");
        row.append(x);
      }
      container.append(row);
    };
    line(["Rule",...channels.map(q=>"L"+q.lane),"Matches"]);
    if (scored) {
      for (const [key,label] of Object.entries(rules)) {
        const arr=current.predictions[key];
        line([label,...arr,arr.filter((x,i)=>x===bits[i]).length+" / 4"],true);
      }
      content("policy","Predictions were frozen before simulation. Highlighted values differ from the stored bit. The finer solution checks the same midpoint and adds no second score.");
    } else {
      content("policy",current.condition === "shift" ?
        "This shorter period tests sensitivity to the 250 ps allowance. The three forecasts apply only at the midpoint." :
        "The wide interval checks whether every copy can capture the new bit. Both initialization settings must agree for a midpoint to qualify.");
      if (current.condition!=="shift") line(["Control",...Array(4).fill(current.new),changed+" / 4"],true);
    }
    line(["Stored Q",...bits,""]);
  }
  function describe() {
    const lane=current.lanes[selected];
    const which=selected<2?"Direct":name(current.arm);
    const timing=lane.D_fs<0 ? fixed(-lane.D_fs/1000)+" ps before" :
          lane.D_fs===0 ? "at" : fixed(lane.D_fs/1000)+" ps after";
    content("title",which+" · Lane "+lane.lane);
    content("question","D reached half supply "+timing+" the local clock. Q "+
            (lane.bit===current.old ? "kept the old bit (" : "stored the new bit (")+lane.bit+").");
    const outside = Math.abs(lane.D_fs)>1000*span;
    content("description",(outside?"D crosses outside this time range. ":"")+
      "Time in ps. Each row spans 0 to "+fixed(current.supply_mv/1000)+" V. The dashed line marks capture.");
    for (const [i,n] of [...byId("channels").children].entries())
      n.setAttribute("aria-pressed",String(i===selected));
    for (const id of ["full","zoom"]) byId(id).setAttribute("aria-pressed",String(span===(id==="full"?1200:240)));
  }
  function pick(index) {
    const p=samples[index];
    selectedTime=p[0]/1000;
    cursor.value=String(index);
    content("relative", delta(p[0]));
    const x=xPos(selectedTime);
    mark.setAttribute("x1",x);
    mark.setAttribute("x2",x);
    const readings=[];
    for(let i=0;i<3;i++) {
      const voltage=p[i+1]/10000;
      const display=fixed(voltage,4)+" V";
      content(["clk","input","output"][i],display);
      readings.push(high[i]+" "+display);
      dots[i].setAttribute("cx",x);
      dots[i].setAttribute("cy",yPos(i,p[i+1]));
    }
    cursor.setAttribute("aria-valuetext",delta(p[0])+", "+readings.join(", "));
  }
  function nearest(t) {
    let best=0;
    for(let i=1;i<samples.length;i++) {
      if(Math.abs(samples[i][0]-t*1000)<Math.abs(samples[best][0]-t*1000)) best=i;
    }
    return best;
  }
  function plot() {
    if (!current || !byId("graphic").clientWidth) return;
    describe();
    box=byId("graphic").clientWidth;
    const height = box<400?238:266;
    const start=35,stop=box-19,base=16,bottom=height-30;
    step=(bottom-base)/3;
    xPos = t=>start+(t+span)*(stop-start)/(2*span);
    yPos = (i,raw)=>base+(i+1)*step-10-raw*(step-20)/(current.supply_mv*10);
    svg.replaceChildren();
    svg.setAttribute("viewBox","0 0 "+box+" "+height);
    svg.style.height=height+"px";
    const draw=(tag,attrs,text)=>{
      const n=document.createElementNS("http://www.w3.org/2000/svg",tag);
      for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);
      if(text!==undefined)n.textContent=text;
      svg.append(n);
      return n;
    };
    const vline=(t,color,dash="")=>draw("line",{x1:xPos(t),x2:xPos(t),y1:base,y2:bottom,stroke:color,"stroke-dasharray":dash});
    const count=box<600?4:8;
    for(let i=0;i<=count;i++){
      const t=(2*i/count-1)*span;
      if(t)vline(t,"#304358");
      draw("text",{x:xPos(t),y:bottom+20,fill:"#ccdaed","text-anchor":"middle"},fixed(t,0));
    }
    samples=current.lanes[selected].points.filter(row=>Math.abs(row[0])<=1000*span);
    for(let i=0;i<3;i++) {
      for(const f of [0,.5,1]) {
        const y=yPos(i,f*10*current.supply_mv);
        draw("line",{x1:start,x2:stop,y1:y,y2:y,stroke:f===.5?"#45566b":"#2b4056","stroke-dasharray":f===.5?"2 5":""});
      }
      draw("text",{x:0,y:base+(i+.5)*step+4,fill:colors[i],"font-weight":"600"},high[i]);
      const points=samples.map(p=>xPos(p[0]/1000).toFixed(3)+","+yPos(i,p[i+1]).toFixed(3)).join(" ");
      draw("polyline",{points,fill:"none",stroke:colors[i],"stroke-width":2,"stroke-linejoin":"round"});
    }
    vline(0,"#f0f6ff","4 4");
    mark=vline(0,"#ffda92");
    dots=colors.map(color=>draw("circle",{r:4,fill:color,stroke:"#132334","stroke-width":1.5}));
    cursor.max=String(samples.length-1);
    pick(nearest(selectedTime));
  }
  function update() {
    current=data.records[["arm","corner","test"].map(k=>byId(k).value).join("/")];
    const target=byId("channels");
    target.replaceChildren();
    current.lanes.forEach((lane,i)=>{
      const n=el("button",undefined,"channel");
      n.type="button";
      const kind=i<2?"Direct":name(current.arm);
      const label=el("span",kind);
      label.append(el("small","Lane "+lane.lane));
      n.dataset.old=String(lane.bit===current.old);
      n.append(label,el("span",delta(lane.D_fs),"timing"),el("span",lane.bit,"bit"));
      n.setAttribute("aria-label",kind+" lane "+lane.lane+", D versus clock "+delta(lane.D_fs)+", Q "+lane.bit);
      n.addEventListener("click",()=>{selected=i;selectedTime=0;plot();});
      target.append(n);
    });
    history();
    selectedTime=0;
    plot();
  }
  const setSpan = n=>{span=n;selectedTime=0;plot();};
  byId("full").addEventListener("click",()=>setSpan(1200));
  byId("zoom").addEventListener("click",()=>setSpan(240));
  cursor.addEventListener("input",()=>pick(Number(cursor.value)));
  function probe(e){
    const r=svg.getBoundingClientRect();
    const x=(e.clientX-r.left)*box/r.width;
    pick(nearest((x-xPos(0))*span/(xPos(span)-xPos(0))));
  }
  svg.addEventListener("pointermove",e=>{if(e.pointerType==="mouse"||e.buttons)probe(e)});
  svg.addEventListener("pointerdown",probe);
  for(const key of ["arm","corner","test"])byId(key).addEventListener("change",update);
  byId("reset").addEventListener("click",()=>{
    for (const id of ["arm","corner","test"])byId(id).selectedIndex=0;
    selected=0;
    span=1200;
    update();
  });
  byId("save").addEventListener("click",()=>{
    const rows=["lane,relative_fs,clock_100uV,D_100uV,Q_100uV"];
    for(const lane of current.lanes)for(const point of lane.points)
      rows.push([lane.lane,...point].join(","));
    const url=URL.createObjectURL(new Blob([rows.join("\n")+"\n"],{type:"text/csv"}));
    const a=el("a");
    a.href=url;
    a.download=[current.arm,current.corner,current.condition,"simulation"].join("-")+".csv";
    a.click();
    setTimeout(()=>URL.revokeObjectURL(url),2000);
  });
  byId("interactive").hidden=false;
  update();
  new ResizeObserver(plot).observe(byId("graphic"));
}
applyScope(window.SV_REGISTER);
