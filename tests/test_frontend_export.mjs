import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';

const source=(await readFile(new URL('../web/app.js',import.meta.url),'utf8')).replace(/^import .*;\n/,'');
function harness({authenticated=true,online=true,replies=[]}={}) {
 const elements=new Map(),downloads=[],calls=[];
 const element=()=>({value:'',dataset:{},elements:{},hidden:false,disabled:false,
  append(){},replaceChildren(){},setAttribute(){},addEventListener(){},
  querySelector(){return element();},click(){downloads.push(this);}});
 const get=id=>{if(!elements.has(id))elements.set(id,element());return elements.get(id);};
 const sandbox=vm.createContext({console,URL:{createObjectURL:blob=>{sandbox.blob=blob;return 'blob:synthetic';},revokeObjectURL(){}},Blob,AbortController,setTimeout,clearTimeout,
  navigator:{onLine:online},window:{addEventListener(){}},
  document:{documentElement:{},getElementById:get,createElement:element,querySelectorAll:()=>[],addEventListener(){}},
  fetch:async(path,options)=>{calls.push({path,options});const reply=replies.shift();if(reply instanceof Error)throw reply;if(!reply)throw new Error('Unexpected request');return {ok:(reply.status||200)===200,status:reply.status||200,json:async()=>reply.data};}});
 vm.runInContext(source,sandbox);
 vm.runInContext(`owner=true;authenticated=${authenticated};csrf='synthetic-token';state={catalog:{schemaVersion:1,revision:1,titles:[],lists:{self:[],together:[],family:[]}},queue:[{operationId:'pending'}]};render();`,sandbox);
 return {get,downloads,calls,sandbox,run:code=>vm.runInContext(code,sandbox)};
}
const fresh={schemaVersion:1,revision:9,titles:[],lists:{self:[],together:[],family:[]}};
test('export UI and handler reject unauthenticated cached and offline sessions',async()=>{
 for(const options of [{authenticated:false},{online:false}]){
  const h=harness(options);assert.equal(h.get('export').disabled,true);
  await h.get('export').onclick();assert.equal(h.calls.length,0);assert.equal(h.downloads.length,0);
  assert.equal(h.run('state.queue.length'),1);
 }
});
test('export freshly checks session and catalog, downloads only server data, preserves queue',async()=>{
 const h=harness({replies:[{data:{authenticated:true,csrfToken:'fresh-token'}},{data:fresh}]});
 assert.equal(h.get('export').disabled,false);
 await h.get('export').onclick();
 assert.deepEqual(h.calls.map(c=>c.path),['/api/session','/api/catalog']);
 for(const {options} of h.calls){assert.equal(options.cache,'no-store');assert.equal(options.credentials,'same-origin');}
 assert.equal(h.downloads.length,1);assert.deepEqual(JSON.parse(await h.sandbox.blob.text()),fresh);
 assert.equal(h.run('state.queue.length'),1);assert.equal(h.run('state.catalog.revision'),1);
});
test('stale auth flag never exports expired sessions, failed reads, or offline fetches',async()=>{
 for(const replies of [
  [{data:{authenticated:false}}],
  [{data:{authenticated:true,csrfToken:'fresh-token'}},{status:401,data:{error:{message:'synthetic expiry'}}}],
  [new Error('synthetic offline')],
  [{data:{authenticated:true,csrfToken:'fresh-token'}},new Error('synthetic offline')]
 ]){
  const h=harness({replies});await h.get('export').onclick();
  assert.equal(h.downloads.length,0);assert.equal(h.run('authenticated'),false);assert.equal(h.run('csrf'),null);
  assert.equal(h.run('state.queue.length'),1);assert.equal(h.run('state.catalog.revision'),1);
  assert.ok(h.get('error').textContent);assert.equal(h.get('export').disabled,true);
 }
});
