// The non-script version is part of the public evidence handoff.
const { chromium } = require('playwright');
const { resolve } = require('node:path');
const { pathToFileURL } = require('node:url');
const { mkdirSync, readFileSync } = require('node:fs');
const assert = require('node:assert/strict');

(async function verify(){
  const shots = resolve('build/ui');
  mkdirSync(shots, { recursive: true });
  const browser = await chromium.launch({headless:true, executablePath:process.env.SV_CHROMIUM});
  try {
    const live = process.argv.includes('--live');
    const origin = live ? 'https://nazeeh111.github.io/Silicon-Verdict/' :
      pathToFileURL(resolve('docs')+'/').href;
    const url=origin+'feedback/index.html';
    const ctx=await browser.newContext({offline:!live,javaScriptEnabled:false});
    if(live) for(const name of ['feedback/index.html','feedback/pulse.css']){
      const response=await ctx.request.get(origin+name+'?build='+process.env.GITHUB_SHA);
      assert.equal(response.status(),200,name);
      assert.deepEqual(await response.body(),readFileSync(resolve('docs',name)));
    }
    const page=await ctx.newPage();
    await page.goto(url);
    assert.match(await page.title(),/Pulse inspector/);
    assert.equal(await page.locator('h1').count(),1);
    assert.match(await page.locator('#stage').textContent(),/1,380 ps/);
    for (const width of [1440,768,390,320]) {
      await page.setViewportSize({width,height:900});
      const result=await page.evaluate(()=>[innerWidth,document.body.scrollWidth]);
      assert.equal(result[0],result[1]);
      await page.screenshot({path:resolve(shots,'scope-print-'+width+'.png'),fullPage:true});
    }
    await ctx.close();
    console.log('PASS pulse record without scripts');
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
