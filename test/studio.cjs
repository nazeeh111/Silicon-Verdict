// Exercise actual editor handlers and download bytes without a browser or a server.
const assert = require("node:assert/strict");
const {createHash, webcrypto} = require("node:crypto");
const {readFileSync} = require("node:fs");
const {resolve} = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const read = name => readFileSync(resolve(__dirname, "../docs/studio",name), "utf8");
const html = read("index.html"), source = read("studio.js");
const example = html.match(/<textarea id="program"[^>]*>([^<]*)<\/textarea>/)[1];
const values = {program:example, a:"125", b:"1", target:"fir35", stage:"ice40_route",
  period:"8765", direct:"9200", prob:"65.1234", identity:"practice",
  creator:"local-test", version:"v1", source:"conventional"};

function editor(crypto=webcrypto,initialProgram=values.program){
  const files=[];
  const element=()=>({
    textContent:"", dataset:{}, children:[], append(node){this.children.push(node)},
    replaceChildren(){this.children=[]}, setAttribute(k,v){this[k]=v}, click(){}, focus(){}
  });
  const fields=Object.fromEntries([...html.matchAll(/<\w+ [^>]*\bid="(\w+)"[^>]*>/g)].map(
    ([tag,id])=>[id,{...element(),value:values[id]||"",tag}]));
  fields.program.defaultValue=example;
  fields.program.value=initialProgram;
  const ctx=vm.createContext({
    document:{getElementById:id=>fields[id],createElement:element},
    URL:{createObjectURL:file=>{files.push(file);return "blob:test"},revokeObjectURL(){}},
    Blob,TextEncoder,crypto,setTimeout:fn=>fn()
  });
  vm.runInContext(source,ctx);
  const input=(key,text)=>{
    fields[key].value=text;
    (fields[key].oninput||fields[key].onchange)();
  };
  return {fields,files,input};
}

test("overlength inputs stay visible and cannot replace the submission with a prefix",()=>{
  const {fields,files,input}=editor();
  for(const [key,text] of Object.entries({period:"100000000",direct:"100000000",
    identity:"a".repeat(64),creator:"b".repeat(64),version:"v".repeat(64),
    prob:"100.00001",program:example.padEnd(4096," ")+"\nxor 0 1"})){
    assert.doesNotMatch(fields[key].tag,/maxlength/i);
    input(key,text);
    assert.equal(fields[key].value,text);
    assert.equal(fields[key]["aria-invalid"],"true");
    assert.equal(fields.download.disabled,true);
    assert.equal(fields.preview.hidden,true);
    fields.download.onclick();
    assert.equal(files.length,0);
    input(key,values[key]);
    assert.equal(fields.download.disabled,false);
  }
  input("a","1250");
  assert.equal(fields.trace.children.length,0);
  assert.equal(fields.a["aria-invalid"],"true");
  input("a","125");
  assert.equal(fields.trace.children.length,6);
});

test("stale digest promises cannot label a changed or invalid draft",async()=>{
  const pending=[];
  const {fields,input}=editor({subtle:{digest:()=>new Promise(done=>pending.push(done))}});
  input("period","9000");
  pending[1](new Uint8Array(32).fill(9));
  await new Promise(setImmediate);
  assert.equal(fields.payloadHash.textContent,"09".repeat(32));
  pending[0](new Uint8Array(32).fill(4));
  await new Promise(setImmediate);
  assert.equal(fields.payloadHash.textContent,"09".repeat(32));
  input("prob","0");
  input("prob","-1");
  pending[2](new Uint8Array(32).fill(7));
  await new Promise(setImmediate);
  assert.equal(fields.payloadHash.textContent,"");
  assert.equal(fields.preview.hidden,true);
});

test("downloaded bytes match the independently checked original practice file",async()=>{
  const {fields,files,input}=editor();
  fields.download.onclick();
  const bytes=Buffer.from(await files[0].arrayBuffer());
  const digest=createHash("sha256").update(bytes).digest("hex");
  assert.equal(digest,"4df9d5164f1bd86d3b50e550ac8d68defadb4de79dd8c98d09b1240982c7ca24");
  for(let i=0;i<100&&fields.payloadHash.textContent!==digest;i++){
    await new Promise(resolve=>setTimeout(resolve,5));
  }
  assert.equal(fields.payloadHash.textContent,digest);
  assert.equal(fields.byteCount.textContent,bytes.length+" bytes");
  assert.match(fields.chanceSummary.textContent,/651234 ppm/);
  input("identity","a".repeat(63));
  for(const [value,ppm] of [["0",0],["0.0001",1],["99.9999",999999],["100.0000",1000000]]){
    input("prob",value);
    fields.download.onclick();
    assert.equal(JSON.parse(await files.at(-1).text()).forecast.win_ppm,ppm);
  }
});

test("example restore retains target and text and the Python fallback works offline",()=>{
  const {fields,files,input}=editor(null);
  input("target","sub");
  input("program","sub 0 1");
  fields.reset.onclick();
  assert.equal(fields.program.value,example);
  assert.match(fields.message.textContent,/Practice graph/);
  fields.restore.onclick();
  assert.equal(fields.program.value,"sub 0 1");
  assert.equal(fields.target.value,"sub");
  assert.match(fields.check.textContent,/65,536/);
  assert.match(fields.payloadHash.textContent,/Python/);
  fields.download.onclick();
  assert.equal(files.length,1);
});

test("drafts entered before the deferred script load remain editable",()=>{
  const partial=editor(null,"add 0");
  assert.equal(partial.fields.program.value,"add 0");
  assert.match(partial.fields.check.textContent,/Node 2/);
  assert.equal(partial.fields.download.disabled,true);
  partial.input("program",example);
  assert.match(partial.fields.check.textContent,/65,536/);

  const {fields,input}=editor(null,"sub 0 1");
  input("target","sub");
  assert.match(fields.message.textContent,/Ready for independent/);
  fields.reset.onclick();
  assert.equal(fields.program.value,example);
  assert.equal(fields.target.value,"fir35");
  assert.match(fields.message.textContent,/Practice graph/);
  fields.restore.onclick();
  assert.equal(fields.program.value,"sub 0 1");
  assert.equal(fields.target.value,"sub");
  assert.match(fields.check.textContent,/65,536/);
});
