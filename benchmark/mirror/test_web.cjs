/* Finite control and adaptive replay behind the offline explorer. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const calc=require('../../docs/mirror/decision.js');
const order=[0,1,2,3,4,5], other=[5,4,3,2,1,0];
const left=[100,101,200,300,400,50100];
assert.equal(calc(left,new Map(),order).upper, null);
assert.equal(calc(left,new Map(),order).next,0);
assert.equal(calc(left,new Map([[1,299]]),order).upper,299);
assert.equal(calc(left,new Map([[1,299]]),other).next,2);
assert.equal(calc(left,new Map([[0,10]]),order).certified,true);
assert.equal(calc(left,new Map([[0,10]]),order).strict,false);
assert.equal(calc(left,new Map(order.map((i)=>[i,i===0?1:50101])),order).strict,true);
assert.equal(calc(left,new Map(order.map((i)=>[i,i===0?1:50100])),order).strict,false);
assert.throws(()=>calc(left,new Map([[2,0]]),order));
assert.throws(()=>calc(left,new Map(),[0,0,1,2,3,4]));
assert.throws(()=>calc(left,new Map([["0",2]]),order));
if(process.argv.includes('--controls')) process.exit(0);
const doc=n=>JSON.parse(fs.readFileSync(path.join(__dirname,'records',n+'.json'),'utf8'));
const data=fs.readFileSync(path.join(__dirname,'../../docs/mirror/data.js'),'utf8');
assert(data.startsWith('const SV_MIRROR = ') && data.endsWith(';\n'));
const view=JSON.parse(data.slice('const SV_MIRROR = '.length,-2));
const truth=doc('certificates');
const first=doc('before-left');
const last=doc('before-right');
const under=doc('right');
const labels=first.method_order;
assert.deepEqual(view.methods,labels);
assert.equal(view.tasks.length,51);
let sets=0,steps=0;
for (const item of view.tasks){
  const id=item.id;
  assert.deepEqual(item.left,labels.map(m=>last.features[id][m].left_tt));
  const right=labels.map(m=>under.panel.find(r=>r.task===id&&r.method===m).right);
  assert.deepEqual(item.right,right.map(row=>row.eligible?row.views.tt.period_fs:null));
  assert.deepEqual(item.unavailable,order.filter(i=>!right[i].eligible));
  // Test the arithmetic in the locked full table, keeping diagnostic values
  // out of the interactive data. The browser withholds rejected candidates.
  const diagnostic=right.map(row=>row.views.tt.period_fs);
  for(const key of ['baseline','learned']) {
    assert.deepEqual(item[key],last.decisions[id][key].map(x=>labels.indexOf(x)));
    let current=new Map();
    for(const response of truth[id].priority[key]) {
      const q=calc(item.left,current,item[key]);
      assert.deepEqual(Array.from(current.keys()).map(i=>labels[i]),response.completed);
      assert.equal(labels[q.leader??q.next],response.choice);
      if (response.certificate) {
        assert.equal(q.lower,response.certificate.lower_fs);
        assert.equal(q.upper,response.certificate.upper_fs);
        assert.equal(q.certified,response.certificate.certified);
        assert.equal(q.strict,response.certificate.robust_unique);
      }
      if(q.next!==null)current.set(q.next,diagnostic[q.next]);
      ++steps;
    }
  }
  const sizes=[],strict=[];
  for(let mask=0;mask<64;mask++){
    let opened=new Map(order.filter(i=>mask&(1<<i)).map(i=>[i,diagnostic[i]]));
    const q=calc(item.left,opened,item.baseline);
    const optimum=Math.min(...order.map(i=>Math.max(item.left[i],diagnostic[i])));
    assert(q.lower<=optimum && (q.upper===null||optimum<=q.upper));
    if(q.certified) sizes.push(opened.size);
    if(q.strict) strict.push(opened.size);
    ++sets;
  }
  assert.equal(Math.min(...sizes),truth[id].complete.minimum);
  assert.equal(strict.length?Math.min(...strict):null,truth[id].complete.strict_minimum);
}
assert.equal(sets,3264);
assert.equal(steps,714);
console.log('PASS',sets,'partial views and',steps,'recorded budget cases');

assert.deepEqual(view.tasks.filter(x=>x.unavailable.length).map(x=>x.id),['k27x31']);
assert.deepEqual(view.matched,doc('sensitivity').complete_case);
assert.deepEqual(view.trace.path,doc('witness').paths['_159_:B']);
assert.deepEqual(view.trace.report,doc('remedy-report').policies);
