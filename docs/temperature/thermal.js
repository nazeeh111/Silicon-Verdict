"use strict";
function thermalStudy(doc, temp, rule, group) {
  const panel=doc.experiments[temp]?.[rule];
  const data=panel?.boards[group];
  if(!data || data.length!==25 || doc.measured_project_boards!==0)throw Error("Missing external study");
  const ranked=data.slice().sort((x,y)=>x[4]-y[4]||x[0]-y[0]);
  const sum=k=>data.reduce((v,row)=>v+row[k],0);
  const local=doc.experiments[temp].local.boards[group].reduce((v,row)=>v+row[5],0);
  const [errors,changed,wins,losses,flips,strict]=[5,6,7,8,9,10].map(sum);
  if (errors!==local-wins+losses || strict>sum(1) || changed<wins+losses)throw Error("Invalid decision counts");
  return {ranked,errors,changed,wins,losses,flips,strict,local,total:sum(1),delta:sum(4)/25,baseline:sum(3)/25,cost:sum(2)/25,
    better:ranked.filter(r=>r[4]<0).length,worse:ranked.filter(r=>r[4]>0).length,limits:group==="all"?panel.limits:null};
}
if(typeof module!=="undefined")module.exports={thermalStudy};
if(typeof document!=="undefined"){
 const get=id=>document.getElementById(id);
 const write=(k,text)=>{get(k).textContent=text;};
 const label=x=>Math.abs(x).toLocaleString("en-US",{minimumFractionDigits:3,maximumFractionDigits:3});
 const signed=x=>(x<0?"−":x>0?"+":"")+label(x);
 const color=x=>x<0?"less":x>0?"more":"same";
 const count=n=>n.toLocaleString("en-US");
 const budget={
   always_a:"Always choose the first pair without any timing information.",
   local:"The baseline uses only the same board’s 25 °C readings.",
   donor:"Use the median target count at each position on the 25 training boards. This rule has no test-board data.",
   scaled:"Scale each local 25 °C reading by the median target-to-25 °C ratio at the same position on the training boards.",
   nearer:"This comparison uses the same test board at 45 °C. It has a different measurement budget."
 };
 let selected=1;
 function choose(row){
   selected=row[0];
   for(const b of get("bars").children)b.setAttribute("aria-pressed",String(Number(b.dataset.index)===selected));
   write("name","Board "+selected);
   get("individual").className=color(row[4]);
   write("individual",signed(row[4])+" ppm");
   write("detail","Loss changed from "+label(row[3])+" to "+label(row[2])+" ppm. The rule changed "+row[6]+" of "+count(row[1])+" choices, fixing "+row[7]+" and worsening "+row[8]+".");
 }
 function render(){
   const target=get("degree").value,group=get("layout").value;
   const extra=get("method").querySelector('[value="nearer"]');
   if(target!=="55" && get("method").value==="nearer")get("method").value="scaled";
   extra.disabled=target!=="55";
   const method=get("method").value;
   const d=thermalStudy(TEMPERATURE,target,method,group);
   write("headline","Mean change at "+target+" °C");
   write("delta",signed(d.delta)+" ppm");
   get("delta").className=color(d.delta);
   write("reference",label(d.baseline)+" ppm");
   write("cost",label(d.cost)+" ppm");
   write("errors",count(d.errors)+" of "+count(d.total));
   write("flips",count(d.flips)+" of "+count(d.strict));
   write("key",d.better+" better · "+d.worse+" worse · "+(25-d.better-d.worse)+" tied");
   write("changed","Compared with "+count(d.local)+" errors using local 25 °C, the selected rule changed "+count(d.changed)+" choices. It fixed "+count(d.wins)+", made "+count(d.losses)+" worse and switched between equal outcomes "+count(d.changed-d.wins-d.losses)+" times.");
   write("budget",budget[method]);
   write("range",d.limits?"95% paired resampling range from "+signed(d.limits[0])+" to "+signed(d.limits[1])+" ppm.":"One configuration selected. The planned resampling range applies to the four-configuration mean.");
   const largest=Math.max(.001,...d.ranked.map(row=>Math.abs(row[4])));
   const unit=10**Math.floor(Math.log10(largest));
   const scale=unit*Math.ceil(largest/unit*2)/2;
   write("min",signed(-scale)+" ppm");write("max",signed(scale)+" ppm");
   const panel=get("bars");panel.replaceChildren();
   for(const row of d.ranked) {
     const b=document.createElement("button"),bar=document.createElement("span");
     b.type="button";b.className=color(row[4]);b.dataset.index=String(row[0]);
     b.title="Board "+row[0]+" · "+signed(row[4])+" ppm";
     b.setAttribute("aria-label",b.title);
     bar.style.width=String(Math.abs(row[4])/scale*50)+"%";
     bar.style[row[4]<0?"right":"left"]="50%";
     b.addEventListener("click",()=>choose(row));b.addEventListener("focus",()=>choose(row));
     b.append(bar);panel.append(b);
   }
   choose(d.ranked.find(row=>row[0]===selected));
   get("other").replaceChildren();
   for(const t of [5,15,35,45,55]){
     if(method==="nearer" && t!==55)continue;
     const r=thermalStudy(TEMPERATURE,String(t),method,group);
     const b=document.createElement("button"),strong=document.createElement("b"),text=document.createElement("small");
     b.setAttribute("aria-pressed",String(String(t)===target));b.type="button";
     strong.className=color(r.delta);strong.textContent=signed(r.delta)+" ppm";
     text.textContent=r.better+" better / "+r.worse+" worse";
     b.append(t+" °C",strong,text);
     b.onclick=()=>{get("degree").value=String(t);render();get("degree").focus({preventScroll:true});};
     get("other").append(b);
   }
   get("study").hidden=false;
 }
 for(const name of ["degree","method","layout"])get(name).addEventListener("change",render);
 get("reset").addEventListener("click",()=>{selected=1;for(const name of ["degree","method","layout"])get(name).selectedIndex=0;render();});
 render();
}
