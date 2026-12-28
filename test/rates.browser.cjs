"use strict";

// Exercise the actual GitHub Pages publication and compare it to the checked commit.
const assert = require("node:assert/strict");
const { mkdirSync } = require("node:fs");
const { chromium } = require("playwright");
const { html, doc, cases } = require("./rates.cjs");
const root = "https://nazeeh111.github.io/Silicon-Verdict/";
const url = new URL("rates/", root);
const settings = [0,1,2], pop = 2**65;
assert.ok(process.argv.includes("--live"), "Use --live for published results or node test/rates.cjs for offline checks");
if (process.env.GITHUB_SHA) url.searchParams.set("revision", process.env.GITHUB_SHA);
function checkPercent(s, value, scale=1) {
  const n = Number(value) * 100 / (pop * scale);
  if (s === "<12.5%") return assert.ok(n<12.5 && n>12.499995);
  assert.match(s, /^\d+(?:\.\d+)?(?:e-\d+)?%$/);
  const shown = Number(s.slice(0,-1));
  assert.ok(Math.abs(n-shown) <= 0.0000050001, String(n) + " vs " + s);
  assert.equal(shown >= 12.5, n >= 12.5);
  assert.equal(shown === 0, n === 0);
}
(async () => {
  const browser = await chromium.launch({headless:true, executablePath:process.env.SV_CHROMIUM});
  try {
    mkdirSync("build/ui", {recursive:true});
    const ctx = await browser.newContext();
    const page = await ctx.newPage(), errors = [];
    page.on("pageerror", e => errors.push(e.message));
    const by = id => page.locator("#" + id);
    const response = await page.goto(url.href);
    assert.equal(response.status(), 200);
    assert.ok((await response.body()).equals(Buffer.from(html)), "GitHub Pages has different bytes");
    await by("compare").waitFor({state:"visible"});
    const verify = async (r,b,i) => {
      const expected = doc.runs.find(x => x.rate===r && x.delivery_ps===b).sampled[i];
      assert.deepEqual(await Promise.all(["rate","delivery","budget"].map(id => by(id).inputValue())), [r,b,i].map(String));
      checkPercent(await by("floor").innerText(), expected.floor);
      assert.equal((await by("decide").innerText()).startsWith("Meets"), BigInt(expected.floor) >= 2n**62n);
      const grid = expected.witness;
      assert.equal(await by("requests").innerText(),
        grid ? grid.levels.map(x => x.toLocaleString("en-US")).join(" · ") : "No positive floor at this budget.");
      const actual = await by("fractions").locator("tr").evaluateAll(rows =>
        rows.map(t => Array.from(t.cells, n => n.textContent)));
      assert.equal(actual.length,7);
      for (const [idx,trial] of [grid,expected.transfer].entries()) {
        actual.forEach((row,j) => {
          if (trial === null) assert.equal(row[idx+1],"—");
          else checkPercent(row[idx+1], j===6 ? trial.mass : trial.counts[j], j===6 ? 6 : 1);
        });
      }
      assert.equal((await by("reuse").innerText()).includes("overlapping measurement intervals"), expected.transfer===null);
    };
    const capture = async width => {
      await page.setViewportSize({width,height:880});
      const overflow = await page.evaluate(() => ({
        doc:document.documentElement.scrollWidth-innerWidth,
        clipped:[...document.querySelectorAll("td,th,button,select,#requests,#floor")]
          .filter(t => t.clientWidth && t.scrollWidth > t.clientWidth+2).map(t => t.id || t.textContent)
      }));
      assert.ok(overflow.doc<=1, JSON.stringify({width,overflow}));
      assert.deepEqual(overflow.clipped, [], JSON.stringify({width,overflow}));
      assert.equal(await page.locator(".diagram").isVisible(), width>1044);
      assert.equal(await page.locator(".narrow").isVisible(), width<=1044);
      await page.screenshot({fullPage:true,path:"build/ui/clock-periods-"+width+".png"});
    };
    await verify(56,0,2);
    assert.match(await by("table-note").innerText(), /reconstructed clock intervals/);
    assert.match(await by("table-note").innerText(), /30,781 and 30,832 ps requests overlap by 4 ps/);
    for (const w of [320,390,720,721,1044,1045,1440]) await capture(w);
    for (const rate of [55,57,16,320]) {
      await page.locator('[data-rate="'+rate+'"]').click();
      await verify(rate,0,2);
    }
    for (const b of [0,25]) {
      await by("delivery").selectOption(String(b));
      const group = doc.runs.filter(v => v.delivery_ps===b);
      for (const i of settings) {
        await by("budget").selectOption(String(i));
        const shown = await by("allrates").locator("tr").evaluateAll(rows =>
          rows.map(t => Array.from(t.cells, n => n.textContent)));
        assert.equal(shown.length,84);
        for (const [k,v] of group.entries()) {
          const [rate,best,safer,before] = shown[k];
          assert.equal(Number(rate), v.rate);
          checkPercent(best,v.sampled[i].floor);
          checkPercent(safer,v.symmetric[i].floor);
          const last = v.sampled[i].transfer;
          if (last) checkPercent(before,last.minimum);
          else assert.equal(before,"Overlap");
        }
        for (const rate of [16,22,28,40,56,61,96,160,320]) {
          await by("rate").selectOption(String(rate));
          await verify(rate,b,i);
        }
      }
    }
    await by("find").fill("999");
    assert.equal(await by("allrates").locator("tr").count(),0);
    await by("find").fill("56");
    assert.equal(await by("allrates").locator("tr").count(),1);
    await by("allrates").getByRole("button",{name:"Inspect 56 GSa/s"}).press("Enter");
    await verify(56,25,2);
    assert.equal(await by("rate").evaluate(n=>n===document.activeElement), true);
    const noScript = await browser.newContext({javaScriptEnabled:false,viewport:{width:390,height:850}});
    const fallback = await noScript.newPage();
    await fallback.goto(url.href);
    assert.equal(await fallback.locator("#compare").isVisible(),false);
    assert.equal(await fallback.locator(".narrow tbody tr").count(),3);
    assert.ok((await fallback.locator(".narrow").innerText()).includes("3.125%"));
    assert.deepEqual(errors,[]);
    console.log("Live page matches the checkout. Checked", cases.length*168, "rows, seven sizes and the static fallback.");
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode=1; });
