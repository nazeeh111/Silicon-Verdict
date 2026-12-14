(() => {
  "use strict";
  const data=window.SV_READOUT, timing=window.SV_TIMING;
  if (data.physical!==false || data.units!=="fs" || data.rows.length!==8) throw Error("Wrong study");
  const id=k=>document.getElementById(k);
  const names={ff:"Fast",tt:"Typical",ss:"Slow"};
  const ps=value=>String(value/1000).replace("-","−");
  const signed=f=>(f>0?"+":"")+ps(f);
  let selected="sub_graph";
  const table=id("matrix");
  const buttonRefs=new Map();
  for(const row of data.rows) {
    const button=document.createElement("button");
    button.type="button";
    button.id=row.case;
    button.className="columns experiment";
    button.innerHTML="<span>"+row.task+"</span><span>"+row.alternative+"</span><strong></strong>";
    button.addEventListener("click",()=>{selected=row.case;render()});
    buttonRefs.set(row.case,button);
    table.append(button);
  }

  function plot(row,p,c,d) {
    const host=id("plot");
    const series=p.lanes.map((v,i)=>({
      title:"Lane "+v,label:i<2?"Direct":row.alternative,from:p.sdf[c][i][0],to:p.sdf[c][i][1],dot:p.sta[c][i]
    }));
    series.push({title:"Control",label:"Ceiling",from:p.controlSdf[c],to:p.controlSdf[c],dot:p.controlSta[c]});
    const raw=series.flatMap(s=>[s.from,s.to,s.dot]);
    const step=(Math.max(...raw)-Math.min(...raw))>1500000?250000:100000;
    const lo=Math.floor((Math.min(...raw)-30000)/step)*step;
    const hi=Math.ceil((Math.max(...raw)+30000)/step)*step;
    const percent=x=>100*(x-lo)/(hi-lo)+"%";
    const markers=d.literal?'<i class="shade" style="left:'+percent(d.lower)+';right:'+100*(hi-d.upper)/(hi-lo)+'%"></i>':"";
    const axis='<div class="row axis"><span>Required</span><div class="rule"><span>'+ps(lo)+'</span><span>'+ps((hi+lo)/2)+'</span><span>'+ps(hi)+'</span></div><span>Period · ps</span></div>';
    host.innerHTML=axis+series.map(s=>{
      const range=ps(s.from)+(s.from===s.to?"":"–"+ps(s.to));
      return '<div class="row channel"><div><b>'+s.title+'</b><small>'+s.label+'</small></div>'+
        '<div class="rail" aria-hidden="true">'+markers+
        '<i class="range" style="left:'+percent(s.from)+';right:'+100*(hi-s.to)/(hi-lo)+'%"></i>'+
        '<i class="point" style="left:'+percent(s.dot)+'"></i></div>'+
        '<div class="numbers"><span><span class="sr">SDF </span>'+range+'</span><small><span class="sr">OpenSTA </span>'+ps(s.dot)+'</small></div></div>';
    }).join("");
  }

  function windows(v,c) {
    id("windows").innerHTML=timing.corners.map(view=>{
      const detail=v.details[view];
      const reason=detail.pass?"Clears both":detail.literal?"Control fails":"No opening";
      return '<button type="button" id="show-'+view+'" aria-pressed="'+(view===c)+'">'+
        '<span class="line"><b>'+names[view]+'</b><small class="'+(detail.pass?"yes":"no")+'">'+reason+'</small></span>'+
        '<strong>'+(detail.literal?ps(detail.lower)+' – '+ps(detail.upper)+' ps':'No shared period')+'</strong>'+
        '<small>'+(detail.literal?'Half width '+ps((detail.upper-detail.lower)/2)+' ps':'Gap '+signed(Math.min(detail.H,detail.W))+' ps')+'</small></button>';
    }).join("");
    for(const view of timing.corners)id("show-"+view).addEventListener("click",()=>{
      id("corner").value=view;render();id("show-"+view).focus({preventScroll:true});
    });
  }

  function forecast(row,p,method,c) {
    const host=id("forecast");
    host.hidden=!(row.predictions&&method==="executed");
    if(host.hidden){host.textContent="";return}
    const d=row.predictions[c], t=d.bits;
    host.innerHTML='<div><h3>Frozen readout predictions at ±25 ps</h3>'+
      '<p class="note">At '+d.period_ps+' ps in the '+names[c].toLowerCase()+' corner, the three rules predict these values for bit '+p.bit+
      '. These forecasts stay fixed when you change uncertainty.</p></div>'+
      '<table><thead><tr><th>Rule</th>'+p.lanes.map(l=>'<th>Lane '+l+'</th>').join("")+'</tr></thead><tbody>'+
      [["Guarded limit",t.guarded],["D arrival",t.arrival],["All new",t.all_new]].map(([name,bits])=>
      "<tr><th>"+name+"</th>"+bits.map((x,i)=>'<td class="'+(x!==t.guarded[i]?"diff":"")+'">'+x+'</td>').join("")+"</tr>").join("")+
      "</tbody></table>";
  }

  function render() {
    const method=id("method").value, c=id("corner").value, r=Number(id("radius").value);
    id("amount").textContent="±"+r+" ps";
    let total=0;
    for(const row of data.rows) {
      const val=timing.assess(row.probes[method],r);
      total+=Number(val.pass);
      const current=buttonRefs.get(row.case);
      current.setAttribute("aria-pressed",String(selected===row.case));
      const label=current.querySelector("strong");
      label.textContent=signed(val.least-r*2000);
      label.className=val.pass?"yes":"no";
      current.setAttribute("aria-label",row.task+" versus "+row.alternative+", "+label.textContent+" ps margin, "+(val.pass?"qualifies":"blocked"));
    }
    id("count").textContent=total+" of 8 clear both timing models at all corners";
    const row=data.rows.find(x=>x.case===selected);
    const p=row.probes[method];
    const v=timing.assess(p,r);
    const [a,b,x,y]=p.input;
    id("title").textContent=row.task+" · Direct and "+row.alternative;
    id("stimulus").textContent="(A, B) changes from ("+a+", "+b+") to ("+x+", "+y+"). Observe bit "+p.bit+". "+(p.direct?"Direct":row.alternative)+" is predicted faster.";
    const outcome=id("outcome");
    outcome.textContent=v.pass?"Qualifies":"Blocked";
    outcome.className=v.pass?"yes":"no";
    id("control").textContent=signed(v.H)+" ps";
    id("separation").textContent=signed(v.W)+" ps";
    id("need").textContent="> "+2*r+" ps";
    const limiting=v.limiting.map(k=>names[k]).join(" and ");
    const reason=v.pass?"A guarded interval exists in each corner.":v.literal?
      "The open periods fail the additional control requirement.":v.H<=2*r*1000&&v.W<=2*r*1000?"Both required gaps fail.":v.W<=2*r*1000?"The two recipes lack enough separation.":"The active controls leave too little room.";
    id("meaning").textContent=reason+" "+limiting+" limits the margin across the three corners. Gaps above show the worst cases.";
    plot(row,p,c,v.details[c]); windows(v,c); forecast(row,p,method,c);
  }
  id("method").addEventListener("change",render);
  id("corner").addEventListener("change",render);
  id("radius").addEventListener("input",render);
  id("reset").addEventListener("click",()=>{
    selected="sub_graph";id("method").value="executed";id("radius").value=25;id("corner").value="ff";render();
  });
  id("download").addEventListener("click",()=>{
    const r=Number(id("radius").value), a=document.createElement("a");
    const url=URL.createObjectURL(new Blob([timing.csv(data,r)],{type:"text/csv;charset=utf-8"}));
    a.href=url;a.download="four-lanes-"+r+"ps.csv";document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  });
  render();
})();
