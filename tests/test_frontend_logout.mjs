import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
const source=(await readFile(new URL('../web/app.js',import.meta.url),'utf8')).replace(/^import .*;\n/,'');
const storage=await import('data:text/javascript;base64,'+Buffer.from(await readFile(new URL('../web/storage.js',import.meta.url),'utf8')).toString('base64'));
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};};
const flush=()=>new Promise(resolve=>setImmediate(resolve));
const catalog={schemaVersion:1,revision:1,titles:[],lists:{self:[],together:[],family:[]}};
const privateCatalog={...catalog,revision:99,titles:[{id:'synthetic-title',title:'Private synthetic title',comment:'Private synthetic note',type:'movie',platform:'',status:'planned',archived:false,contexts:['self'],sourceUrl:''}],lists:{self:['synthetic-title'],together:[],family:[]}};
function harness(){
 const elements=new Map(),events={},calls=[],downloads=[],writes=[];let disk={catalog,queue:[]},saveGate=null;
 const element=()=>({value:'',dataset:{},elements:{},hidden:false,disabled:false,listeners:{},
  append(){},replaceChildren(){},setAttribute(){},addEventListener(name,fn){this.listeners[name]=fn;},
  querySelector(){return element();},showModal(){this.open=true;},close(value){this.open=false;this.returnValue=value;this.listeners.close?.();},reset(){},focus(){},click(){downloads.push(this);}});
 const get=id=>{if(!elements.has(id))elements.set(id,element());return elements.get(id);};
 const sandbox=vm.createContext({...storage,console,Blob,AbortController,setTimeout,clearTimeout,
  URL:{createObjectURL:()=> 'blob:synthetic',revokeObjectURL(){}},
  navigator:{onLine:true},window:{addEventListener:(name,fn)=>events[name]=fn},
  document:{hidden:false,documentElement:{},getElementById:get,createElement:element,querySelectorAll:()=>[],addEventListener:(name,fn)=>events[name]=fn},
  saveState:async next=>{writes.push(next);if(saveGate)await saveGate.promise;disk=next;},purgeState:async()=>{disk=null;},
  fetch:async path=>{const response=deferred();calls.push({path,...response});const data=await response.promise;if(data instanceof Error)throw data;return {ok:true,status:200,json:async()=>data};}});
 vm.runInContext(source,sandbox);
 const run=code=>vm.runInContext(code,sandbox);
 sandbox.initial=catalog;run('owner=true;authenticated=true;csrf="synthetic";state={catalog:initial,queue:[]};render();');
 return {get,events,calls,downloads,writes,run,disk:()=>disk,holdSave:()=>saveGate=deferred()};
}
async function finishLogout(h,p){assert.equal(h.calls.at(-1).path,'/api/logout');h.calls.at(-1).resolve({});await p;}
function assertPurged(h){assert.equal(h.run('authenticated'),false);assert.equal(h.run('state.catalog'),null);assert.equal(h.run('state.queue.length'),0);assert.equal(h.disk(),null);assert.equal(h.downloads.length,0);}

test('logout reserves busy before confirmation: online/visibility cannot refill after purge',async()=>{
 const h=harness(),logout=h.get('auth-button').onclick();
 h.events.online();h.events.visibilitychange();await flush();
 // The old implementation starts /session here, then waits on a private /catalog.
 const session=h.calls.find(c=>c.path==='/api/session');if(session){session.resolve({authenticated:true,csrfToken:'old'});await flush();}
 const delayed=h.calls.find(c=>c.path==='/api/catalog');
 h.get('confirm-dialog').close('confirm');await flush();await finishLogout(h,logout);
 if(delayed){delayed.resolve(privateCatalog);await flush();}
 assertPurged(h);assert.deepEqual(h.calls.map(c=>c.path),['/api/logout']);assert.equal(h.run('busy'),false);
});
test('cancelled logout releases busy and allows subsequent authenticated synchronization',async()=>{
 const h=harness(),logout=h.get('auth-button').onclick();
 assert.equal(h.run('busy'),true);h.events.online();assert.equal(h.calls.length,0);
 h.get('confirm-dialog').close('cancel');await logout;assert.equal(h.run('busy'),false);
 const sync=h.run('synchronize()');h.calls[0].resolve({authenticated:true,csrfToken:'new'});await flush();
 h.calls[1].resolve({...catalog,revision:2});await sync;
 assert.equal(h.run('state.catalog.revision'),2);assert.equal(h.writes.length,1);
});
test('duplicate logout and mutations/export during confirmation are rejected',async()=>{
 const h=harness(),logout=h.get('auth-button').onclick();
 await h.get('auth-button').onclick();assert.equal(await h.run('enqueue("archive",{id:"synthetic"})'),false);
 await h.get('export').onclick();assert.equal(h.calls.length,0);assert.equal(h.writes.length,0);
 h.get('confirm-dialog').close('confirm');await flush();await finishLogout(h,logout);assertPurged(h);
});
// Simulate a superseded owner whose busy flag was released independently: generation
// checks must protect privacy even when serialization alone no longer owns its task.
for(const phase of ['session','catalog','operation','export','write'])test(`superseded ${phase} continuation cannot restore private data after logout`,async()=>{
 const h=harness();let old,gate;
 if(phase==='write'){
  gate=h.holdSave();old=h.run('persist({catalog:initial,queue:[]})');await flush();
 }else{
  if(phase==='operation')h.run('state.queue=[{operationId:"synthetic",type:"reorder",payload:{context:"self",ids:[]}}]');
  old=phase==='export'?h.get('export').onclick():h.run('synchronize()');
  if(phase!=='session'){h.calls[0].resolve({authenticated:true,csrfToken:'old'});await flush();}
  if(phase==='operation'){h.calls[1].resolve(catalog);await flush();}
 }
 const delayed=h.calls.at(-1);h.run('busy=false');const logout=h.get('auth-button').onclick();
 h.get('confirm-dialog').close('confirm');await flush();
 assert.equal(h.calls.at(-1).path,'/api/logout');h.calls.at(-1).resolve({});await flush();
 if(gate){gate.resolve();await logout;}else{await logout;delayed.resolve({...privateCatalog,authenticated:true});}
 await old;assertPurged(h);assert.equal(h.run('busy'),false);
});
test('stale failure/finally cannot release logout reservation or overwrite its status',async()=>{
 const h=harness(),old=h.run('synchronize()');
 const stale=h.calls[0];h.run('busy=false');const logout=h.get('auth-button').onclick();
 stale.resolve(new Error('synthetic stale failure'));await old;
 assert.equal(h.run('busy'),true);assert.equal(h.run('loggingOut'),true);
 assert.notEqual(h.get('error').textContent,'synthetic stale failure');
 h.get('confirm-dialog').close('confirm');await flush();await finishLogout(h,logout);assertPurged(h);
});
test('failed logout releases reservation without purging pending data',async()=>{
 const h=harness(),logout=h.get('auth-button').onclick();
 h.get('confirm-dialog').close('confirm');await flush();h.calls[0].resolve(new Error('synthetic logout failure'));await logout;
 assert.equal(h.run('busy'),false);assert.equal(h.run('loggingOut'),false);
 assert.equal(h.run('authenticated'),true);assert.equal(h.run('state.catalog.revision'),1);assert.ok(h.disk());
});
