const {chromium}=require("playwright");
const {resolve}=require("node:path");
const {pathToFileURL}=require("node:url");
const {readFileSync,mkdirSync}=require("node:fs");
const assert=require("node:assert/strict");
const {data}=require("./register.cjs");
const base=resolve("docs/register"), out=resolve("build/ui");
const live=process.argv.includes("--live");
const url="https://nazeeh111.github.io/Silicon-Verdict/register/";
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.SV_CHROMIUM,headless:true,timeout:180000});
 try{
  mkdirSync(out,{recursive:true});
  const session=await browser.newContext({acceptDownloads:true,offline:!live});
  if(live)for(const file of ["index.html","scope.js","samples.js","scope.css","../research.css","crossings.csv"]){
    const r=await session.request.get(new URL(file+"?revision="+process.env.GITHUB_SHA,url).href);
    assert.equal(r.status(),200,file);
    assert.ok(readFileSync(resolve(base,file)).equals(await r.body()),"old "+file);
  }
  const page=await session.newPage();
  const problems=[];
  page.on("pageerror",e=>problems.push(e.message));
  page.on("console",msg=>{if(msg.type()==="error")problems.push(msg.text())});
  await page.goto(live?url:pathToFileURL(resolve(base,"index.html")).href);
  await page.locator("#interactive").waitFor();
  const get=id=>page.locator("#"+id);
  assert.equal(await get("verdict").innerText(),"Copies split");
  assert.match(await get("question").innerText(),/18\.03 ps before/);
  async function dimensions(){
    const result=await page.evaluate(()=>{
       if(document.documentElement.scrollWidth>innerWidth)return "horizontal overflow";
       const plot=document.getElementById("plot").getBoundingClientRect();
       const labels=[...document.querySelectorAll("#plot text")];
       const cut=labels.filter(el=>{const b=el.getBoundingClientRect();return b.left<plot.left-1||b.right>plot.right+1;});
       if(cut.length)return "label "+cut[0].textContent;
       for(const el of document.querySelectorAll(".channel, .rule, select, .meter"))
         if(el.scrollWidth>el.clientWidth+1)return el.outerHTML.slice(0,160);
       return "ok";
    });
    assert.equal(result,"ok");
  }
  for(const width of [320,390,768,1024,1366]){
    await page.setViewportSize({width,height:850});
    await get("zoom").click();
    await dimensions();
    await get("full").click();
    await dimensions();
    if(width===320||width===1366)await page.screenshot({path:resolve(out,"register-"+(live?"live-":"")+width+".png"),fullPage:true});
  }
  for(const x of Object.values(data.records)){
    await get("arm").selectOption(x.arm);
    await get("corner").selectOption(x.corner);
    await get("test").selectOption(x.condition);
    const bits=x.lanes.map(lane=>lane.bit);
    assert.equal((await get("copies").innerText()).replace(/\s/g,""),bits.join("")+"·Bit7");
    assert.equal(await page.locator("#forecasts .different").count(),
      ["center","fine"].includes(x.condition)?
      Object.values(x.predictions).flatMap(row=>row.filter((v,k)=>v!==bits[k])).length:0);
    assert.ok((await get("receipt").getAttribute("href")).includes(x.source));
    for(const [i,rec] of x.lanes.entries()){
      await page.locator(".channel").nth(i).click();
      assert.ok((await get("title").innerText()).endsWith("Lane "+rec.lane));
      for(const [z,scale] of [["zoom",240000],["full",1200000]]){
        await get(z).click();
        const points=rec.points.filter(v=>Math.abs(v[0])<=scale);
        assert.equal(Number(await get("cursor").getAttribute("max")),points.length-1);
        assert.deepEqual(await page.locator("polyline").evaluateAll(a=>a.map(v=>v.points.numberOfItems)),Array(3).fill(points.length));
      }
      await get("cursor").press("End");
      assert.equal(Number(await get("cursor").inputValue()),rec.points.length-1);
      const last=rec.points.at(-1);
      for(const [n,id] of ["clk","input","output"].entries()){
        const value=Number((await get(id).innerText()).replace("−","-").replace(" V",""));
        assert.equal(value,last[n+1]/10000);
      }
    }
  }
  await get("reset").click();
  assert.equal(await get("arm").inputValue(),"conventional");
  assert.equal(await get("corner").inputValue(),"ff");
  assert.equal(await get("test").inputValue(),"center");
  const pending=page.waitForEvent("download");
  await get("save").click();
  const download=await pending;
  assert.equal(download.suggestedFilename(),"conventional-ff-center-simulation.csv");
  const raw=readFileSync(await download.path(),"utf8").trim().split("\n").slice(1);
  const panel=data.records["conventional/ff/center"];
  assert.deepEqual(raw,panel.lanes.flatMap(lane=>lane.points.map(pt=>[lane.lane,...pt].join(","))));
  assert.deepEqual(problems,[]);
  console.log("PASS all 120 lane selections at two scales, real CSV download and five widths.");
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
