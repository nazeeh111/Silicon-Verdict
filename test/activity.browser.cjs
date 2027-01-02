// Included in the existing read-only directory replay, offline and against Pages.
"use strict";
const fs=require("node:fs");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const assert=require("node:assert/strict");
const cp=require("node:child_process");
module.exports=async function activity(browser,live){
  const ctx=await browser.newContext({offline:!live,acceptDownloads:true,viewport:{width:1200,height:880}});
  try{
    const page=await ctx.newPage(), errors=[];
    page.on("pageerror",e=>errors.push(String(e)));
    const disk=path.resolve("docs/activity/index.html");
    const address=live?"https://nazeeh111.github.io/Silicon-Verdict/activity/":pathToFileURL(disk).href;
    await page.goto(address);
    await page.locator("#viewer").waitFor();
    const same=(id,text)=>page.locator("#"+id).textContent().then(v=>assert.equal(v,text));
    await same("action","Count one more event");
    assert.equal(await page.locator("#source").textContent(),fs.readFileSync(disk,"utf8").split('id="source">')[1].split("</script>")[0]);
    const widths=[320,330,375,390,420,540,541,768,820,821,914,992,1000,1001,1180,1280,1440];
    for (const width of widths){
      await page.setViewportSize({width,height:850});
      await page.locator("#gaps button[data-value='180']").click();
      await same("action","Choose SOP");
      const defects=await page.evaluate(()=>{
        const issues=[...document.querySelectorAll("button,select,.digits,.lead,.bar output")].filter(x=>x.clientWidth>0&&x.scrollWidth>x.clientWidth+1).map(x=>x.id||x.textContent);
        if(document.documentElement.scrollWidth>innerWidth+1)issues.push("viewport");
        return issues;
      });
      assert.deepEqual(defects,[],"activity controls at width "+width);
      await page.locator("#gaps button[data-value='720']").click();
      await same("action","Count one more event");
      assert.equal(await page.locator("#traceSvg path.series").count(),2);
    }
    const json=[];
    async function save(){
      const [f]=await Promise.all([page.waitForEvent("download"),page.locator("#save2").click()]);
      assert.match(f.suggestedFilename(),/sv-activity-[a-z]+-[0-9]+ps\.json$/);
      json.push(JSON.parse(fs.readFileSync(await f.path(),"utf8")));
      await f.delete();
    }
    await save();
    for(const [i,winner] of [[0,"SOP"],[1,"SOP"],[2,"POS"],[3,"POS"],[4,"POS"]]){
      await page.locator("#reading").selectOption(String(i));
      await same("action","Choose "+winner);
      assert.match(page.url(),new RegExp("&n="+i+"&"));
      await save();
    }
    await page.reload();
    await same("action","Choose POS");
    await page.locator("#err").selectOption("2");
    await same("action","Narrow the count error");
    await save();
    await page.locator("#budget").fill("0.00001");
    assert(await page.locator("#save").isDisabled());
    await page.locator("#budget").fill("0.05");
    await page.locator('[data-preset="pooled/180"]').click();
    await same("action","Resolve the model first");
    assert.equal(await page.locator("#loadRows tr").count(),4);
    await save();
    await page.getByRole("button",{name:"1 fF",exact:true}).click();
    await same("action","Count one more event");
    await save();
    await page.locator("#gaps button[data-value='90']").focus();
    await page.keyboard.press("Enter");
    await same("action","Choose SOP");
    assert.equal(await page.locator("#load").inputValue(),"carry");
    await page.locator('#pairPick button[data-value="2"]').click();
    assert.equal(await page.locator("#pairRows i").count(),8);
    await page.locator('#pathPick button[data-value="1"]').click();
    assert.match(await page.locator("#pulseTitle").textContent(),/^J voltage/);
    const [csv]=await Promise.all([page.waitForEvent("download"),page.locator("#csv").click()]);
    const flat=fs.readFileSync(await csv.path(),"utf8");
    assert.equal(flat.trim().split(/\r?\n/).length,9);
    assert.match(flat,/carry,90,fine,piecewise_linear,even/);
    await csv.delete();
    await save();
    const result=cp.execFileSync("python3",["-B","-m","characterization.pairing.view","--lines"],{
      input:json.map(x=>JSON.stringify(x)).join("\n")+"\n",encoding:"utf8"
    });
    assert.match(result,/Verified 10 browser decisions/);
    assert.deepEqual(errors,[]);
    console.log("Activity verified",widths.length,"widths, 10 exported decisions, keyboard, reload and CSV",live?"live":"offline");
  }finally{await ctx.close()}
};
