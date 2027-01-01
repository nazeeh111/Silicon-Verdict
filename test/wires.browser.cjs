// Run from the existing study-directory browser job in checkout and public modes.
"use strict";

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { spawnSync } = require("node:child_process");

module.exports = async function checkWireAccess(browser, live) {
  const context = await browser.newContext({
    offline: !live, acceptDownloads: true,
    viewport: {width:1440,height:960},
  });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", msg => { if (msg.type()==="error") errors.push(msg.text()); });
  page.setDefaultTimeout(30000);
  const saved = [];
  const read = id => page.locator("#"+id).innerText();
  async function record() {
    const [download] = await Promise.all([
      page.waitForEvent("download"),page.locator("#save").click(),
    ]);
    assert.match(download.suggestedFilename(),/^silicon-verdict-[a-z0-9-]+\.json$/);
    const doc=JSON.parse(readFileSync(await download.path(),"utf-8"));
    assert.equal(doc.decision,"HOLD");
    assert.equal(doc.measurements,0);
    assert.equal(doc.physical,false);
    saved.push(doc);
    return doc;
  }
  try {
    const source=resolve("docs/wires/index.html");
    const href=live?"https://nazeeh111.github.io/Silicon-Verdict/wires/?build="+process.env.GITHUB_SHA:pathToFileURL(source).href;
    const reply=await page.goto(href);
    if(live) {
      assert.equal(reply.status(),200);
      assert(readFileSync(source).equals(await reply.body()),"deployed wire viewer differs");
    }
    await page.locator("#app").waitFor({state:"visible"});
    assert.match(await read("headline"),/9 readings establish/);
    assert.match(await read("why"),/53\.70/);
    for(const width of [320,360,375,390,430,480,640,760,761,768,880,881,1024,1100,1101,1280,1440]){
      await page.setViewportSize({width,height:920});
      const layout=await page.evaluate(()=>{
        const map=document.querySelector("#map").getBoundingClientRect();
        return {
          viewport:innerWidth,
          content:document.documentElement.scrollWidth,
          map:map.width,
          buttons:document.querySelectorAll("#list button").length,
          traces:document.querySelectorAll("#map .hit").length,
          chooser:["#case","#cases"].filter(s=>document.querySelector(s).getBoundingClientRect().width>0).length,
        };
      });
      assert.equal(layout.viewport,width);
      assert.equal(layout.content,width,"overflow at "+width);
      assert(layout.map>230&&layout.buttons===9&&layout.traces===9&&layout.chooser===1);
    }
    await page.locator("#small").click();
    assert.match(await read("headline"),/8 readings still allow zero/);
    await page.locator("#low").click();
    assert.equal(await page.locator("#error").inputValue(),"0.00058048035");
    assert.equal((await record()).strict_sign,true);
    await page.locator("#high").click();
    assert.equal(await page.locator("#error").inputValue(),"0.000580480351");
    assert.equal((await record()).strict_sign,false);

    await page.locator("#error").fill("0.01");
    await page.locator("#loss").click();
    assert.match(await read("headline"),/Every single loss/);
    await page.locator("#error").fill("0");
    assert.match(await read("headline"),/Only 1 of 9/);
    // Find a visible point on the actual route, avoiding overlaid nets.
    const route=page.locator('#map path[data-route="4"]');
    await route.scrollIntoViewIfNeeded();
    const pt=await route.evaluate(el=>{
      const matrix=el.getScreenCTM();
      for(let i=1;i<200;i++){
        const p=el.getPointAtLength(el.getTotalLength()*i/200).matrixTransform(matrix);
        if(document.elementFromPoint(p.x,p.y)===el)return [p.x,p.y];
      }
      return null;
    });
    assert(pt,"added wire must be selectable from the map");
    await page.mouse.click(...pt);
    assert.match(await read("picked"),/clknet_3_0_0_clk removed/);
    const safe=await record();
    assert.equal(safe.missing,"clknet_3_0_0_clk");
    assert.equal(safe.strict_sign,true);
    const target=page.locator('#list button[data-wire="0"]');
    await target.focus();
    await page.keyboard.press("Enter");
    assert(await target.evaluate(el=>el===document.activeElement));
    assert.equal((await record()).strict_sign,false);
    await page.locator("#error").fill("0.01");
    await page.locator("#high").click();
    assert.match(await read("headline"),/Any one wire/);
    const backup=await record();
    assert.equal(backup.pool.length,5);
    assert(backup.single_losses.every(v=>v.strict_sign));
    const selected=page.url();
    await page.reload();
    await page.locator("#app").waitFor();
    assert.equal(page.url(),selected);
    assert.deepEqual(await record(),backup);
    await page.setViewportSize({width:360,height:800});
    await page.locator("#case").selectOption("neural108-first");
    assert.equal((await record()).single_losses.filter(v=>v.strict_sign).length,3);
    await page.locator("#error").fill("0.0000000000001");
    assert(await page.locator("#save").isDisabled());
    assert(await page.locator("#result").isHidden());
    assert(await page.locator("#issue").isVisible());
    await page.locator("#error").fill("0.001");
    assert(await page.locator("#result").isVisible());
    assert.deepEqual(errors,[]);
    const proof=spawnSync("python3",["-B","-m","asic.carrytile.early.clock_charge.precision.check_view","--lines"],{
      input:saved.map(row=>JSON.stringify(row)).join("\n")+"\n",encoding:"utf8",timeout:600000,
    });
    assert.equal(proof.status,0,proof.stderr);
    assert(proof.stdout.includes("Verified "+saved.length+" browser-format decisions"));
    console.log("Verified 17 layout widths, DEF path selection, keyboard, URL, limits and",
      saved.length,"exports from the",live?"public":"checkout","wire explorer.");
  } finally {
    await context.close();
  }
};
