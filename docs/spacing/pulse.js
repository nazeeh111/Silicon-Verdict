"use strict";

const rules = ["midpoint","scale","subtract"];
const ruleNames = ["Midpoint","Scale","−250 ps"];
const laneNames = ["Direct 2","Direct 7","Prefix 3","Prefix 6"];
function summarize(row, rule, solution) {
  if (!rules.includes(rule) || !["center","fine"].includes(solution)) throw Error("Unknown condition");
  const test = row.cases[rule], wave = test.crossings[solution];
  const correct = test.captured.map((b,i)=>b===row.target[i]);
  const split = test.captured[0]!==test.captured[1] || test.captured[2]!==test.captured[3];
  const matches=correct.filter(Boolean).length;
  const lateCapture=wave.fs.map((d,i)=>d<0 && test.captured[i]===row.old);
  return {test,wave,correct,split,matches,lateCapture};
}

function drawTrial(doc) {
  const get=id=>document.getElementById(id);
  const make=(name,text="")=>{const tag=document.createElement(name); tag.textContent=text; return tag;};
  const put=(id,text)=>get(id).textContent=text;
  const input=r=>r.input==="stored"?"Stored":"Active";
  const label=r=>input(r)+" · "+r.view.toUpperCase();
  const fmt=(n,places=2)=>(n<0?"−":n>0?"+":"")+Math.abs(n).toFixed(places);
  const coreName=(row,rule)=>label(row)+" · "+ruleNames[rules.indexOf(rule)];
  const buttons=[];
  let current=4, method="subtract";
  if (doc.evidence!=="reduced_circuit_simulation"||doc.rows.length!==6) throw Error("Invalid simulation evidence");
  function render() {
    const row=doc.rows[current], solver=get("solver").value;
    const {test,wave,correct,split,matches,lateCapture}=summarize(row,method,solver);
    buttons.forEach(({index,key,button})=>button.setAttribute("aria-pressed",String(current===index&&method===key)));
    put("selection",coreName(row,method));
    put("selected","Target "+row.target.join("")+" · Stored "+test.captured.join("")+" · "+matches+" of 4 bits match");
    put("result",split?"Copies split":matches===4?"Matched":"All old");
    get("result").classList.toggle("warn",matches!==4);
    put("period",test.ps+" ps");
    put("margin",fmt(test.slack2/2000,4).replace(/\.?0+$/,"")+" ps");
    get("margin").classList.toggle("warn",test.slack2<=0);
    const limits=row.window_fs.map(v=>v/1000);
    const guard=test.failed.some(x=>x.includes("control"))?"Data and control margins lost.":
      test.failed.length?"Data margin lost.":"All digital margins positive.";
    put("window","Open interval "+limits[0]+" to "+limits[1]+" ps. "+guard);
    const axis=make("div");axis.className="track legend";
    const ticks=make("span");ticks.className="guide";
    const domain=100*Math.ceil(Math.max(...wave.fs.map(Math.abs))/100000);
    for(const t of ["−"+domain,"0","+"+domain])ticks.append(make("span",t));
    axis.append(make("span","Lane"),ticks,make("span","Time (ps)"),make("span","Bit"));
    const lanes=get("lanes");
    lanes.replaceChildren(axis);
    wave.fs.forEach((v,i)=>{
      const line=make("div");line.className="track"+(correct[i]?"":" missed");
      const rail=make("div");rail.className="rail";rail.setAttribute("aria-hidden","true");
      const marker=make("b"), z=50*v/(1000*domain);
      marker.style.left=(50+Math.min(0,z))+"%";
      marker.style.width=Math.abs(z)+"%";
      if(v>0)marker.className="late";
      rail.append(marker);
      const bit=make("span",String(test.captured[i])+(correct[i]?" ✓":" ×"));
      bit.className="bit";
      bit.setAttribute("aria-label",String(test.captured[i])+" "+(correct[i]?"matches":"misses")+" target "+row.target[i]);
      line.append(make("span",laneNames[i]),rail,make("span",fmt(v/1000)),bit);
      lanes.append(line);
    });
    const issue=lateCapture.indexOf(true);
    const summary=issue>=0?laneNames[issue]+" crossed "+Math.abs(wave.fs[issue]/1000).toFixed(2)+" ps before the local clock. It retained the old bit. The sign of the arrival time alone gives the wrong answer here.":
     split?"The two Prefix copies crossed on opposite sides of their local clocks and stored different bits.":
     matches<4?"Both Prefix data changes came after the clock. All four copies kept their old bits.":
     test.slack2<0?"The readout matches in both solver settings despite a missed digital guard. This does not restore the timing guarantee.":
     "Both Direct copies kept the old value and both Prefix copies took the new one. All digital checks passed here.";
    put("explain",summary);
    get("raw").href="https://github.com/nazeeh111/Silicon-Verdict/tree/"+wave.raw+"/audit/transient/reports/spacing";
  }
  for(const [index,r] of doc.rows.entries()) {
    if(index%3===0) {
      const group=make("tr"), caption=make("th",input(r)+" input");
      caption.className="group";caption.colSpan=4;caption.scope="colgroup";
      caption.append(make("span","A = "+r.pins[0]+" · B changes from 0 to "+r.pins[3]+" · Target "+r.target.join("")));
      group.append(caption);get("trials").append(group);
    }
    const tr=make("tr"), head=make("th",r.view.toUpperCase());head.scope="row";tr.append(head);
    for(const key of rules){
      const {test,correct,matches}=summarize(r,key,"center");
      const td=make("td"), button=make("button");
      button.type="button";
      button.dataset.trial=r.input+"-"+r.view+"-"+key;
      button.setAttribute("aria-label",coreName(r,key)+", bits "+test.captured.join(" ")+", "+matches+" match");
      if(matches!==4)button.className="miss";
      test.captured.forEach((v,i)=>{const bit=make("span",v);if(!correct[i])bit.className="miss";button.append(bit);});
      button.addEventListener("click",()=>{current=index;method=key;render();});
      td.append(button);tr.append(td);
      buttons.push({index,key,button});
    }
    get("trials").append(tr);
  }
  get("solver").addEventListener("change",render);
  get("reset").addEventListener("click",()=>{current=4;method="subtract";get("solver").value="center";render();});
  render();
  get("app").hidden=false;
}

if (typeof module!=="undefined" && module.exports) module.exports={summarize};
else {
  try {drawTrial(pulseTrials);}
  catch (error) {document.getElementById("notice").hidden=false;throw error;}
}
