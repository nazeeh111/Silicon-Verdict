"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");
const {data,base,units,margin,ticks}=require("./headroom.cjs");
const live=process.argv.includes("--live");
const source="https://nazeeh111.github.io/Silicon-Verdict/headroom/";
const mode=live?"live":"offline";
const dest=path.resolve("build/ui");
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.SV_CHROMIUM,headless:true,timeout:180000});
  try{
    fs.mkdirSync(dest,{recursive:true});
    const ctx=await browser.newContext({offline:!live,acceptDownloads:true});
    if(live){
      for(const f of ["index.html","study.js","window.js","window.css","windows.csv","readings.csv"]){
        const response=await ctx.request.get(new URL(f+"?revision="+process.env.GITHUB_SHA,source).href);
        assert.equal(response.status(),200);
        assert.ok(fs.readFileSync(path.join(base,f)).equals(await response.body()),"published file mismatch "+f);
      }
    }
    const page=await ctx.newPage(),errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    await page.goto(live?source:pathToFileURL(path.join(base,"index.html")).href);
    const node=name=>page.locator("#"+name);
    const read=name=>node(name).innerText();
    const tap=name=>node(name).click();
    const picture=async(width,tag)=>{
      await page.setViewportSize({width,height:840});
      const flow=await page.evaluate(()=>({
        excess:document.documentElement.scrollWidth-window.innerWidth,
        cells:Array.from(document.querySelectorAll("td,th,button")).filter(n=>n.scrollWidth>n.clientWidth+1).map(n=>n.textContent),
      }));
      assert.ok(flow.excess<=1,JSON.stringify({width,flow}));
      assert.deepEqual(flow.cells,[],JSON.stringify({width,flow}));
      await page.screenshot({fullPage:true,path:path.join(dest,"window-"+mode+"-"+width+"-"+tag+".png")});
    };
    await node("app").waitFor({state:"visible"});
    assert.equal(await read("period"),"1084 ps");
    assert.equal(await read("joint"),"−9.531 ps");
    assert.match(await read("verdict"),/No common period.*14\.227 ps/);
    assert.match(await read("comparison"),/1084 ps.*2 ps.*−9\.531 ps/);
    for(const width of [320,360,490,720,940,969,1100,1320])await picture(width,"baseline");
    for(const r of data.rows){
      await node("input").selectOption(r.code);
      await node("view").selectOption(r.corner);
      assert.equal(await read("target"),"Target "+r.target);
      const verify=async n=>{
        assert.equal(await read("period"),units(n)+" ps");
        assert.equal(await read("joint"),units(margin(n,r.times["paired-common"]))+" ps");
        for(const [index,name] of ["paired-instrumented","paired-image","scaled"].entries()){
          const distance=margin(n,r.times[name]);
          const label=await page.locator(".bar .line strong:last-child").nth(index).innerText();
          assert.equal(label,(distance>0?"Pass":"Fail")+" · "+units(distance)+" ps");
        }
      };
      await verify(r.fixed);
      const [a,b]=r.times["paired-common"];
      await tap("earliest");await verify(a);
      assert.match(await read("verdict"),/strict test fails/);
      await node("clock").press("ArrowRight");await verify(a+1);
      await tap("latest");await verify(b);
      await node("clock").press("ArrowLeft");await verify(b-1);
      assert.equal(await read("center"),a<b?"Joint midpoint":"Gap center");
      await tap("center");await verify((a+b)/2);
      if (a>=b) assert.match(await read("verdict"),/No common period/);
      else assert.match(await read("verdict"),/Inside both builds/);
      for(const [i,t] of r.tests.entries()){
        await page.locator("#settings button").nth(i).click();
        assert.equal(await page.locator('#settings [aria-pressed="true"]').count(),1);
        assert.equal(await read("chosen"),t.spacing+" ps");
        const cells=await page.locator("#settings tr").nth(i).locator("td").allTextContents();
        assert.deepEqual(cells,[t.common,t.scaled,t.eligible?t.waves.central.bits:"Unclear"]);
        for(const [j,settings] of [t.waves.central,t.waves.fine].entries()){
          const url=await node(j?"fine":"coarse").getAttribute("href");assert.ok(url.includes(settings.source));
          for(let k=0;k<4;k++){
            const tr=page.locator("#signals tr").nth(k);
            assert.equal(await tr.locator("td").nth(j+2).innerText(),settings.bits[k]);
            assert.equal(await tr.locator("td").nth(j).innerText(),
              (settings.lead[k]>0?"+":"")+settings.lead[k].toFixed(2).replace("-","−"));
          }
        }
        await tap("try");await verify(ticks(t.spacing));await tap("restore");await verify(r.fixed);
      }
    }
    await tap("unstable");
    assert.equal(await read("chosen"),"2813.4095 ps");
    assert.match(await read("description"),/Unresolved.*Prefix 3/);
    assert.equal(await page.locator("#signals .differ").count(),2);
    for(const width of [320,385,960,1220])await picture(width,"unresolved");
    for(const name of ["readings.csv","windows.csv"]){
      const [download]=await Promise.all([page.waitForEvent("download"),page.locator('a[download][href="'+name+'"]').click()]);
      assert.ok(fs.readFileSync(await download.path()).equals(fs.readFileSync(path.join(base,name))));
    }
    assert.deepEqual(errors,[]);
    console.log("PASS",mode,"six cases, strict endpoints and adjacent half-fs, all 18 pulse rows, two CSVs");
  }finally{await browser.close();}
})().catch(e=>{
 const line=String(e.stack).match(/headroom\.browser\.cjs:(\d+):/);
 console.error("::error file=test/headroom.browser.cjs,line="+(line?.[1]||1)+"::"+String(e.message).replace(/\n/g," ").slice(0,600));
 process.exitCode=1;
});
