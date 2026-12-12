// Isolated offline replay or checks against the public GitHub Pages deployment.
const { chromium }=require('playwright');
const { resolve }=require('node:path');
const { pathToFileURL }=require('node:url');
const { readFileSync, mkdirSync }=require('node:fs');
const assert=require('node:assert/strict');
(async()=>{
 const folder=resolve('build/ui');
 mkdirSync(folder,{recursive:true});
 const browser=await chromium.launch({headless:true,timeout:360000,executablePath:process.env.SV_CHROMIUM});
 try{
  const live=process.argv.includes('--live');
  const ctx=await browser.newContext({offline:!live,viewport:{width:1440,height:1000},acceptDownloads:true});
  const page=await ctx.newPage();
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',e=>{if(e.type()==='error')errors.push(e.text());});
  page.setDefaultTimeout(120000);
  if(live){
   const origin='https://nazeeh111.github.io/Silicon-Verdict/';
   for(const name of ['index.html','explorer.js','explorer.css','results.js','mark.svg','layouts.js','paths/index.html','paths/data.js','paths/paths.js','paths/paths.css']){
    const file=await ctx.request.get(origin+name+'?build='+process.env.GITHUB_SHA);
    assert.equal(file.status(),200,name);
    assert.ok(readFileSync(resolve('docs',name)).equals(await file.body()),name+' differs from checkout');
   }
   const response=await page.goto(origin);
   assert.equal(response.status(),200);
   console.log('Verified public landing page and ten files against',process.env.GITHUB_SHA);
  }else{
   await page.goto(pathToFileURL(resolve('docs/index.html')).href);
  }
  const size=async(width,height)=>page.setViewportSize({width,height});
  const screen=async(name)=>{
   await page.screenshot({path:resolve(folder,name+'.png'),fullPage:true});
   assert.equal(await page.evaluate(()=>document.body.scrollWidth>innerWidth),false,name);
  };
  await page.locator('#task').waitFor();
  assert.equal(await page.locator('.result').textContent(),'The order reverses');
  await screen('rankings');
  const [d]=await Promise.all([page.waitForEvent('download'),page.locator('#csv').click()]);
  assert.equal(d.suggestedFilename(),'fir35-sv1.csv');
  await d.saveAs(resolve(folder,'fir35.csv'));
  await page.locator('#host').selectOption('linux');
  assert.match(await page.locator('.range-row').first().textContent(),/0\.066/);
  await page.reload();
  assert.equal(await page.locator('#host').inputValue(),'linux');
  await page.locator('#host').selectOption('macos');
  await page.locator('#task').selectOption('add');
  await page.locator('#challenger').selectOption('skew');
  assert.match(await page.locator('.result').textContent(),/Tied/);
  await page.locator('#lens').selectOption('ticks');
  await page.locator('#filter').selectOption('sampled');
  await page.locator('button[data-sort="gates"]').click();
  await page.getByRole('button',{name:'Compare Select'}).click();
  assert.equal(await page.locator('#challenger').inputValue(),'select');
  await page.reload();
  assert.equal(await page.locator('#challenger').inputValue(),'select');
  await page.locator('[data-tab="holdout"]').click();
  await page.locator('[data-policy="direct"]').waitFor();
  await screen('holdout');
  assert.equal(await page.locator('#sv2rows tr').count(),24);
  await page.locator('#sv2rule').selectOption('guarded');
  assert.match(await page.locator('#sv2stats').textContent(),/0\.32/);
  await page.locator('[data-policy="direct"]').click();
  await page.locator('[data-tab="layouts"]').click();
  await page.locator('#windows').waitFor();
  assert.equal(await page.locator('.copy-row').count(),8);
  assert.equal(await page.locator('#libRows tr').count(),7);
  await screen('layouts');
  await page.locator('#macro').selectOption('counter_two');
  await page.locator('#operation').selectOption('held');
  await page.locator('#window').fill('0');
  await page.locator('#point').selectOption('ss');
  await page.reload();
  assert.equal(await page.locator('#operation').inputValue(),'held');
  assert.equal(await page.locator('#point').inputValue(),'ss');
  await page.locator('#macro').selectOption('phase_four');
  await page.locator('#operation').selectOption('select');
  assert.match(await page.locator('#screening-note').textContent(),/fanout/);
  assert.equal(await page.locator('#qualified').textContent(),'0 / 4');
  await page.locator('#macro').selectOption('phase_two');
  await page.locator('#point').selectOption('tt');
  await page.locator('#window').fill('25');
  await page.locator('#libTask').selectOption('sub');
  await page.locator('#mapper').selectOption('fast');
  await page.locator('#libCorner').selectOption('ff');
  await page.locator('#loadFF').selectOption('3');
  const [cases]=await Promise.all([page.waitForEvent('download'),page.locator('#exportLib').click()]);
  await cases.saveAs(resolve(folder,'mapped.csv'));
  assert.equal(cases.suggestedFilename(),'mapped-cases.csv');
  const rows=readFileSync(resolve(folder,'mapped.csv'),'utf8').trim().split(/\r?\n/);
  assert.equal(rows.length,673);
  assert.equal(new Set(rows.slice(1)).size,672);
  await size(390,860);
  await screen('layouts-phone');
  await size(320,860);
  await screen('layouts-small');
  await size(1440,1000);
  await page.locator('[data-tab="chip"]').click();
  await page.locator('.lane').first().waitFor();
  assert.equal(await page.locator('.lane b').nth(8).textContent(),'82');
  await page.locator('#previous').click();
  assert.equal(await page.locator('.lane b').nth(8).textContent(),'7F');
  await page.locator('#capture').click();
  await screen('chip');
  await page.locator('a[href="paths/index.html"]').first().click();
  await page.locator('#comparison button').first().waitFor();
  await screen('paths');
  await page.locator('#corner').selectOption('ss');
  await page.locator('#function').selectOption('add');
  await page.locator('#comparison button').first().click();
  await page.locator('.wordmark').click();
  await page.locator('#operand1').fill('580');
  assert.equal(await page.locator('.lane').count(),0);
  await page.locator('[data-tab="join"]').click();
  await page.locator('#sample').waitFor();
  await screen('join');
  await page.locator('[data-tab="rankings"]').click();
  await page.locator('#task').waitFor();
  for(const width of [1024,768,390,320]){
   await size(width,860);
   await page.waitForFunction(w=>document.documentElement.clientWidth===w, width);
   await screen('rankings-'+width);
  }
  assert.deepEqual(errors,[]);
  console.log('PASS isolated explorer, navigation, CSV, oracle, four responsive widths');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
