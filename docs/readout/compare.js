// Periods and gaps stay in integer femtoseconds through the strict inequalities.
(function(root) {
  "use strict";
  const corners=["ff","tt","ss"];
  const policies=["executed","common","matched","ignoring","uniform"];
  function assess(p,radius) {
    if (!Number.isInteger(radius)||radius<0||radius>100) throw Error("Radius must be an integer between 0 and 100 ps");
    const r=radius*1000;
    const first=p.direct?0:2;
    const details={};
    for(const c of corners) {
      const controls=[p.controlSdf[c],p.controlSta[c]];
      const groups=[p.sdf[c],p.sta[c].map(x=>[x,x])];
      if(!controls.every(Number.isSafeInteger)||groups.some(g=>g.length!==4||g.some(a=>
          a.length!==2||!a.every(Number.isSafeInteger)||a[0]>a[1]))) throw Error("Incomplete paths");
      const byModel=groups.map((g,j)=>({
        gap:Math.min(...g.map(x=>x[0]))-controls[j],
        fast:Math.max(...g.slice(first,first+2).map(x=>x[1])),
        slow:Math.min(...g.slice(2-first,4-first).map(x=>x[0]))
      }));
      const H=Math.min(...byModel.map(x=>x.gap));
      const fast=Math.max(...byModel.map(x=>x.fast));
      const slow=Math.min(...byModel.map(x=>x.slow));
      const W=slow-fast;
      const lower=Math.max(fast,...controls)+r;
      const upper=slow-r;
      const pass=Math.min(H,W)>2*r;
      const literal=lower<upper;
      if(pass&&!literal) throw Error("Inconsistent opening");
      details[c]={H,W,lower,upper,literal,pass,
        scores:byModel.map(q=>Math.min(q.gap,q.slow-q.fast))};
    }
    const all=corners.map(c=>details[c]);
    const H=Math.min(...all.map(d=>d.H));
    const W=Math.min(...all.map(d=>d.W));
    const least=Math.min(H,W);
    const pass=least>2*r;
    return {H,W,least,pass,details,
      literal:all.every(t=>t.literal),
      sdf:all.every(t=>t.scores[0]>2*r),sta:all.every(t=>t.scores[1]>2*r),
      limiting:corners.filter(c=>Math.min(details[c].H,details[c].W)===least)};
  }
  function domain(raw) {
    if(!raw.length||!raw.every(Number.isSafeInteger)) throw Error("Missing plot values");
    const a=Math.min(...raw),b=Math.max(...raw);
    const step=b-a>1500000?250000:100000;
    // Leave more than one symbol radius at both ends on a 109 px phone track.
    const space=Math.max(30000,Math.ceil((b-a)/10));
    return [Math.floor((a-space)/step)*step,Math.ceil((b+space)/step)*step];
  }
  function csv(dataset,radius) {
    let output=["case,selection,radius_ps,corner,word_a,word_b,next_a,next_b,bit,lane,recipe,sdf_low_fs,sdf_high_fs,sta_fs,control_sdf_fs,control_sta_fs,control_gap_fs,separation_fs,local_open_low_fs,local_open_high_fs,local_qualifies,all_qualify,physical"];
    for(const row of dataset.rows) for (const method of policies) {
      const p=row.probes[method], result=assess(p,radius);
      for(const c of corners) {
        const d=result.details[c];
        p.lanes.forEach((lane,i)=>output.push([row.case,method,radius,c,...p.input,p.bit,lane,i<2?"Direct":row.alternative,
          ...p.sdf[c][i],p.sta[c][i],p.controlSdf[c],p.controlSta[c],d.H,d.W,
          d.literal?d.lower:"",d.literal?d.upper:"",d.pass,result.pass,false].join(",")));
      }
    }
    return output.join("\r\n")+"\r\n";
  }
  const api={assess,csv,corners,policies,domain};
  if(typeof module!=="undefined" && module.exports)module.exports=api;
  else root.SV_TIMING=api;
})(globalThis);
