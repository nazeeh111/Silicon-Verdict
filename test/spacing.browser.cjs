const {chromium}=require("playwright");
const path=require("node:path");
const fs=require("node:fs");
const {pathToFileURL}=require("node:url");
const assert=require("node:assert/strict");
const {model,summarize,base}=require("./spacing.cjs");
const url="https://nazeeh111.github.io/Silicon-Verdict/spacing/";
const live=process.argv.includes("--live");
const out=path.resolve("build/ui");
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.SV_CHROMIUM,headless:true,timeout:180000});
 try{
  const context=await browser.newContext({acceptDownloads:true,offline:!live});
  if(live)for(const key of ["index.html","pulse.css","probes.js","pulse.js","crossings.csv","../research.css"]){
   const resp=await context.request.get(new URL(key+"?revision="+process.env.GITHUB_SHA,url).href);
   assert.equal(resp.status(),200,key);
   assert.ok(fs.readFileSync(path.resolve(base,key)).equals(await resp.body()),"different "+key);
  }
  fs.mkdirSync(out,{recursive:true});
  const tab=await context.newPage();
  const errors=[];
  tab.on("pageerror",err=>errors.push(err.message));
  await tab.goto(live?url:pathToFileURL(path.join(base,"index.html")).href);
  await tab.locator("#app").waitFor({state:"visible"});
  const text=id=>tab.locator("#"+id).innerText();
  const snapshot=async (width,label)=>{
    await tab.setViewportSize({width,height:840});
    assert.ok(await tab.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&[...document.querySelectorAll(".track, button, .guard, .rail, table")].every(x=>{
      const b=x.getBoundingClientRect();return b.left>=-0.2&&b.right<=innerWidth+0.2&&x.scrollWidth<=x.clientWidth+1;
    })),label+" at "+width);
    await tab.screenshot({path:path.join(out,(live?"online":"local")+"-"+label+"-"+width+".png"),fullPage:true});
  };
  assert.equal(await tab.locator("#trials button").count(),18);
  assert.equal(await text("result"),"Copies split");
  assert.match(await text("explain"),/82.33 ps before/);
  await snapshot(1280,"first");
  await snapshot(320,"first");
  await tab.locator('[data-trial="executed-ff-midpoint"]').focus();
  await tab.keyboard.press("Enter");
  assert.equal(await text("result"),"Matched");
  await snapshot(370,"midpoint");
  for(const [i,r] of model.rows.entries()){
   for(const rule of ["midpoint","scale","subtract"]){
    const locator=tab.locator('[data-trial="'+r.input+"-"+r.view+"-"+rule+'"]');
    await locator.click();
    assert.equal(await locator.getAttribute("aria-pressed"),"true");
    assert.equal(await tab.locator('[aria-pressed="true"]').count(),1);
    for(const step of ["center","fine"]){
      await tab.selectOption("#solver",step);
      const {test,wave,split,matches}=summarize(r,rule,step);
      assert.equal(await text("result"),split?"Copies split":matches===4?"Matched":"All old");
      assert.ok((await text("selected")).includes("Stored "+test.captured.join("")));
      assert.equal(await text("period"),test.ps+" ps");
      assert.equal((await text("margin")).startsWith("−"),test.slack2<0);
      assert.equal(await tab.locator(".track.missed").count(),4-matches);
      assert.ok((await tab.locator("#raw").getAttribute("href")).includes(wave.raw));
      for(const [lane,v] of wave.fs.entries()){
        assert.ok((await tab.locator("#lanes .track").nth(lane+1).innerText()).includes(Math.abs(v/1000).toFixed(2)));
      }
      if(i===3 && rule==="subtract"&&step==="fine")await snapshot(980,"control");
    }
   }
  }
  await tab.locator("#reset").click();
  assert.equal(await text("selection"),"Stored · TT · −250 ps");
  assert.equal(await tab.locator("#solver").inputValue(),"center");
  await snapshot(750,"reset");
  const [csv]=await Promise.all([tab.waitForEvent("download"),tab.locator("[download]").click()]);
  assert.ok(fs.readFileSync(await csv.path()).equals(fs.readFileSync(path.join(base,"crossings.csv"))));
  assert.deepEqual(errors,[]);
  console.log("PASS",live?"live":"offline","all 36 solver views, keyboard, 320–1280 widths, raw sources and exact CSV");
 }finally{await browser.close();}
})().catch(e=>{
 const line=String(e.stack).match(/spacing\.browser\.cjs:(\d+):/);
 console.error("::error file=test/spacing.browser.cjs,line="+(line?.[1]||1)+"::"+String(e.message).replace(/\n/g," ").slice(0,350));
 process.exitCode=1;
});
