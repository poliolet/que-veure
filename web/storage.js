// Only catalog projections and unsent operations belong in this database.
export function safeSourceUrl(value) {
 if(typeof value!=='string'||!/^https?:\/\//i.test(value)||/[\s\u0000-\u001f]/u.test(value))return '';
 try { const u=new URL(value); return ['http:','https:'].includes(u.protocol)&&!u.username&&!u.password ? u.href : ''; } catch { return ''; }
}
const clone = value => JSON.parse(JSON.stringify(value));
export function applyOperation(catalog, operation) {
 const c=clone(catalog), {type,payload:p}=operation;
 if(type==='add') {
  if(c.titles.some(t=>t.id===p.title.id)) throw new Error('Duplicate title');
  c.titles.push(clone(p.title));
 } else if(type==='reorder') {
  const old=c.lists[p.context];
  if(!old || p.ids.length!==old.length || new Set(p.ids).size!==old.length || p.ids.some(id=>!old.includes(id))) throw new Error('Order membership changed');
  c.lists[p.context]=[...p.ids]; return c;
 } else {
  const t=c.titles.find(t=>t.id===p.id); if(!t) throw new Error('Title no longer exists');
  if(type==='update') Object.assign(t,clone(p.changes));
  else if(type==='archive'||type==='restore') t.archived=type==='archive';
  else throw new Error('Unsupported operation');
 }
 for(const context of ['self','together','family']) {
  const ids=c.titles.filter(t=>t.contexts.includes(context)).map(t=>t.id);
  c.lists[context]=c.lists[context].filter(id=>ids.includes(id));
  for(const id of ids) if(!c.lists[context].includes(id)) c.lists[context].push(id);
 }
 return c;
}
export function project(catalog,queue) { return queue.reduce(applyOperation,catalog); }
export function makeOperation(catalog,queue,type,payload,id=crypto.randomUUID()) {
 return {operationId:id,baseRevision:catalog.revision+queue.length,type,payload:clone(payload)};
}
// Caller must obtain explicit confirmation before invoking this function.
export function reapplyQueue(catalog,queue,newId=()=>crypto.randomUUID()) {
 let projected=catalog;
 return queue.map((op,i)=>{ projected=applyOperation(projected,op); return {...clone(op),operationId:newId(),baseRevision:catalog.revision+i}; });
}
let connection;
async function db() {
 if(!connection) connection=new Promise((resolve,reject)=>{
  const r=indexedDB.open('cinema-private-v1',1);
  r.onupgradeneeded=()=>r.result.createObjectStore('state');
  r.onsuccess=()=>resolve(r.result); r.onerror=()=>reject(r.error);
 });
 return connection;
}
export async function loadState() {
 const d=await db(); return new Promise((resolve,reject)=>{
  const r=d.transaction('state').objectStore('state').get('library');
  r.onsuccess=()=>resolve(r.result||{catalog:null,queue:[]}); r.onerror=()=>reject(r.error);
 });
}
export async function saveState(state) {
 const d=await db(); return new Promise((resolve,reject)=>{
  const tx=d.transaction('state','readwrite');
  tx.objectStore('state').put({catalog:state.catalog,queue:state.queue},'library');
  tx.oncomplete=resolve; tx.onerror=()=>reject(tx.error); tx.onabort=()=>reject(tx.error);
 });
}
export async function purgeState() {
 const d=await db(); return new Promise((resolve,reject)=>{
  const tx=d.transaction('state','readwrite'); tx.objectStore('state').clear();
  tx.oncomplete=resolve; tx.onerror=()=>reject(tx.error);
 });
}
