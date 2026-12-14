// Isolated offline replay or checks against the public GitHub Pages deployment.
const { chromium }=require('playwright');
require('../benchmark/mirror/test_web.cjs');
const { resolve }=require('node:path');
const { pathToFileURL }=require('node:url');
const { readFileSync, mkdirSync }=require('node:fs');
const assert=require('node:assert/strict');
const { createHash }=require('node:crypto');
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
   for(const name of ['index.html','explorer.js','explorer.css','results.js','mark.svg','layouts.js','paths/index.html','paths/data.js','paths/paths.js','paths/paths.css','exercise/index.html','exercise/data.js','exercise/coverage.css','exercise/coverage.js','decisions/index.html','decisions/trial.css','decisions/data.js','decisions/grid.js','decisions/trial.js','studio/index.html','studio/studio.css','studio/studio.js','oscillators/index.html','oscillators/data.js','oscillators/device.css','oscillators/device.js','research.css','tile/index.html','tile/data.js','tile/tile.css','tile/tile.js','charging/index.html','charging/data.js','charging/charge.css','charging/charge.js','recoding/index.html','recoding/data.js','recoding/recoding.js','recoding/recoding.css','portability/index.html','portability/data.js','portability/study.css','portability/study.js','mirror/index.html','mirror/decision.js','mirror/mirror.js','mirror/data.js','mirror/mirror.css','mirror/trace.js']){
    const file=await ctx.request.get(origin+name+'?build='+process.env.GITHUB_SHA);
    assert.equal(file.status(),200,name);
    assert.ok(readFileSync(resolve('docs',name)).equals(await file.body()),name+' differs from checkout');
   }
   const response=await page.goto(origin);
   assert.equal(response.status(),200);
   console.log('Verified public landing page and all named assets against',process.env.GITHUB_SHA);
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
  const compact=await page.locator('#buildTable').evaluate(x=>x.scrollWidth<=x.clientWidth);
  assert.ok(compact,'small build table fits');
  await page.locator('[aria-controls="buildTable"]').click();
  assert.equal(await page.locator('[aria-controls="buildTable"]').getAttribute('aria-expanded'),'true');
  await page.locator('[aria-controls="buildTable"]').click();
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
  await page.locator('.grid').screenshot({path:resolve(folder,'path-figure.png')});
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
  await size(1440,1000);
  await page.locator('[data-tab="layouts"]').click();
  await page.locator('a[href="exercise/index.html"]').first().click();
  await page.locator('#matrix button').first().waitFor();
  assert.equal(await page.locator('#matrix button').count(),96);
  assert.equal(await page.locator('#matrix button.lim').count(),12);
  assert.equal(await page.locator('#layout').inputValue(),'counter_two');
  assert.match(await page.locator('#details').textContent(),/at least one other gate input/);
  await screen('path-coverage');
  await page.locator('[data-bit="0"]').click();
  assert.match(await page.locator('#details').textContent(),/First match in the frozen workload/);
  await page.keyboard.press('ArrowLeft');
  assert.equal(await page.locator('[data-bit="1"]').getAttribute('aria-pressed'),'true');
  await page.locator('#population').selectOption('free');
  await page.locator('#layout').selectOption('phase_four');
  assert.ok(await page.locator('#excluded').isVisible());
  await page.locator('#layout').selectOption('phase_two');
  await page.locator('#corner').selectOption('ff');
  await page.locator('[data-bit="32"]').click();
  assert.match(await page.locator('#details').textContent(),/second timing query/);
  await page.reload();
  await page.locator('#matrix button').first().waitFor();
  assert.equal(await page.locator('#population').inputValue(),'free');
  assert.equal(await page.locator('[data-bit="32"]').getAttribute('aria-pressed'),'true');
  const [sheet]=await Promise.all([page.waitForEvent('download'),page.locator('#export').click()]);
  assert.equal(sheet.suggestedFilename(),'phase_two-ff-paths.csv');
  await sheet.saveAs(resolve(folder,'exercise.csv'));
  const entries=readFileSync(resolve(folder,'exercise.csv'),'utf8').trim().split(/\r?\n/);
  assert.equal(entries.length,97);
  assert.ok(entries.every(x=>x.split(',').length===17));
  for(const width of [1024,768,390,320]){
    await size(width,860);
    await screen('exercise-'+width);
  }
  await size(1440,970);
  await page.locator('#parent').click();
  await page.locator('a[href="decisions/index.html"]').first().click();
  await page.locator('#comparisons .stage').first().waitFor();
  const builds=await page.locator('#comparisons .stage').count();
  assert.equal(builds,2);
  assert.match(await page.locator('#summary').textContent(),/4 of 4 pass.*SDF 0 of 4.*0 of 4 transfer/);
  assert.match(await page.locator('#verdicts').textContent(),/Copies disagree.*Control also fails/);
  assert.match(await page.locator('#forecast').textContent(),/Skew/);
  assert.match(await page.locator('#verdicts').textContent(),/126.420 ps/);
  assert.equal(await page.locator('#bits .target').count(),4);
  assert.match(await page.locator('#trace').textContent(),/ui_in/);
  const grids=await page.locator('.sweep').allTextContents();
  assert.equal(grids.length,3);
  assert.match(grids[0],/8 levels/);
  assert.match(grids[1],/Control conflicts/);
  assert.match(grids[2],/12 levels.*114 events/);
  const controls=[];
  for(const row of JSON.parse(readFileSync('characterization/toggle/resolution.json','utf8')).rows){
    for(const trial of [row.proposed,row.limit,row.beyond].filter(Boolean)){
      controls.push([trial.corners,trial.radius_ps,trial.delivery_ps,null,trial.grid_ps]);
    }
  }
  for(const row of JSON.parse(readFileSync('characterization/toggle/relative.json','utf8')).rows){
    controls.push([row.corners,row.model_radius_ps,row.delivery_ps,row.anchor_bound_ps,row.grid_ps]);
  }
  const actual=await page.evaluate(rows=>rows.map(([c,r,e,a])=>sweepPlan(c,r,e,a).grid||null),controls);
  assert.deepEqual(actual,controls.map(v=>v[4]));
  await page.locator('#anchor').fill('18');
  assert.match(await page.locator('.sweep').last().textContent(),/Too little room/);
  await page.locator('#anchor').fill('17');
  await page.reload();
  assert.equal(await page.locator('#anchor').inputValue(),'17');
  assert.match(await page.locator('.sweep').last().textContent(),/12 levels/);
  await page.locator('#anchor').fill('10');
  await screen('decisions');
  await page.locator('#arm').selectOption('add_search');
  assert.match(await page.locator('#verdicts').textContent(),/Order reversed.*Control also fails/);
  assert.match(await page.locator('#verdicts').textContent(),/-1194.076 ps/);
  await screen('decisions-reversal');
  await page.locator('#arm').selectOption('add_draw');
  await page.locator('#radius').fill('64');
  assert.match(await page.locator('#verdicts .verdict').first().textContent(),/Gap too small/);
  await page.locator('#arm').selectOption('fir_search');
  await page.locator('#lane').selectOption('3');
  await page.locator('#corner').selectOption('ss');
  await page.reload();
  assert.equal(await page.locator('#arm').inputValue(),'fir_search');
  assert.equal(await page.locator('#corner').inputValue(),'ss');
  assert.equal(await page.locator('#radius').inputValue(),'64');
  assert.equal(await page.locator('#lane').inputValue(),'3');
  assert.match(await page.locator('#forecast').textContent(),/Direct/);
  const saveTrial=page.waitForEvent('download');
  await page.locator('#export').click();
  const csvTrial=await saveTrial;
  await csvTrial.saveAs(resolve(folder,'toggle.csv'));
  const table=readFileSync(resolve(folder,'toggle.csv'),'utf8').trim().split(/\r?\n/);
  assert.equal(table.length,97);
  assert.equal(table.filter(line=>line.includes(',unresolved,')).length,24);
  assert.equal(table.filter(line=>line.includes(',true,')).length,36);
  assert.equal(await page.locator('#trace .trace').count(),1);
  assert.match(await page.locator('#verdicts').textContent(),/No joint path certificate/);
  assert.ok(table.every(line=>line.split(',').length===19));
  for(const width of [1024,768,390,320]){
    await size(width,860);
    await screen('decision-'+width);
  }
  await size(1440,970);
  await page.locator('a[href="../index.html#join"]').click();
  await page.locator('a[href="studio/index.html"]').first().click();
  // The static text area can be ready while the deferred checker is still loading.
  await page.locator('#check:not(:empty)').waitFor();
  await page.locator('#trace button').first().waitFor();
  assert.match(await page.locator('#check').textContent(),/65,536/);
  assert.equal(await page.locator('#trace button').count(),6);
  assert.equal(await page.locator('#values .result b').textContent(),'124');
  await page.locator('[data-node="3"]').click();
  assert.equal(await page.locator('.trace-row.parent').count(),1);
  await screen('studio');
  await page.locator('#program').fill('add 0 1');
  assert.match(await page.locator('#check').textContent(),/A = 0, B = 1.*Got 1, expected 5/);
  await page.locator('#jump').click();
  assert.equal(await page.locator('#a').inputValue(),'0');
  assert.equal(await page.locator('#b').inputValue(),'1');
  assert.equal(await page.locator('#values .result b').textContent(),'1');
  await screen('studio-failure');
  for(const text of ['add 0 2','add 0 1\nxor 0 1','shl 0 0','sub 1 0\nshr 2 8',
       'div 0 1','constructor 0 1','add 0 1\n'.repeat(65),'<svg onload=alert(1)> 0 1']){
    await page.locator('#program').fill(text);
    assert.equal(await page.locator('#trace button').count(),0,text);
    assert.ok(await page.locator('#download').isDisabled());
  }
  await page.locator('#target').selectOption('sub');
  await page.locator('#program').fill('sub 0 1');
  assert.equal(await page.locator('#values .result b').textContent(),'255');
  await page.locator('#target').selectOption('add');
  await page.locator('#program').fill('xor 0 1\nand 0 1\nshl 3 1\nadd 2 4');
  assert.match(await page.locator('#check').textContent(),/65,536/);
  for(const [id,x] of Object.entries({period:'8765',direct:'9200',prob:'65.1234',
      identity:'practice',creator:'local-test',version:'v1'}))await page.locator('#'+id).fill(x);
  await page.locator('#source').selectOption('conventional');
  await page.locator('#stage').selectOption('die_pair');
  assert.match(await page.locator('#stageInfo').textContent(),/provisional/);
  await page.locator('#stage').selectOption('ice40_route');
  for(const [id,value] of Object.entries({identity:'../bad',period:'0',direct:'2.5',prob:'100.01'})){
    const input=page.locator('#'+id),previous=await input.inputValue();
    await input.fill(value);assert.ok(await page.locator('#download').isDisabled());await input.fill(previous);
  }
  // Exercise real text insertion. A browser maxlength can otherwise silently
  // submit an allowed prefix of an out-of-range forecast.
  const originalCode=await page.locator('#program').inputValue();
  for(const [id,text] of Object.entries({
      period:'100000000',direct:'100000000',prob:'100.00001',identity:'a'.repeat(64),
      creator:'b'.repeat(64),version:'v'.repeat(64),program:originalCode.padEnd(4096,' ')+'\nxor 0 1'
  })){
    const field=page.locator('#'+id),initial=await field.inputValue();
    await field.fill('');
    await field.focus();
    await page.keyboard.insertText(text);
    assert.equal(await field.inputValue(),text);
    assert.equal(await field.getAttribute('aria-invalid'),'true');
    assert.ok(await page.locator('#download').isDisabled());
    assert.ok(await page.locator('#preview').isHidden());
    await field.fill(initial);
  }
  await page.locator('#a').fill('1250');
  assert.equal(await page.locator('#trace button').count(),0);
  await page.locator('#a').fill('125');
  assert.match(await page.locator('#chanceSummary').textContent(),/651234 ppm/);
  assert.ok(await page.locator('#download').isEnabled());
  const [graph]=await Promise.all([page.waitForEvent('download'),page.locator('#download').click()]);
  assert.equal(graph.suggestedFilename(),'practice.json');
  await graph.saveAs(resolve(folder,'practice.json'));
  const entry=JSON.parse(readFileSync(resolve(folder,'practice.json'),'utf8'));
  assert.equal(entry.forecast.win_ppm,651234);
  assert.equal(entry.nodes.length,4);
  assert.equal(entry.task,'add');
  const digest=createHash('sha256').update(readFileSync(resolve(folder,'practice.json'))).digest('hex');
  if(await page.evaluate(()=>Boolean(globalThis.crypto?.subtle))){
   await page.waitForFunction(hash=>document.getElementById('payloadHash').textContent===hash,digest);
  }else{
   assert.match(await page.locator('#payloadHash').textContent(),/Python/);
  }
  await page.locator('#reset').click();
  assert.match(await page.locator('#message').textContent(),/Practice graph/);
  await page.locator('#restore').press('Enter');
  assert.equal(await page.locator('#program').inputValue(),originalCode);
  assert.equal(await page.locator('#target').inputValue(),'add');
  await page.locator('#reset').click();
  for(const width of [1024,768,390,320]){
   await size(width,860);
   await screen('studio-'+width);
  }
  await size(1440,970);
  await page.locator('.brand').first().click();
  await page.locator('a[href="oscillators/index.html"]').first().click();
  await page.locator('#rules button').first().waitFor();
  const stats=JSON.parse(readFileSync('external/darus/data/report.json','utf8')).panels;
  const browserStats=await page.evaluate(()=>{
    const results=[];
    for(const group of ['biased','zero'])for(const gap of [0,.001,.01])for(const omit of [0,6,7,8,9,10]){
      const items=rows(group,omit,gap);
      results.push({group,gap,omit,values:[0,1,2,3].map(k=>score(items,k))});
    }
    return results;
  });
  for(const item of browserStats){
    const panel=stats[item.group];
    for(const [k,name] of ['central','nearest','additive','learned'].entries()){
      const {n,rate,wrong}=item.values[k];
      const target=item.gap?panel.sensitivity[String(item.gap)][name]:panel.rules[name];
      if(!item.omit){
       assert.equal(n,target.eligible);
       assert.equal(wrong,target.reversals);
       if(n)assert.ok(Math.abs(rate*100-target.mean_regret_pct)<1e-8);
      }else if(!item.gap){
       const shift=(rate-item.values[0].rate)*100;
       assert.ok(Math.abs(shift-target.excluding_dut_difference_pp[item.omit])<1e-8);
      }
    }
  }
  assert.equal(await page.locator('#pairs button').count(),10);
  assert.equal(await page.locator('#chart .point-wrong').count(),83);
  await page.locator('#index').fill('42');
  await screen('external');
  await page.locator('#omit').selectOption('7');
  assert.equal(await page.locator('#pairs button').count(),6);
  assert.match(await page.locator('#result').textContent(),/central reading has less/);
  await page.locator('#omit').selectOption('all');
  await page.locator('[data-rule="1"]').click();
  await page.locator('[data-pair="07-09"]').click();
  await page.locator('#cut').selectOption('10');
  await page.reload();
  assert.equal(await page.locator('#cut').inputValue(),'10');
  assert.equal(await page.locator('#chart .point-wrong').count(),10);
  const [historyCSV]=await Promise.all([page.waitForEvent('download'),page.locator('#export').click()]);
  await historyCSV.saveAs(resolve(folder,'external.csv'));
  const historyRows=readFileSync(resolve(folder,'external.csv'),'utf8').trim().split(/\r?\n/);
  assert.equal(historyRows.length,2807);
  assert.ok(historyRows.slice(1).every(r=>r.startsWith("external_historical_reanalysis,")));
  await page.locator('#group').selectOption('zero');
  assert.equal(await page.locator('#chart .point-wrong').count(),0);
  await page.locator('#group').selectOption('biased');
  await page.locator('#cut').selectOption('0');
  await page.locator('[data-pair="07-09"]').click();
  for(const width of [1024,768,390,320]){
    await size(width,860);
    await screen('external-'+width);
  }
  await size(1440,970);
  await page.locator('a.brand').first().click();
  await page.locator('a[href="tile/index.html"]').first().click();
  await page.locator('#matrix button').first().waitFor();
  const panelOutcomes=readFileSync('asic/accumulator/outcomes.csv','utf8').trim().split('\n').slice(1).map(s=>s.split(','));
  assert.equal(panelOutcomes.length,40);
  assert.equal(await page.locator('#matrix button').count(),20);
  assert.match(await page.locator('#tally').textContent(),/1 of 12.*8 lack.*4 of 4/);
  assert.match(await page.locator('#interpretation').textContent(),/396.034 ps/);
  assert.match(await page.locator('#interpretation').textContent(),/Signs reversed, gap unresolved/);
  await screen('tile');
  await page.locator('#radius').fill('3');
  assert.match(await page.locator('#interpretation').textContent(),/Opposite order clears/);
  await page.locator('#radius').fill('25');
  for(const setName of ['carry','frozen']){
    await page.locator('#question').selectOption(setName);
    for(const model of ['sta','sdf']){
      await page.locator('#model').selectOption(model);
      for(const row of panelOutcomes.filter(r=>r[2]===setName)){
        const cell=page.locator(`[data-k="${row[1]}"][data-a="${row[3]}"]`);
        const expectedPass=Number(row[model==='sta'?11:14])===1;
        assert.equal(await cell.evaluate(n=>n.classList.contains('pass')),expectedPass);
        assert.equal(await cell.textContent()==='—',row[12]==='');
      }
    }
  }
  await page.locator('#model').selectOption('sta');
  await page.locator('[data-k=area2][data-a=add_search]').click();
  assert.match(await page.locator('#interpretation').textContent(),/Pair gap too small/);
  await page.locator('#radius').fill('1');
  assert.match(await page.locator('#interpretation').textContent(),/Clears both/);
  await page.locator('[data-k=area1][data-a=fir_search]').click();
  await page.reload();
  assert.equal(await page.locator('#radius').inputValue(),'1');
  assert.match(await page.locator('#interpretation').textContent(),/No shared path/);
  assert.doesNotMatch(await page.locator('#interpretation').textContent(),/234\.996/);
  await page.locator('#focus').selectOption('clock');
  assert.match(await page.locator('#key').textContent(),/Clock buffers/);
  await screen('tile-missing');
  await page.locator('#focus').selectOption('paths');
  await page.locator('#radius').fill('25');
  await page.locator('[data-k=area3][data-a=add_search]').click();
  const [tileFile]=await Promise.all([page.waitForEvent('download'),page.locator('#export').click()]);
  await tileFile.saveAs(resolve(folder,'tile.csv'));
  const tileCSV=readFileSync(resolve(folder,'tile.csv'),'utf8').trim().split('\n').slice(1);
  assert.equal(tileCSV.length,20);
  assert.equal(tileCSV.filter(row=>row.includes('No shared path,,,0,')).length,8);
  for(const width of [1024,768,390,320]){
    await size(width,860);await screen('tile-'+width);
  }
  await size(1440,970);
  await page.locator('a[href="../charging/index.html"]').first().click();
  await page.locator('#scatter svg').waitFor();
  assert.match(await page.locator('#verdict').textContent(),/Select has/);
  await screen('charging');
  await page.locator('#error').fill('21');
  assert.match(await page.locator('#verdict').textContent(),/Unresolved/);
  await page.locator('#arm').selectOption('add_search');
  assert.match(await page.locator('#verdict').textContent(),/Copies disagree/);
  await page.locator('#load').selectOption('grounded');
  await page.locator('#error').fill('1');
  assert.match(await page.locator('#verdict').textContent(),/Select has/);
  await page.locator('#layout').selectOption('dual');
  await page.locator('#copy').selectOption('1');
  await page.locator('#vector').fill('150');
  await page.reload();
  assert.equal(await page.locator('#vector').inputValue(),'150');
  assert.equal(await page.locator('#load').inputValue(),'grounded');
  assert.equal(await page.locator('#scatter circle').count(),384);
  assert.equal(await page.locator('#eventNumber').textContent(),'151 of 383');
  const [pairedFile]=await Promise.all([page.waitForEvent('download'),page.locator('#export').click()]);
  await pairedFile.saveAs(resolve(folder,'charging.csv'));
  const chargeCSV=readFileSync(resolve(folder,'charging.csv'),'utf8').trim().split('\n').slice(1).map(x=>x.split(','));
  assert.equal(chargeCSV.length,766);
  const inputCSV=readFileSync('characterization/charge/data/contrasts.csv','utf8').trim().split('\n').slice(1);
  const sourceValues=new Map(inputCSV.map(x=>{const [l,k,i,...values]=x.split(',');return [[l,k,i].join(' '),values.map(Number)]}));
  for(const [e,l,a,c,k,i,...numbers] of chargeCSV){
   assert.equal(e,'zero_delay_switching_model');
   assert.equal(l,'dual');assert.ok(k==='7'||k==='5');assert.equal(c,'2');
   assert.deepEqual(numbers.slice(4).map(Number),sourceValues.get([l,k,i].join(' ')));
  }
  await page.locator('#layout').selectOption('reference');
  await page.locator('#load').selectOption('reported');
  await page.locator('#arm').selectOption('fir_draw');
  await page.locator('#error').fill('5');
  const dims=await page.locator('#scatter svg').boundingBox();
  await page.mouse.click(dims.x+dims.width/2,dims.y+dims.height/2);
  for(const width of [1024,768,390,320]){
    await size(width,860);await screen('charging-'+width);
  }
  await size(1440,970);
  await page.locator('a.brand').first().click();
  await page.locator('[data-tab="holdout"]').click();
  await page.locator('#sv3').click();
  await page.locator('#pairs button').first().waitFor();
  assert.equal(await page.locator('#pairs button').count(),12);
  assert.deepEqual(await page.locator('#counts b').allTextContents(),['26.47%','0.18%']);
  assert.match(await page.locator('#cost').textContent(),/5,905 ps/);
  assert.match(await page.locator('#formula').textContent(),/5a.*31b/);
  assert.match(await page.locator('#top').textContent(),/D · Skew/);
  await screen('recoding');
  await page.locator('#variant').selectOption('1');
  assert.match(await page.locator('#prompt').textContent(),/A: balanced/);
  assert.match(await page.locator('#top').textContent(),/A · Binary/);
  await page.locator('[data-filter="k09x17"]').click();
  assert.match(await page.locator('#identity').textContent(),/matching/);
  const [decisionsFile]=await Promise.all([page.waitForEvent('download'),page.locator('#export').click()]);
  await decisionsFile.saveAs(resolve(folder,'sv3.csv'));
  const sv3CSV=readFileSync(resolve(folder,'sv3.csv'),'utf8').trim().split('\n').slice(1).map(r=>r.split(','));
  const frozenCSV=readFileSync('benchmark/recoding/records/decisions.csv','utf8').trim().split('\n').slice(1);
  const sv3Decisions=new Map(frozenCSV.map(r=>{const [task,rule,...values]=r.split(',');return [[task,rule].join('_'),values]}));
  assert.equal(sv3CSV.length,144);
  for(const [e,t,s,k,m,p,b,x,g] of sv3CSV){
   assert.equal(e,'fpga_routing_estimate');assert.equal(s,'median');
   const key=[t,k].join('_'),r=sv3Decisions.get(key);
   assert.deepEqual([m,p,b],r.slice(0,3));
   assert.equal(+x,p-b);assert.ok(Math.abs(+g-100*r[3])<1e-8);
   sv3Decisions.delete(key);
  }
  assert.equal(sv3Decisions.size,0);
  await page.locator('#rule').selectOption('residual');
  await page.locator('#base').selectOption('direct');
  assert.match(await page.locator('#comparison').textContent(),/−33.55 to −10.90/);
  await page.locator('#task').selectOption('k17x19');
  await page.locator('#seed').selectOption('3');
  await page.locator('#rule').selectOption('signed');
  await page.reload();
  assert.equal(await page.locator('#task').inputValue(),'k17x19');
  assert.equal(await page.locator('#seed').inputValue(),'3');
  assert.match(await page.locator('#counts').textContent(),/10\/12 best/);
  assert.match(await page.locator('#comparison').textContent(),/Single-seed/);
  await page.locator('#seed').selectOption('0');
  assert.match(await page.locator('#cost').textContent(),/304 ps/);
  for(const width of [1024,768,390,320]){
    await size(width,860);await screen('recoding-'+width);
  }
  await size(1440,970);
  await page.locator('a.brand').first().click();
  await page.locator('[data-tab="holdout"]').click();
  await page.locator('#sv4').click();
  await page.locator('#filters button').first().waitFor();
  assert.equal(await page.locator('#filters button').count(),12);
  assert.match(await page.locator('#cost').textContent(),/191\.656 ps.*9\.724%/);
  assert.match(await page.locator('#reversals').textContent(),/15 of 72/);
  assert.match(await page.locator('#aggregate').textContent(),/1\.188%/);
  await screen('sv4');
  const sv4=new Map(readFileSync('benchmark/portability/records/decisions.csv','utf8')
    .trim().split('\n').slice(1).map(line=>{
     const [task,rule,method,cost,best,excess,regret]=line.split(',');
     return [task+'_'+rule,{method,cost,best,excess,regret}];
    }));
  const [export4]=await Promise.all([page.waitForEvent('download'),page.locator('#export').click()]);
  await export4.saveAs(resolve(folder,'sv4.csv'));
  const sv4rows=readFileSync(resolve(folder,'sv4.csv'),'utf8').trim().split('\n');
  assert.equal(sv4rows.shift(),'evidence,view,task,rule,method,cost_fs,best_fs,excess_fs,regret_pct');
  assert.equal(sv4rows.length,144);
  for(const line of sv4rows){
   const [ev,v,t,r,m,c,b,x,pct]=line.split(','),key=t+'_'+r,ref=sv4.get(key);
   assert.equal(ev,'asic_implementation_model');assert.equal(v,'routed');
   assert.deepEqual([m,c,b,x],[ref.method,ref.cost,ref.best,ref.excess]);
   assert.ok(Math.abs(+pct-100*ref.regret)<1e-8);sv4.delete(key);
  }
  assert.equal(sv4.size,0);
  await page.locator('#rule').selectOption('ideal');
  const ideal=await page.locator('#filters').innerText();
  await page.locator('#rule').selectOption('residual');
  assert.equal(await page.locator('#filters').innerText(),ideal);
  assert.match(await page.locator('#aggregate').textContent(),/0\.081%/);
  await page.locator('#predictor').selectOption('ideal');
  assert.match(await page.locator('#reversals').textContent(),/7 of 72/);
  await page.locator('[data-task="k03x27"]').click();
  assert.match(await page.locator('#warnings').textContent(),/Binary \(1\)/);
  const fixture=JSON.parse(readFileSync('benchmark/portability/records/physical.json','utf8')).panel;
  for(const side of ['left','right'])for(const cell of ['tt','ff','ss']){
    await page.locator('#view').selectOption(side+'_'+cell);
    const costs=fixture.filter(r=>r.task==='k03x27').map(r=>r.routes[side].views[cell].period_fs);
    assert.deepEqual(await page.locator('#chart > div:last-child .rank span').allTextContents(),
       costs.sort((a,b)=>a-b).map(n=>(n/1e6).toFixed(6)));
  }
  await page.reload();
  assert.equal(await page.locator('#view').inputValue(),'right_ss');
  assert.match(await page.locator('#formula').textContent(),/3a.*27b/);
  await page.locator('#exception').click();
  assert.match(await page.locator('#cost').textContent(),/Binary.*Skew.*68\.588 ps/);
  for(const width of [1024,768,390,320]){
    await size(width,860);await screen('sv4-'+width);
  }
  await size(1440,1000);
  await page.locator('header .brand').click();
  await page.locator('[data-tab="holdout"]').click();
  await page.locator('#mirror').click();
  await page.locator('#rows button').first().waitFor();
  const readMirror=name=>JSON.parse(readFileSync('benchmark/mirror/records/'+name+'.json'));
  const both=readMirror('certificates'), before=readMirror('before-right'), secondary=readMirror('sensitivity');
  const evaluate=async(id,method)=>{
    await page.locator('#task').selectOption(id);
    await page.locator('#policy').selectOption(method);
    const steps=both[id].priority[method];
    const q=page.locator('#next'), title=page.locator('#headline');
    assert.equal(await title.textContent(),'Start with '+capitalize(steps[0].choice));
    for (const m of steps.at(-1).completed){
      assert.equal(await q.textContent(),'Reveal '+capitalize(m));
      await q.click();
    }
    assert.equal(await q.isDisabled(),true);
    assert.equal(await title.textContent(),capitalize(steps.at(-1).choice)+' is optimal');
    assert.equal(await page.locator('#loss').textContent(),'0.000%');
  };
  function capitalize(s){return s[0].toUpperCase()+s.slice(1)}
  assert.equal(await page.locator('#task').inputValue(),'k13x23');
  assert.equal(await page.locator('#task option').count(),51);
  await screen('mirror');
  assert.deepEqual(errors,[]);
  assert.equal(await page.locator('#meter span').count(),6);
  await evaluate('k13x23','baseline');
  await page.reload();
  assert.match(await page.locator('#headline').textContent(),/optimal/);
  await page.locator('#undo').click();
  assert.equal(await page.locator('#next').isDisabled(),false);
  await evaluate('k13x23','learned');
  assert.match(await page.locator('#sensitivity').textContent(),/cannot be established/);
  await page.locator('#radius').selectOption('1');
  assert.match(await page.locator('#sensitivity').textContent(),/exceeds 2 ps/);
  await page.locator('#radius').selectOption('25');
  const marginRecords=readMirror('margins');
  const radius25=marginRecords.records['25'];
  const extra=Object.keys(radius25).find(t=>radius25[t].baseline.length>radius25[t].nominal_min);
  await evaluate(extra,'baseline');
  assert.equal(await page.locator('#marginCall').isVisible(),true);
  for(const label of radius25[extra].baseline.slice(radius25[extra].nominal_min)){
    assert.equal(await page.locator('#marginCall').textContent(),'Check '+capitalize(label)+' for the margin');
    await page.locator('#marginCall').click();
  }
  assert.equal(await page.locator('#marginCall').isVisible(),false);
  const three=Object.keys(both).find(t=>both[t].priority.baseline.at(-1).completed.length===3&&secondary.complete.includes(t));
  await evaluate(three,'baseline');
  await page.locator('#reset').click();
  await page.getByRole('button',{name:'Reveal right cost for Direct'}).click();
  assert.match(await page.locator('#progress').textContent(),/^1 of 6/);
  await page.locator('#whole summary').click();
  assert.equal(await page.locator('#cohort').inputValue(),'complete');
  const checkBars=async expected=>assert.deepEqual((await page.locator('#calls strong').allTextContents()).map(Number),expected);
  const matched=secondary.complete_case.resources;
  await checkBars([matched.exact_minimum,matched.priorities.baseline.calls,matched.priorities.learned.calls,marginRecords.radius_ps['25'].minimum,matched.all_right]);
  await page.locator('#cohort').selectOption('all');
  assert.match(await page.locator('#sampleNote').textContent(),/diagnostic/);
  const total=readMirror('scores');
  await checkBars([total.minimum_calls,total.budget.baseline.at(-1).calls,total.budget.learned.at(-1).calls,306]);
  await page.locator('#cohort').selectOption('complete');
  const [downloadPairs]=await Promise.all([page.waitForEvent('download'),page.locator('#save').click()]);
  await downloadPairs.saveAs(resolve(folder,'mirror.csv'));
  const exportPairs=readFileSync(resolve(folder,'mirror.csv'),'utf8').trim().split('\n').slice(1).map(x=>x.split(','));
  assert.equal(exportPairs.length,306);
  assert.deepEqual(exportPairs.filter(x=>x[7]!=='1').map(x=>x.slice(0,5)),[['k27x31','signed','1843803','','']]);
  let quoted=0;
  const readRight=readMirror('right').panel;
  for(const [t,m,l,r,w,p,s,ok] of exportPairs){
    assert.equal(Number(l),before.features[t][m].left_tt);
    assert.equal(Number(p),before.features[t][m].corrected_fs);
    const row=readRight.find(v=>v.task===t&&v.method===m).right;
    assert.equal(ok==='1',row.eligible);
    assert.equal(s,both[t].task_status);
    if(ok==='1'){
      assert.equal(Number(r),row.views.tt.period_fs);
      assert.equal(Number(w),Math.max(Number(l),Number(r)));
      quoted++;
    }
  }
  assert.equal(quoted,305);
  await page.locator('#wire summary').click();
  assert.match(await page.locator('#connection').textContent(),/two-node/);
  assert.match(await page.locator('#distance').textContent(),/13.14.*4 layer changes/);
  assert.equal(await page.locator('#route text').count(),6);
  await page.locator('#sink').selectOption('_109_:B');
  assert.match(await page.locator('#connection').textContent(),/both connect/);
  await page.locator('#sink').selectOption('_159_:B');
  await page.locator('#examine').click();
  assert.equal(await page.locator('#headline').textContent(),'No certificate');
  assert.equal(await page.locator('#rows .missing').count(),1);
  assert.equal(await page.locator('#next').isDisabled(),true);
  await page.locator('#reveal').click();
  assert.equal(await page.locator('#rows .leader').count(),0);
  assert.equal(await page.locator('#headline').textContent(),'No certificate');
  assert.equal(await page.locator('#reveal').isDisabled(),true);
  assert.equal(await page.locator('#loss').textContent(),'Unavailable');
  assert.equal(await page.locator('#rows').getByRole('button').count(),0);
  for(const width of [1440,1024,768,390,320]){
    await size(width,860);await screen('mirror-rejection-'+width);
  }
  await page.locator('#task').selectOption('k13x23');
  await page.locator('#reveal').click();
  await screen('mirror-compact');
  console.log('PASS paired explorer, all rows, control subsets, three-query case and failed group');
  assert.deepEqual(errors,[]);
  console.log('PASS isolated explorer, navigation, CSV, oracle, four responsive widths');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
