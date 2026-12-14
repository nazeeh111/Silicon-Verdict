// Exercise this same editor flow in isolation and in the full explorer.
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {mkdirSync,readFileSync}=require('node:fs');
const {resolve}=require('node:path');
const {pathToFileURL}=require('node:url');

async function studio(page,folder,size,screen){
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
  const labels={period:'Your period · ps',direct:'Direct period · ps',prob:'Strict win chance · %',
    identity:'Entry ID',creator:'Public creator handle',version:'Version',program:'Operations, one per line'};
  for(const [id,text] of Object.entries({
      period:'100000000',direct:'100000000',prob:'100.00001',identity:'a'.repeat(64),
      creator:'b'.repeat(64),version:'v'.repeat(64),program:originalCode.padEnd(4096,' ')+'\nxor 0 1'
  })){
    // Name must be stable when a field gains or clears its error description.
    const field=page.getByRole('textbox',{name:labels[id],exact:true}),initial=await field.inputValue();
    await field.fill('');
    await field.focus();
    await page.keyboard.insertText(text);
    assert.equal(await field.inputValue(),text);
    assert.equal(await field.getAttribute('aria-invalid'),'true');
    assert.ok(await page.locator('#download').isDisabled());
    assert.ok(await page.locator('#preview').isHidden());
    if(id!=='program'){
      assert.equal(await field.getAttribute('aria-describedby'),id+'Issue');
      assert.ok(await page.locator('#'+id+'Issue').isVisible());
    }
    await field.fill(initial);
    assert.equal(await field.getAttribute('aria-invalid'),'false');
    if(id!=='program')assert.equal(await page.locator('#'+id+'Issue').textContent(),'');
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
}

module.exports=studio;

async function standalone(){
  const browser=await require('playwright-core').chromium.launch({executablePath:process.env.SV_CHROMIUM});
  try{
    const page=await browser.newPage({offline:true});
    const errors=[];
    page.on('pageerror',err=>errors.push(err.message));
    const folder=resolve('build/ui');
    mkdirSync(folder,{recursive:true});
    const size=(width,height)=>page.setViewportSize({width,height});
    const screen=async name=>{
      assert.equal(await page.evaluate(()=>document.body.scrollWidth>innerWidth),false,name);
      await page.screenshot({path:resolve(folder,name+'.png'),fullPage:true});
    };
    const url=pathToFileURL(resolve('docs/studio/index.html')).href;
    await page.goto(url);
    await studio(page,folder,size,screen);
    await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
    const failures=await page.evaluate(async()=>(await axe.run(document,{
      runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}
    })).violations.map(v=>[v.id,v.nodes.map(n=>n.target)]));
    assert.deepEqual(failures,[]);

    // At interactive, parsing has finished but deferred scripts have yet to run.
    await page.addInitScript(()=>{
      document.addEventListener('readystatechange',()=>{
        if(document.readyState==='interactive')document.getElementById('program').value='add 0';
      });
    });
    await page.reload();
    assert.match(await page.locator('#check').textContent(),/Node 2/);
    await page.locator('#reset').press('Enter');
    assert.match(await page.locator('#check').textContent(),/65,536/);
    await page.locator('#restore').press('Enter');
    assert.equal(await page.locator('#program').inputValue(),'add 0');
    assert.deepEqual(errors,[]);
    console.log('Checked early edits, recovery, export, accessibility and 320/390/768/1024 px layouts.');
  }finally{await browser.close()}
}
if(require.main===module)standalone().catch(err=>{console.error(err);process.exitCode=1});
