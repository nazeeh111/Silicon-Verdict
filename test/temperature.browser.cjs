const {chromium}=require("playwright");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const fs=require("node:fs");
const assert=require("node:assert/strict");
const {doc,thermalStudy}=require("./temperature.cjs");
const live=process.argv.includes("--live");
const base=path.resolve("docs/temperature"),out=path.resolve("build/ui");
const url="https://nazeeh111.github.io/Silicon-Verdict/temperature/";
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.SV_CHROMIUM,headless:true,timeout:180000});
 try{
   const session=await browser.newContext({acceptDownloads:true,offline:!live});
   if(live)for(const item of ["index.html","panel.js","thermal.css","thermal.js","boards.csv","../research.css"]){
     const res=await session.request.get(new URL(item+"?revision="+process.env.GITHUB_SHA,url).href);
     assert.equal(res.status(),200,item);
     assert.ok(fs.readFileSync(path.resolve(base,item)).equals(await res.body()),"different "+item);
   }
   const p=await session.newPage();
   const errors=[];
   p.on("pageerror",e=>errors.push(e.message));
   fs.mkdirSync(out,{recursive:true});
   await p.goto(live?url:pathToFileURL(path.join(base,"index.html")).href);
   await p.locator("#study").waitFor({state:"visible"});
   const text=id=>p.locator("#"+id).innerText();
   assert.equal(await p.locator("#bars button").count(),25);
   assert.equal(await text("key"),"17 better · 8 worse · 0 tied");
   assert.equal(await text("errors"),"795 of 41,200");
   assert.match(await text("range"),/−1.575 to −0.372/);
   const screenshot=async(w,k)=>{
      await p.setViewportSize({width:w,height:815});
      const ok=await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&
         [...document.querySelectorAll("#other button,#bars span")].every(b=>b.getBoundingClientRect().left>=-0.1&&
           b.getBoundingClientRect().right<=innerWidth+.1));
      assert.ok(ok,k);
      await p.screenshot({path:path.resolve(out,(live?"live-":"offline-")+k+"-"+w+".png"),fullPage:true});
   };
   await screenshot(1300,"temperature");
   await p.locator('#bars button[data-index="16"]').focus();
   assert.equal(await text("name"),"Board 16");
   await p.locator("#other button").nth(2).click();
   assert.equal(await text("headline"),"Mean change at 35 °C");
   assert.equal(await text("errors"),"451 of 41,200");
   const nativeOption=p.locator('#method option[value="nearer"]');
   const disabled=()=>nativeOption.evaluate(node=>node.disabled && node.matches(":disabled") && node.hasAttribute("disabled"));
   assert.equal(await disabled(),true,"45 degree control must be unavailable on a 35 degree target");
   await p.locator("#method").press("End");
   assert.equal(await p.locator("#method").inputValue(),"always_a","keyboard must skip the disabled option");
   await p.locator("#method").selectOption("scaled");
   await screenshot(320,"changed");
   for(const t of ["5","15","35","45","55"]){
     await p.locator("#degree").selectOption(t);
     assert.equal(await disabled(),t!=="55","native availability on "+t+" C");
     for(const method of Object.keys(doc.experiments[t]).filter(k=>k!=="local")){
       await p.locator("#method").selectOption(method);
       for(const side of Object.keys(doc.experiments[t][method].boards)){
         await p.locator("#layout").selectOption(side);
         const r=thermalStudy(doc,t,method,side);
         assert.equal(await text("errors"),r.errors.toLocaleString("en-US")+" of "+r.total.toLocaleString("en-US"));
         assert.equal((await text("range")).includes("95%"),side==="all");
       }
     }
   }
   await p.locator("#method").selectOption("nearer");
   await p.locator("#degree").selectOption("45");
   assert.equal(await p.locator("#method").inputValue(),"scaled");
   await p.locator("#method").selectOption("always_a");
   await screenshot(350,"control");
   await p.locator("#reset").click();
   assert.equal(await text("name"),"Board 1");
   assert.equal(await text("errors"),"795 of 41,200");
   const [file]=await Promise.all([p.waitForEvent("download"),p.locator('[download]').click()]);
   assert.ok(fs.readFileSync(await file.path()).equals(fs.readFileSync(path.join(base,"boards.csv"))));
   assert.deepEqual(errors,[]);
   console.log("PASS",live?"live":"offline","80 choices, keyboard, narrow and wide, alternate budget and exact CSV");
 }finally{await browser.close();}
})().catch(e=>{
 const line=String(e.stack).match(/temperature\.browser\.cjs:(\d+):/);
 console.error("::error file=test/temperature.browser.cjs,line="+(line?.[1]||1)+"::"+String(e.message).slice(0,240).replaceAll("%","%25").replaceAll("\n"," "));
 console.error(e);process.exitCode=1;
});
