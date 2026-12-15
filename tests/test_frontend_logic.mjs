import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
const source = await readFile(new URL('../web/storage.js', import.meta.url), 'utf8');
const {applyOperation, project, makeOperation, reapplyQueue, safeSourceUrl} = await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'));
const empty = () => ({schemaVersion:1,revision:0,titles:[],lists:{self:[],together:[],family:[]}});
const title = {id:'a',title:'The Amber Observatory',type:'movie',year:null,platform:'',contexts:['self'],status:'unknown',rating:null,comment:'',sourceUrl:'',archived:false};
test('add is immutable and does not invent watched or rating state', () => {
 const c=empty(); const next=applyOperation(c,{type:'add',payload:{title}});
 assert.equal(c.titles.length,0); assert.equal(next.titles[0].status,'unknown'); assert.equal(next.titles[0].rating,null); assert.deepEqual(next.lists.self,['a']);
});
test('contexts reconcile independent ordering, including archived membership',()=>{
 let c=applyOperation(empty(),{type:'add',payload:{title}});
 c=applyOperation(c,{type:'update',payload:{id:'a',changes:{contexts:['family'],status:'watched'}}});
 assert.deepEqual(c.lists.self,[]); assert.deepEqual(c.lists.family,['a']); assert.equal(c.titles[0].rating,null);
 c=applyOperation(c,{type:'archive',payload:{id:'a'}}); assert.equal(c.titles[0].archived,true); assert.deepEqual(c.lists.family,['a']);
 c=applyOperation(c,{type:'restore',payload:{id:'a'}}); assert.equal(c.titles[0].archived,false);
});
test('reorder rejects missing, duplicate, or foreign membership',()=>{
 const c=applyOperation(empty(),{type:'add',payload:{title}});
 for(const ids of [[],['a','a'],['b']]) assert.throws(()=>applyOperation(c,{type:'reorder',payload:{context:'self',ids}}));
 assert.deepEqual(applyOperation(c,{type:'reorder',payload:{context:'self',ids:['a']}}).lists.self,['a']);
});
test('pending revisions fixed at creation; projection never changes confirmed revision',()=>{
 const c=empty(); const op=makeOperation(c,[], 'add',{title},'op1');
 assert.equal(op.baseRevision,0); const q=[op]; const second=makeOperation(c,q,'archive',{id:'a'},'op2');
 assert.equal(second.baseRevision,1); assert.equal(project(c,[...q,second]).revision,0); assert.equal(op.baseRevision,0);
});
test('explicit reapply creates fresh operation IDs and current revision bases',()=>{
 const q=[makeOperation(empty(),[],'add',{title},'old')]; const c=empty(); c.revision=8;
 const next=reapplyQueue(c,q,()=> 'fresh'); assert.equal(next[0].operationId,'fresh'); assert.equal(next[0].baseRevision,8); assert.equal(q[0].operationId,'old');
 assert.throws(()=>reapplyQueue(empty(),[{type:'update',payload:{id:'gone',changes:{title:'x'}}}],()=> 'fresh'));
});
test('links permit only absolute HTTP(S) without credentials',()=>{
 for(const s of ['javascript:alert(1)','data:text/html,test','/api/catalog','https://user:pass@example.invalid','not a url','https:example.invalid']) assert.equal(safeSourceUrl(s),'');
 assert.equal(safeSourceUrl('https://example.invalid/title'),'https://example.invalid/title');
});
test('untrusted title and comment remain literal strings in optimistic data',()=>{
 const literal='<img src=x onerror=alert(1)>';
 const c=applyOperation(empty(),{type:'add',payload:{title:{...title,title:literal,comment:literal}}});
 assert.equal(c.titles[0].title,literal);assert.equal(c.titles[0].comment,literal);
});
test('foreground acknowledgements can drain fixed-revision operations without rebasing',()=>{
 let confirmed=empty(); const first=makeOperation(confirmed,[],'add',{title},'one');
 const second=makeOperation(confirmed,[first],'update',{id:'a',changes:{status:'watched'}},'two');
 const queue=[first,second];
 for(const operation of queue){assert.equal(operation.baseRevision,confirmed.revision);confirmed=applyOperation(confirmed,operation);confirmed.revision++;}
 assert.equal(confirmed.revision,2);assert.equal(confirmed.titles[0].status,'watched');assert.equal(confirmed.titles[0].rating,null);
 assert.deepEqual(queue.map(op=>op.baseRevision),[0,1]);
});
test('service worker intercepts only fixed public shell and never caches runtime responses',async()=>{
 const handlers={},added=[],matched=[];let networkCalls=0;
 const worker=await readFile(new URL('../web/sw.js',import.meta.url),'utf8');
 const cached={cached:true};
 vm.runInNewContext(worker,{URL,Response,self:{location:{origin:'https://example.invalid'},addEventListener:(name,fn)=>handlers[name]=fn,clients:{claim:async()=>{}}},caches:{open:async()=>({addAll:async paths=>added.push(...paths)}),keys:async()=>[],match:async path=>{matched.push(path);return cached;}},fetch:async()=>{networkCalls++;throw new Error('test offline');}});
 let installation;handlers.install({waitUntil:p=>installation=p});await installation;
 assert.deepEqual(added,['/','/index.html','/styles.css','/app.js','/storage.js','/manifest.webmanifest','/icon.svg']);
 for(const path of ['/api/catalog','/api/session','/api/login','/other','/app.js?private=1'])handlers.fetch({request:{url:'https://example.invalid'+path,method:'GET'},respondWith:()=>assert.fail('Private route intercepted')});
 handlers.fetch({request:{url:'https://example.invalid/app.js',method:'POST'},respondWith:()=>assert.fail('Write intercepted')});
 let result;handlers.fetch({request:{url:'https://example.invalid/app.js',method:'GET'},respondWith:p=>result=p});
 assert.equal(await result,cached);assert.equal(networkCalls,1);assert.deepEqual(matched,['/app.js']);
});
