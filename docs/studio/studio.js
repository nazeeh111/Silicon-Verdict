"use strict";
const $=id=>document.getElementById(id);
const TASKS={add:[1,1],sub:[1,-1],fir35:[3,5],fir57:[5,7],fir93:[9,3],
             fir117:[11,7],fir1311:[13,11],fir197:[19,7]};
const OPS={add:(a,b)=>a+b,sub:(a,b)=>a-b,and:(a,b)=>a&b,or:(a,b)=>a|b,
           xor:(a,b)=>a^b,shl:(a,b)=>a<<b,shr:(a,b)=>a>>>b};
const SIGNS={add:"+",sub:"−",and:"&",or:"|",xor:"^",shl:"≪",shr:"≫"};
const EXAMPLE=$("program").value;
const word=x=>x.toString(2).padStart(8,"0");
const shift=op=>op==="shl"||op==="shr";
const failure=msg=>{throw new Error(msg)};
const integer=s=>/^(0|[1-9]\d*)$/.test(s)?Number(s):NaN;
const exampleGraph=parse(EXAMPLE);
let nodes=null,wrong=null,active=-1;

function parse(source){
 const rows=source.trimEnd().split("\n");
 if(!source.trim()||rows.length>64)failure("Use 1 to 64 operations, one per line.");
 const used=new Set();
 const result=rows.map((row,i)=>{
  const k=i+2,parts=row.trim().split(/\s+/),op=parts[0];
  const issue=text=>failure(`Node ${k} needs ${text}.`);
  if(parts.length!==3||!Object.hasOwn(OPS,op))issue("one allowed operation and two arguments");
  const a=integer(parts[1]),b=integer(parts[2]);
  if(!(a<k))issue("a valid earlier node on the left");
  used.add(a);
  if(shift(op)){
   if(!(b>=1&&b<=7))issue("a literal shift count of 1 to 7");
  }else{
   if(!(b<k))issue("a valid earlier node on the right");
   used.add(b);
  }
  return [op,a,b];
 });
 for(let k=0;k<result.length+1;k++){
  if(!used.has(k))failure(`Node ${k} is unused. Include both inputs and every intermediate byte.`);
 }
 return result;
}

function evaluate(program,a,b,out){
 out[0]=a;out[1]=b;
 for(let j=0;j<program.length;j++){
  const [op,i,k]=program[j];
  out[j+2]=OPS[op](out[i],shift(op)?k:out[k])&255;
 }
 return out[out.length-1];
}

function counterexample(program,task){
 const [x,y]=TASKS[task];
 const result=new Uint8Array(2+program.length);
 for(let a=0;a<256;a++)for(let b=0;b<256;b++){
  const value=evaluate(program,a,b,result), wanted=(x*a+y*b)&255;
  if(value!==wanted)return {a,b,value,wanted};
 }
 return null;
}

function inspect(){
 const a=integer($("a").value),b=integer($("b").value);
 const [x,y]=TASKS[$("target").value];
 const valid=a<=255&&b<=255;
 $("depth").textContent=nodes?nodes.length+" operations":"";
 $("trace").replaceChildren();
 if(!valid){
  $("values").textContent="Enter two bytes from 0 to 255.";
  return;
 }
 const values=new Uint8Array((nodes?.length??0)+2);
 const result=nodes?evaluate(nodes,a,b,values):"—";
 $("values").innerHTML=`<span>Expected<b>${(x*a+y*b)&255}</b></span><span class="result">Program<b>${result}</b></span>`;
 if(!nodes)return;
 const selected=active<0?values.length-1:active;
 const [kind,u,v]=nodes[selected-2]||[];
 for(let k=0;k<values.length;k++){
  const button=document.createElement("button");
  button.type="button";button.dataset.node=k;
  const [op,left,right]=nodes[k-2]||[];
  const expr=k<2?["A","B"][k]:`${left} ${SIGNS[op]} ${shift(op)?"#":""}${right}`;
  button.className="trace-row"+(k===u||!shift(kind)&&k===v?" parent":"");
  button.setAttribute("aria-pressed",String(k===selected));
  const bits=word(values[k]);
  button.innerHTML=`<span>${k}</span><span>${expr}</span><span class="binary" aria-label="Binary ${bits}">${Array.from(bits,b=>`<i class="${b==="1"?"one":""}"></i>`).join("")}</span><b>${values[k]}</b>`;
  button.onclick=()=>{active=k;inspect();$("trace").children[k].focus();};
  $("trace").append(button);
 }
}

function payload(){
 if(!nodes||wrong)failure("Correct the program before export.");
 const name=key=>{
  const v=$(key).value.trim();
  if(!/^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}$/.test(v))failure("Supply a valid "+(key==="identity"?"entry ID":key)+".");
  return v;
 };
 const task=$("target").value, id=name("identity"), creator=name("creator"), version=name("version");
 const source=$("source").value;
 if(!source)failure("Choose a design source.");
 const stage=$("stage").value, period_ps=integer($("period").value), direct_ps=integer($("direct").value);
 if(![period_ps,direct_ps].every(p=>p>=1&&p<=10000000))failure("Use whole periods from 1 to 10,000,000 ps.");
 const p=$("prob").value;
 if(!/^(0|[1-9]\d{0,2})(\.\d{1,4})?$/.test(p)||Number(p)>100)failure("Give a percentage from 0 to 100 with at most four decimal places.");
 const win_ppm=Math.round(Number(p)*10000);
 return {schema:"sv-open-01",id,creator,version,source,task,nodes,
         forecast:{stage,period_ps,direct_ps,win_ppm},license:"Apache-2.0"};
}

function ready(){
 const stage=$("stage").value;
 $("stageInfo").textContent=stage==="ice40_route"
  ?"Forecast the median period across the three routing seeds for your graph and direct synthesis. No board timing is implied."
  :stage==="die_pair"?"This physical forecast is provisional. Device selection, approval, equipment and a later prediction freeze are required."
  :"This layout forecast is provisional until a specific process, placement and test are fixed.";
 $("download").disabled=true;
 $("command").textContent="python3 benchmark/entry.py entries/YOUR-ID.json";
 try{
  const r=payload();
  $("command").textContent="python3 benchmark/entry.py entries/"+r.id+".json";
  const example=JSON.stringify(nodes)===JSON.stringify(exampleGraph);
  $("message").textContent=example?"Practice graph only. Replace it before entering the competition.":"Ready for independent Python validation.";
  $("download").disabled=false;
 }catch(err){$("message").textContent=err.message;}
}

function verify(){
 active=-1;nodes=null;wrong=null;$("jump").hidden=true;
 const src=$("program").value,check=$("check");
 $("numbering").textContent=src.split("\n").map((_,k)=>k+2).join("\n")+"\n ";
 $("numbering").scrollTop=$("program").scrollTop;
 check.className="bad";
 try{
  nodes=parse(src);
  wrong=counterexample(nodes,$("target").value);
  if(wrong){
   const {a,b,value,wanted}=wrong;
   check.textContent=`First mismatch at A = ${a}, B = ${b}. Got ${value}, expected ${wanted}.`;
   $("jump").hidden=false;
  }else{
   check.className="";
   check.textContent="All 65,536 input pairs match the target.";
  }
 }catch(err){nodes=null;check.textContent=err.message;}
 inspect();ready();
}
$("program").oninput=$("target").onchange=verify;
$("program").onscroll=()=>{$("numbering").scrollTop=$("program").scrollTop;};
$("jump").onclick=()=>{$("a").value=wrong.a;$("b").value=wrong.b;inspect();};
$("reset").onclick=()=>{$("program").value=EXAMPLE;$("target").value="fir35";verify();};
$("a").oninput=$("b").oninput=inspect;
for(const key of ["identity","creator","version","period","direct","prob","source","stage"]){
 $(key).oninput=$(key).onchange=ready;
}
$("download").onclick=()=>{
 verify();
 if($("download").disabled)return;
 const r=payload(),bytes=JSON.stringify(r,null,2)+"\n";
 const url=URL.createObjectURL(new Blob([bytes],{type:"application/json"}));
 const link=document.createElement("a");link.href=url;link.download=r.id+".json";link.click();
 setTimeout(()=>URL.revokeObjectURL(url),1000);
};
verify();
