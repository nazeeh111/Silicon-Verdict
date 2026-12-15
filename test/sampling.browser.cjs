"use strict";
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const path=require("node:path"),fs=require("node:fs");
const {pathToFileURL}=require("node:url");
const {rate,base}=require("./sampling.cjs");
const dest=path.resolve("build/ui");
const live=process.argv.includes("--live"), label=live?"published":"offline";
const site="https://nazeeh111.github.io/Silicon-Verdict/sampling/";
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.SV_CHROMIUM});
 try{
  fs.mkdirSync(dest,{recursive:true});
  const ctx=await browser.newContext({offline:!live,acceptDownloads:true});
  if(live)for(const member of ["index.html","rates.js","rates.css","counts.js","rates.csv"]){
    const res=await ctx.request.get(new URL(member+"?revision="+process.env.GITHUB_SHA,site).href);
    assert.equal(res.status(),200);assert.ok(fs.readFileSync(path.join(base,member)).equals(await res.body()),member);
  }
  const page=await ctx.newPage(),errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  await page.goto(live?site:pathToFileURL(path.join(base,"index.html")).href);
  const by=id=>page.locator("#"+id);
  const verify=async()=>{
    const [policy,w,err,r]=await Promise.all(["policy","widths","band","rate"].map(id=>by(id).inputValue()));
    const result=rate(policy,+w,+err,+r);
    assert.equal(await by("count").innerText(),result.n+" / 6");
    assert.equal(await by("number").innerText(),r+" GSa/s");
    const actual=await by("rows").locator("tr").evaluateAll(nodes=>nodes.map(row=>Array.from(row.children,n=>n.innerText)));
    assert.deepEqual(actual,result.rows.map((q,i)=>[i<3?"Active":"Stored",["Fast","Typical","Slow"][i%3],
      String(q.ps??"—"),String(q.needed??"—"),q.pass?"Fits":q.ps===null?"Timing":"Scope"]));
    for(const [id,n] of [["first",result.first],["stable",result.last]]){
      assert.equal(await by(id).isDisabled(),n===0);
      assert.equal(Number(await by(id).evaluate(e=>e.value)),n);
    }
  };
  const capture=async(width,name)=>{
    await page.setViewportSize({width,height:850});
    const overflow=await page.evaluate(()=>({doc:document.documentElement.scrollWidth-window.innerWidth,
      items:Array.from(document.querySelectorAll("th,td,button")).filter(b=>b.scrollWidth>b.clientWidth+1).map(b=>b.textContent)}));
    assert.ok(overflow.doc<=1,JSON.stringify({width,overflow}));assert.deepEqual(overflow.items,[],JSON.stringify({width,overflow}));
    await page.screenshot({fullPage:true,path:path.join(dest,"rate-"+label+"-"+name+"-"+width+".png")});
  };
  await by("experiment").waitFor({state:"visible"});
  await verify();assert.equal(await by("count").innerText(),"5 / 6");
  for(const width of [320,360,390,600,800,941,1031,1280])await capture(width,"case");
  await by("band").selectOption("0");await verify();assert.equal(await by("count").innerText(),"6 / 6");
  await by("rate").press("ArrowRight");await verify();assert.equal(await by("rate").inputValue(),"126");
  for(const v of ["16","109","125","160","250","400"]){
   await page.locator('[data-rate="'+v+'"]').click();await verify();assert.equal(await by("rate").inputValue(),v);
  }
  for(const p of ["fixed15","integer17","both25","integer25"]){
   await by("policy").selectOption(p);
   for(const w of ["0","1","2"]){
    await by("widths").selectOption(w);
    for(const f of ["50","0"]){
      await by("band").selectOption(f);
      await verify();
      if(await by("first").isEnabled()){
        for(const id of ["first","stable"]){
          await by(id).click();await verify();
          assert.equal(await by("count").innerText(),"6 / 6");
        }
      }
    }
   }
  }
  await by("hit").click({position:{x:1,y:1}});await verify();assert.ok(Number(await by("rate").inputValue())<=3);
  for(const width of [320,420,840,1240])await capture(width,"blocked");
  const [file]=await Promise.all([page.waitForEvent("download"),by("download").click()]);
  assert.ok(fs.readFileSync(await file.path()).equals(fs.readFileSync(path.join(base,"rates.csv"))));
  assert.deepEqual(errors,[]);
  console.log("PASS",label,"sampling choices, all controls, keyboard and download");
 }finally{await browser.close();}
})().catch(e=>{
 const line=String(e.stack).match(/sampling\.browser\.cjs:(\d+):/);
 console.error("::error file=test/sampling.browser.cjs,line="+(line?.[1]||1)+"::"+String(e.message).replace(/\n/g," ").slice(0,600));
 process.exitCode=1;
});
