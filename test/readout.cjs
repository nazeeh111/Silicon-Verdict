const {chromium}=require("playwright");
const {resolve}=require("node:path");
const {pathToFileURL}=require("node:url");
const {mkdirSync,readFileSync}=require("node:fs");
const assert=require("node:assert/strict");
const {api,dataset,scenarios}=require("./readout-core.cjs");
const base=resolve("docs/readout");
const out=resolve("build/ui");mkdirSync(out,{recursive:true});
const live=process.argv.includes("--live");
const url="https://nazeeh111.github.io/Silicon-Verdict/readout/";
const number=d=>Number(d.replace("−","-").replace(" ps",""));
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.SV_CHROMIUM,headless:true,timeout:180000});
  try {
    const context=await browser.newContext({offline:!live,viewport:{width:1280,height:900},acceptDownloads:true});
    const page=await context.newPage();
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    page.on("console",e=>{if(e.type()==="error")errors.push(e.text())});
    if(live)for(const name of ["index.html","data.js","compare.js","readout.css","readout.js","../research.css"]) {
      const response=await context.request.get(new URL(name+"?revision="+process.env.GITHUB_SHA,url).href);
      assert.equal(response.status(),200,name);
      assert((await response.body()).equals(readFileSync(resolve(base,name))),name);
    }
    await page.goto(live?url:pathToFileURL(resolve(base,"index.html")).href);
    await page.locator("#sub_graph").waitFor();
    const snap=async name=>{
      const clipped=await page.evaluate(()=>[document.documentElement,...document.querySelectorAll(".experiment,.rail,.numbers,#forecast,#limits,td,th")].filter(x=>x.clientWidth>0&&x.scrollWidth>x.clientWidth+1).map(x=>[x.tagName,x.className,x.scrollWidth,x.clientWidth]));
      assert.deepEqual(clipped,[],name);
      assert.equal(await page.locator(".rail").evaluateAll(rails=>rails.every(rail=>{
        const span=rail.getBoundingClientRect();
        return [...rail.children].every(mark=>{
          const sym=mark.getBoundingClientRect();
          return sym.left>=span.left-.1 && sym.right<=span.right+.1;
        });
      })),true,"timing markers stay inside each scale "+name);
      assert.equal(await page.locator(".channel").count(),5);
      assert.equal(await page.locator(".experiment").count(),8);
      await page.screenshot({path:resolve(out,"readout-"+name+".png"),fullPage:true});
    };
    await snap("desktop");
    assert.match(await page.locator("#count").innerText(),/^2 of 8/);
    assert.match(await page.locator("#show-ff").innerText(),/1289.034.+1315 ps/);
    assert.equal(await page.locator("#forecast tbody .diff").count(),4);
    for(const [width,height] of [[390,844],[320,740],[800,900],[1024,760]]) {
       await page.setViewportSize({width,height});await snap("display-"+width);
    }
    await page.setViewportSize({width:320,height:740});
    // Check all 600 plotted marks on the narrowest screen without screenshots.
    for(const key of api.policies) {
      await page.locator("#method").selectOption(key);
      for(const c of api.corners){
        await page.locator("#corner").selectOption(c);
        for(const item of dataset.rows){
          await page.locator("#"+item.case).click();
          const off=await page.locator(".rail").evaluateAll(rails=>rails.filter(rail=>{
            const r=rail.getBoundingClientRect(),p=rail.querySelector(".point").getBoundingClientRect();
            return p.left<r.left || p.right>r.right || rail.scrollWidth>rail.clientWidth+1;
          }).length);
          assert.equal(off,0,item.case+"/"+key+"/"+c);
        }
      }
    }
    await page.locator("#reset").click();
    await page.setViewportSize({width:1260,height:1000});
    for(const radius of [0,25,50]){
      await page.locator("#radius").fill(String(radius));
      for(const key of api.policies){
        await page.locator("#method").selectOption(key);
        for(const {ref,rating} of scenarios.filter(x=>x.radius===radius&&x.m===key)){
          await page.locator("#"+ref).click();
          assert.equal(await page.locator("#"+ref).getAttribute("aria-pressed"),"true");
          assert.equal(await page.locator("#outcome").innerText(),rating.pass?"Qualifies":"Blocked");
          assert.equal(number(await page.locator("#control").innerText()),rating.H/1000);
          assert.equal(number(await page.locator("#separation").innerText()),rating.W/1000);
          assert.equal(await page.locator("#forecast").isVisible(),ref.startsWith("sub_")&&key==="executed");
          for(const c of api.corners) {
            const d=rating.details[c];
            const expected=d.literal?d.lower/1000+" – "+d.upper/1000+" ps":"No shared period";
            assert.equal(await page.locator("#show-"+c+" strong").innerText(),expected);
          }
        }
      }
      const [file]=await Promise.all([page.waitForEvent("download"),page.locator("#download").click()]);
      assert.equal(file.suggestedFilename(),"four-lanes-"+radius+"ps.csv");
      assert.equal(readFileSync(await file.path(),"utf8"),api.csv(dataset,radius));
    }
    await page.locator("#reset").click();await page.locator("#show-tt").focus();await page.keyboard.press("Space");
    assert.equal(await page.locator("#corner").inputValue(),"tt");
    assert.equal(await page.locator("#forecast tbody .diff").count(),3);
    await page.locator("#method").selectOption("ignoring");
    await page.locator("#sub_graph").click();
    await snap("blocked");
    assert.deepEqual(errors,[]);
    console.log("PASS",live?"deployed":"offline","120 readings, 360 corner intervals, 1440 downloaded entries.");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
