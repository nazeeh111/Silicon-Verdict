// Compare rendered decisions and downloaded rows to the underlying endpoint reports.
const {chromium} = require("playwright");
const {resolve} = require("node:path");
const {pathToFileURL} = require("node:url");
const {mkdirSync,readFileSync} = require("node:fs");
const assert=require("node:assert/strict");
const out=resolve("build/ui");
const base=resolve("docs/controls");
const live=process.argv.includes("--live");
const origin="https://nazeeh111.github.io/Silicon-Verdict/controls/";
const read=name=>JSON.parse(readFileSync(name,"utf8"));
const sources=[
  {binary:read("bench/lineage/implementation/implementation.json"),
    johnson:read("bench/lineage/monitor/calibration/implementation.json"),
    rc:read("bench/lineage/calibration-vehicle.json")},
  {binary:read("benchmark/rehearsal/implementation.json"),
    johnson:read("bench/lineage/monitor/later/implementation.json"),
    rc:read("benchmark/rehearsal/vehicle.json")}
];
const counters=["binary","johnson"];
const tasks=["add","fir35","sub","fir57"];
const corners=["ff","tt","ss"];
const names={prefix:"Prefix",select:"Carry-select",direct:"Direct",graph:"Graph",ripple:"Ripple"};
const round=t=>Math.round(t*1000);
const tables=new Map();
for(const member of sources)for(const monitor of counters)for(const mode of ["held","reg"])for(const c of corners){
  const t=member[monitor].timing[c][mode];
  const controls=Object.keys(t.paths_ps).filter(k=>!/^capture_(?:0[2-9]|1[0-3])$/.test(k));
  const control=Math.max(...controls.map(k=>round(t.paths_ps[k].max)));
  assert(controls.includes(t.limiting));
  assert.equal(control,round(t.paths_ps[t.limiting].max));
  for(let lane=2;lane<=13;lane++){
    const bank=Number(lane>=8);
    const key=member[monitor].tasks[bank];
    const first=bank?8:2;
    const method=member.rc.implementations["set"+bank+"_design"+Math.min(lane-first,first+5-lane)].method;
    const pulse=round(t.paths_ps["capture_"+String(lane).padStart(2,"0")].max);
    tables.set([mode,key,lane,monitor,c].join("|"),{
      c,control,method,ref:t.limiting,pulse,gap:pulse-control
    });
  }
}
assert.equal(tables.size,288);

function expected(mode,view,radius){
  const labels=[],totals=[0,0],lines=[];
  const demand=radius*2000;
  const samples=view==="all"?corners:[view];
  tasks.forEach((key,j)=>{
    const first=(j%2)?8:2;
    const cells=[];
    counters.forEach((monitor,k)=>{
      const values=Array.from({length:6},(_,i)=>samples.map(c=>tables.get([mode,key,first+i,monitor,c].join("|"))));
      const worst=values.map(samples=>samples.toSorted((a,b)=>a.gap-b.gap)[0]);
      const good=worst.map(v=>v.gap>demand);
      if(good.every(Boolean)) totals[k]++;
      worst.forEach((v,i)=>lines.push(["asic_estimate",mode,view,radius,key,first+i,v.method,monitor,v.c,v.ref,
          v.pulse,v.control,v.gap,good[i]].join(",")));
      const rank=[1,2].map(i=>{
        if([0,5,i,5-i].some(i=>!good[i]))return "Control limit";
        const votes=samples.flatMap((_,m)=>[0,5].map(start=>{
          const other=start?5-i:i;
          const a=values[other][m],b=values[start][m];
          if(a.pulse+radius*1000<b.pulse-radius*1000)return names[a.method];
          if(b.pulse+radius*1000<a.pulse-radius*1000)return "Direct";
          return "Unresolved";
        }));
        return (new Set(votes)).size===1?votes[0]:"Unresolved";
      });
      cells.push({rank,n:good.filter(Boolean).length,worst});
    });
    labels.push(cells);
  });
  return {labels,totals,lines};
}
(async()=>{
  mkdirSync(out,{recursive:true});
  const browser=await chromium.launch({headless:true,timeout:180000,executablePath:process.env.SV_CHROMIUM});
  try{
    const context=await browser.newContext({offline:!live,viewport:{width:1340,height:984},acceptDownloads:true});
    const page=await context.newPage();
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    page.on("console",m=>{if(m.type()==="error")errors.push(m.text())});
    page.setDefaultTimeout(40000);
    if(live) for(const file of ["index.html","controls.css","controls.js","data.js","../research.css"]){
      const response=await context.request.get(new URL(file+"?build="+process.env.GITHUB_SHA,origin).href);
      assert.equal(response.status(),200);
      assert((await response.body()).equals(readFileSync(resolve(base,file))),file);
    }
    await page.goto(live?origin:pathToFileURL(resolve(base,"index.html")).href);
    await page.locator(".lane").first().waitFor();
    const shot=async name=>{
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),name);
      await page.screenshot({path:resolve(out,"controls-"+name+".png"),fullPage:true});
    };
    await shot("desktop");
    const current=async()=>(await page.locator("#reading").textContent());
    assert.equal(await current(),"±25 ps");
    let datasets=0;
    for(const [mode,view,radius] of [["held","all",25],["reg","ff",0],["reg","tt",50],["held","ss",100],["reg","all",26],["held","tt",10]]){
      await page.selectOption("#mode",mode);await page.selectOption("#corner",view);
      await page.locator("#radius").fill(String(radius));
      assert.equal(await current(),"±"+radius+" ps");
      const ref=expected(mode,view,radius);
      assert.deepEqual(await page.locator("#original,#revised").allTextContents(),ref.totals.map(n=>n+" of 4 tasks"));
      const [download]=await Promise.all([page.waitForEvent("download"),page.locator("#download").click()]);
      assert.equal(download.suggestedFilename(),"control-margins-"+mode+"-"+view+"-"+radius+"ps.csv");
      assert.deepEqual(readFileSync(await download.path(),"utf8").trim().split("\r\n").slice(1),ref.lines);
      datasets+=ref.lines.length;
      for(let j=0;j<4;j++){
        const b=page.locator(".task").nth(j);
        await b.click();
        assert.equal(await b.getAttribute("aria-pressed"),"true");
        const target=ref.labels[j];
        assert.deepEqual((await b.textContent()).match(/[0-6]\/6/g),target.map(v=>v.n+"/6"));
        assert.deepEqual(await page.locator("#winners tbody td").allTextContents(),
          [0,1].flatMap(i=>target.map(v=>v.rank[i])));
        const lanes=page.locator(".lane");
        for(let i=0;i<6;i++){
          await lanes.nth(i).click();
          assert.equal(await page.locator("#laneTitle").textContent(),
            "Lane "+((j%2?8:2)+i)+" · "+names[target[0].worst[i].method]);
          assert.equal(await lanes.nth(i).getAttribute("aria-pressed"),"true");
          const formatted=await page.locator("#detail tbody tr").nth(3).locator("td").allTextContents();
          assert.deepEqual(formatted.map(v=>round(Number(v.replace("−","-")))),target.map(v=>v.worst[i].gap));
        }
      }
    }
    await page.locator("#reset").click();
    assert.equal(await current(),"±25 ps");
    assert.equal(await page.locator("#mode").inputValue(),"held");
    assert.equal(await page.locator("#corner").inputValue(),"all");
    assert.equal(await page.locator("#laneTitle").textContent(),"Lane 2 · Direct");
    assert.equal(await page.locator("#original").textContent(),"0 of 4 tasks");
    assert.equal(await page.locator("#revised").textContent(),"4 of 4 tasks");
    await page.locator("#radius").press("ArrowRight");
    assert.equal(await current(),"±26 ps");
    for(const width of [900,768,390,320]){
      await page.setViewportSize({width,height:844});
      await page.locator(".task").nth(0).click();
      await page.locator(".lane").nth(4).click();
      await shot(width);
    }
    assert.deepEqual(errors,[]);
    console.log("PASS",live?"public":"offline",datasets,"downloaded rows, 144 lane selections, 24 decision tables");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
