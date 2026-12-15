import {safeSourceUrl,project,makeOperation,reapplyQueue,loadState,saveState,purgeState} from './storage.js';
const words={
 en:{eyebrow:'YOUR PRIVATE SCREENING ROOM',heading:'Make room for a good story.',lede:'A little less scrolling. A library chosen by you.',login:'Unlock library',logout:'Log out',password:'Password',library:'Your library',refresh:'Sync now',add:'Add a title',search:'Search titles',platform:'Platform label',type:'Type',status:'Status',view:'View',archiveView:'Show archived',all:'All',self:'Solo',together:'Together',family:'Family',movie:'Film',series:'Series',unknown:'Unknown',planned:'Planned',watching:'Watching',watched:'Watched',dropped:'Dropped',unrated:'Not rated',loved:'Loved',liked:'Liked',neutral:'Neutral',disliked:'Disliked',title:'Title',year:'Year (optional)',contexts:'Lists · choose at least one',rating:'Opinion (optional)',comment:'Comment',sourceUrl:'Source URL (HTTP or HTTPS)',save:'Save changes',cancel:'Cancel',confirm:'Confirm',edit:'Edit',archive:'Archive everywhere',restore:'Restore',source:'Open source',up:'Move up',down:'Move down',empty:'Nothing here yet. Add a title or adjust your filters.',locked:'Unlock to load your library. No sample titles are added.',cached:'Cached library · not yet checked with the server.',offline:'Offline · showing the last saved browser copy.',pending:'unsent changes · stored in this browser, not acknowledged by the server.',synced:'Up to date · confirmed by the server.',expired:'Session unavailable or expired. Unlock to resume; pending changes are preserved.',privacy:'Browser storage is not a backup. This device keeps a private offline copy and unsent changes. Logging out clears both.',platformHelp:'Platform labels are entered manually, not verified streaming availability.',export:'Export confirmed catalog',archiveConfirm:'Archive this title from every list? You can undo or restore it later.',archivedDone:'Title archived locally.',undo:'Undo',conflictTitle:'Changes need your review',conflictHelp:'The server library has changed. Nothing pending has been overwritten. Review the operations below; discard them, or explicitly reapply them to the current server version. Reordering requires exact membership and may need to be redone.',discard:'Discard pending changes',reapply:'Review & reapply',discardConfirm:'Discard all unsent changes and use the server library?',reapplyConfirm:'Apply these pending changes on top of the current server library with new operation IDs? This may overwrite edited fields. Review the details first.',logoutConfirm:'Log out and remove this browser’s private copy and all unsent changes?',invalidContext:'Choose at least one list.',invalidUrl:'Use an absolute HTTP or HTTPS URL without embedded credentials.',failed:'Request failed. Your pending changes have not been marked as sent.',storageError:'Browser storage is unavailable. Changes are disabled to avoid losing edits.',busy:'Sync in progress…',grid:'Posters',list:'Compact list',anotherTab:'Another tab is using this library. Close it and reload this tab.',unsupported:'This browser cannot safely coordinate local edits. Use a browser with Web Locks support.',notCached:'No offline library is saved on this browser.',reviewError:'These changes cannot be reapplied automatically. Review the operations, discard them, then edit the current library.',loginFailed:'Could not unlock. Check the password and connection.',local:'Unsent',checking:'Checking the server…'},
 ca:{eyebrow:'LA TEVA SALA PRIVADA',heading:'Fes lloc a una bona història.',lede:'Menys navegar. Una biblioteca triada per tu.',login:'Obre la biblioteca',logout:'Tanca la sessió',password:'Contrasenya',library:'La teva biblioteca',refresh:'Sincronitza ara',add:'Afegeix un títol',search:'Cerca títols',platform:'Etiqueta de plataforma',type:'Tipus',status:'Estat',view:'Vista',archiveView:'Mostra arxivats',all:'Tots',self:'En solitari',together:'En companyia',family:'En família',movie:'Pel·lícula',series:'Sèrie',unknown:'Desconegut',planned:'Pendent',watching:'En curs',watched:'Vist',dropped:'Abandonat',unrated:'Sense valoració',loved:'M’encanta',liked:'M’agrada',neutral:'Neutral',disliked:'No m’agrada',title:'Títol',year:'Any (opcional)',contexts:'Llistes · tria’n almenys una',rating:'Opinió (opcional)',comment:'Comentari',sourceUrl:'URL de la font (HTTP o HTTPS)',save:'Desa els canvis',cancel:'Cancel·la',confirm:'Confirma',edit:'Edita',archive:'Arxiva a tot arreu',restore:'Restaura',source:'Obre la font',up:'Mou amunt',down:'Mou avall',empty:'Encara no hi ha res. Afegeix un títol o ajusta els filtres.',locked:'Obre la sessió per carregar la biblioteca. No s’hi afegeixen exemples.',cached:'Biblioteca en memòria · encara no comprovada amb el servidor.',offline:'Sense connexió · es mostra la còpia desada al navegador.',pending:'canvis no enviats · desats en aquest navegador, sense confirmació del servidor.',synced:'Al dia · confirmat pel servidor.',expired:'Sessió no disponible o caducada. Obre-la per continuar; es conserven els canvis pendents.',privacy:'L’emmagatzematge del navegador no és una còpia de seguretat. Aquest dispositiu desa una còpia privada i els canvis pendents. Tancar la sessió ho esborra tot.',platformHelp:'Les etiquetes de plataforma són manuals, no disponibilitat de reproducció verificada.',export:'Exporta el catàleg confirmat',archiveConfirm:'Vols arxivar aquest títol de totes les llistes? El podràs desfer o restaurar.',archivedDone:'Títol arxivat localment.',undo:'Desfés',conflictTitle:'Cal revisar els canvis',conflictHelp:'La biblioteca del servidor ha canviat. No s’ha sobreescrit cap canvi pendent. Revisa les operacions: descarta-les o reaplica-les explícitament sobre la versió actual. L’ordre requereix els mateixos membres i pot caldre refer-lo.',discard:'Descarta els canvis pendents',reapply:'Revisa i reaplica',discardConfirm:'Vols descartar tots els canvis no enviats i fer servir la biblioteca del servidor?',reapplyConfirm:'Vols aplicar aquests canvis sobre la biblioteca actual amb identificadors nous? Poden sobreescriure camps editats. Revisa primer els detalls.',logoutConfirm:'Vols tancar la sessió i esborrar la còpia privada i tots els canvis no enviats d’aquest navegador?',invalidContext:'Tria almenys una llista.',invalidUrl:'Fes servir una URL HTTP o HTTPS absoluta sense credencials.',failed:'La petició ha fallat. Els canvis pendents no s’han marcat com a enviats.',storageError:'L’emmagatzematge no està disponible. L’edició està desactivada per evitar perdre canvis.',busy:'Sincronitzant…',grid:'Cartells',list:'Llista compacta',anotherTab:'Una altra pestanya fa servir la biblioteca. Tanca-la i recarrega aquesta.',unsupported:'El navegador no pot coordinar les edicions locals amb seguretat. Fes-ne servir un amb Web Locks.',notCached:'Aquest navegador no té cap biblioteca desada.',reviewError:'No es poden reaplicar automàticament. Revisa les operacions, descarta-les i edita la biblioteca actual.',loginFailed:'No s’ha pogut obrir. Comprova la contrasenya i la connexió.',local:'No enviat',checking:'Comprovant el servidor…'}
};
let lang='ca',state={catalog:null,queue:[]},csrf=null,authenticated=false,context='self',busy=false,conflict=null,storageOK=true,owner=false,lastStatus='locked',undoId=null;
words.en.staleForm='The library changed while this form was open. Copy any draft text, then close and reopen the editor before saving.';
words.ca.staleForm='La biblioteca ha canviat amb el formulari obert. Copia el text que vulguis conservar, tanca’l i torna’l a obrir abans de desar.';
words.en.purgeError='The server session is closed, but browser storage could not be cleared. Clear this site’s data in browser settings before sharing the device.';
words.ca.purgeError='La sessió del servidor s’ha tancat, però no s’ha pogut esborrar l’emmagatzematge. Esborra les dades d’aquest lloc a la configuració del navegador abans de compartir el dispositiu.';
words.en.exportError='Export requires a fresh authenticated connection. Unlock and reconnect, then try again. Pending changes are preserved.';
words.ca.exportError='Per exportar cal una connexió autenticada actual. Obre la sessió i reconnecta’t, i torna-ho a provar. Es conserven els canvis pendents.';
let editorRevision=null,mutating=false,generation=0,loggingOut=false,storageWrites=Promise.resolve();
const current=epoch=>epoch===generation&&!loggingOut;
// Drain admitted writes before purging; a save already inside IndexedDB cannot be cancelled.
function storageTask(task){const next=storageWrites.then(task);storageWrites=next.catch(()=>{});return next;}
const $=id=>document.getElementById(id),t=key=>words[lang][key]||key;
const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
function error(message=''){ $('error').textContent=message;$('error').hidden=!message; }
function options(select,values,selected=''){select.replaceChildren(...values.map(([value,label])=>{const o=node('option',label);o.value=value;return o;}));select.value=selected;}
function translate(){document.documentElement.lang=lang;document.querySelectorAll('[data-i18n]').forEach(n=>n.textContent=t(n.dataset.i18n));$('language').textContent=lang==='ca'?'English':'Català';$('language').lang=lang==='ca'?'en':'ca';
 for(const [id,keys] of [['type-filter',['movie','series']],['status-filter',['unknown','planned','watching','watched','dropped']]]){const s=$(id),v=s.value;options(s,[['',t('all')],...keys.map(k=>[k,t(k)])],v);}
 const view=$('view').value;options($('view'),[['grid',t('grid')],['list',t('list')]],view||'grid');
 $('contexts').replaceChildren(...['self','together','family'].map(c=>{const b=node('button',t(c));b.type='button';b.setAttribute('aria-pressed',String(c===context));b.onclick=()=>{context=c;render();};return b;}));render();}
function editable(){return owner&&storageOK&&state.catalog&&!busy&&!mutating&&!conflict;}
function exportable(){return owner&&authenticated&&navigator.onLine&&state.catalog&&!busy&&!mutating;}
function render(){
 $('auth-button').textContent=t(authenticated?'logout':'login');$('auth-button').disabled=busy||mutating||!owner;
 $('login-panel').hidden=authenticated||!owner;
 $('notice').textContent=(state.queue.length?`${state.queue.length} ${t('pending')} `:'')+t(busy?'busy':lastStatus);
 $('add').disabled=!editable();$('undo').disabled=!editable();$('title-form').querySelector('[type=submit]').disabled=!editable();$('refresh').disabled=busy||mutating||!owner;$('export').disabled=!exportable();
 $('conflict').hidden=!conflict;$('discard').disabled=busy;$('reapply').disabled=busy;
 if(conflict) $('conflict-review').textContent=JSON.stringify({server:conflict,pending:state.queue},null,2);
 document.querySelectorAll('#contexts button').forEach((b,i)=>b.setAttribute('aria-pressed',String(['self','together','family'][i]===context)));
 let c;try{c=state.catalog?project(state.catalog,state.queue):null;}catch{c=state.catalog;}
 const pf=$('platform-filter'),pv=pf.value; const platforms=[...new Set((c?.titles||[]).map(x=>x.platform))].sort();options(pf,[['',t('all')],...platforms.filter(Boolean).map(p=>[p,p])],platforms.includes(pv)?pv:'');
 $('titles').className='titles '+$('view').value;$('titles').replaceChildren();
 const query=$('search').value.toLocaleLowerCase(); const archived=$('archived').checked;
 const ids=c?.lists[context]||[];
 const visible=ids.map(id=>c.titles.find(x=>x.id===id)).filter(Boolean).filter(x=>x.archived===archived&&x.title.toLocaleLowerCase().includes(query)&&(!pf.value||x.platform===pf.value)&&(!$('type-filter').value||x.type===$('type-filter').value)&&(!$('status-filter').value||x.status===$('status-filter').value));
 $('empty').hidden=visible.length>0;$('empty').textContent=t(c?'empty':authenticated?'notCached':'locked');
 visible.forEach((title,index)=>{
  const card=node('article',undefined,'title-card');const poster=node('div',undefined,'poster');poster.setAttribute('aria-hidden','true');poster.append(node('span',String(ids.indexOf(title.id)+1).padStart(2,'0')),node('strong',title.title));
  const body=node('div',undefined,'card-body');body.append(node('p',`${t(title.type)}${title.year?' · '+title.year:''}`,'eyebrow'),node('h3',title.title),node('p',title.platform||'—','platform'));
  body.append(node('span',t(title.status),'badge'));if(title.rating) body.append(node('span',t(title.rating),'badge opinion'));
  if(state.queue.some(op=>op.payload.id===title.id||op.payload.title?.id===title.id||op.type==='reorder'&&op.payload.context===context))body.append(node('span',t('local'),'badge local'));
  if(title.comment)body.append(node('p',title.comment,'comment'));
  const url=safeSourceUrl(title.sourceUrl);if(url){const a=node('a',t('source'));a.href=url;a.target='_blank';a.rel='noopener noreferrer';body.append(a);}
  const actions=node('div',undefined,'actions');const btn=(label,fn)=>{const b=node('button',label);b.type='button';b.disabled=!editable();b.onclick=fn;actions.append(b);return b;};
  btn(t('edit'),()=>openEditor(title));btn(t(title.archived?'restore':'archive'),async()=>{const epoch=generation;if(!editable())return;if(title.archived)await enqueue('restore',{id:title.id});else if(await confirmAction(t('archiveConfirm'))&&current(epoch)){if(await enqueue('archive',{id:title.id})&&current(epoch)){undoId=title.id;$('undo-bar').hidden=false;}}});
  for(const [step,label] of [[-1,'up'],[1,'down']]){const b=btn(t(label),async()=>{const order=[...ids],a=order.indexOf(title.id),other=order.indexOf(visible[index+step].id);[order[a],order[other]]=[order[other],order[a]];await enqueue('reorder',{context,ids:order});});b.setAttribute('aria-label',`${t(label)}: ${title.title}`);b.disabled=b.disabled||!visible[index+step];}
  body.append(actions);card.append(poster,body);$('titles').append(card);
 });
}
async function persist(next,epoch=generation){
 try{return await storageTask(async()=>{if(!current(epoch))return false;await saveState(next);if(!current(epoch))return false;state=next;return true;});}
 catch{if(current(epoch)){storageOK=false;error(t('storageError'));render();}return false;}
}
async function request(path,body){const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),15000);let response;try{response=await fetch(path,{signal:controller.signal,method:body===undefined?'GET':'POST',credentials:'same-origin',cache:'no-store',headers:body===undefined?{}:{'Content-Type':'application/json',...(csrf?{'X-CSRF-Token':csrf}:{})},...(body===undefined?{}:{body:JSON.stringify(body)})});let data;try{data=await response.json();}catch{throw new Error(t('failed'));}if(!response.ok){const e=new Error(data?.error?.message||t('failed'));e.status=response.status;e.data=data;throw e;}return data;}finally{clearTimeout(timeout);}}
async function enqueue(type,payload){if(!editable())return false;const epoch=generation;mutating=true;render();let saved=false;try{const operation=makeOperation(state.catalog,state.queue,type,payload);project(state.catalog,[...state.queue,operation]);saved=await persist({catalog:state.catalog,queue:[...state.queue,operation]},epoch);}catch{if(current(epoch))error(t('reviewError'));}finally{if(current(epoch)){mutating=false;render();}}if(!current(epoch))return false;if(saved)void synchronize();return saved;}
async function synchronize(){if(loggingOut||busy||mutating||!owner||!storageOK||conflict)return;if(!navigator.onLine){lastStatus='offline';render();return;}const epoch=generation;busy=true;lastStatus='checking';render();
 try{
  const session=await request('/api/session');if(!current(epoch))return;authenticated=session.authenticated;csrf=authenticated?session.csrfToken:null;
  if(!authenticated){lastStatus=state.catalog||state.queue.length?'expired':'locked';return;}
  // Network-first: the current server revision is checked without rebasing queued operations.
  const catalog=await request('/api/catalog');if(!current(epoch))return;
  if(!await persist({catalog,queue:state.queue},epoch)||!current(epoch))return;
  while(state.queue.length&&!document.hidden){const op=state.queue[0];const acknowledged=await request('/api/operations',op);if(!current(epoch))return;if(!await persist({catalog:acknowledged,queue:state.queue.slice(1)},epoch)||!current(epoch))return;}
  lastStatus=state.queue.length?'cached':'synced';error();
 }catch(e){if(!current(epoch))return;if(e.status===409&&e.data?.catalog){conflict=e.data.catalog;lastStatus='cached';}else if(e.status===401){authenticated=false;csrf=null;lastStatus='expired';}else{if([400,422].includes(e.status)&&state.queue.length)conflict=state.catalog;lastStatus=navigator.onLine?'cached':'offline';error(e.message||t('failed'));}}
 finally{if(current(epoch)){busy=false;render();}}
}
function confirmAction(message){return new Promise(resolve=>{const d=$('confirm-dialog');$('confirm-title').textContent=t('confirm');$('confirm-text').textContent=message;d.returnValue='cancel';d.addEventListener('close',()=>resolve(d.returnValue==='confirm'),{once:true});d.showModal();});}
function openEditor(title=null){if(!editable())return;editorRevision=state.catalog.revision+state.queue.length;const f=$('title-form');f.reset();$('form-error').textContent='';$('editor-heading').textContent=t(title?'edit':'add');
 options(f.elements.type,['movie','series'].map(k=>[k,t(k)]),title?.type||'movie');options(f.elements.status,['unknown','planned','watching','watched','dropped'].map(k=>[k,t(k)]),title?.status||'unknown');options(f.elements.rating,[['',t('unrated')],...['loved','liked','neutral','disliked'].map(k=>[k,t(k)])],title?.rating||'');
 for(const k of ['id','title','year','platform','comment','sourceUrl'])f.elements[k].value=title?.[k]??'';
 $('context-fields').replaceChildren(...['self','together','family'].map(c=>{const label=node('label',undefined,'check'),input=node('input');input.type='checkbox';input.name='contexts';input.value=c;input.checked=title?title.contexts.includes(c):c===context;label.append(input,node('span',t(c)));return label;}));$('editor').showModal();}
$('title-form').addEventListener('submit',async e=>{e.preventDefault();if(!editable()||editorRevision!==state.catalog.revision+state.queue.length){$('form-error').textContent=t('staleForm');return;}const f=e.currentTarget,d=new FormData(f),contexts=d.getAll('contexts');if(!contexts.length){$('form-error').textContent=t('invalidContext');return;}const raw=String(d.get('sourceUrl')).trim();if(raw&&!safeSourceUrl(raw)){$('form-error').textContent=t('invalidUrl');return;}
 const changes={title:String(d.get('title')).trim(),type:d.get('type'),year:d.get('year')?Number(d.get('year')):null,platform:String(d.get('platform')).trim(),contexts,status:d.get('status'),rating:d.get('rating')||null,comment:String(d.get('comment')),sourceUrl:raw};if(!changes.title){f.elements.title.focus();return;}
 const id=d.get('id');const ok=id?await enqueue('update',{id,changes}):await enqueue('add',{title:{id:crypto.randomUUID(),...changes,archived:false}});if(ok)$('editor').close();});
$('close-editor').onclick=()=>$('editor').close();$('add').onclick=()=>openEditor();$('language').onclick=()=>{lang=lang==='ca'?'en':'ca';translate();};
for(const id of ['search','platform-filter','type-filter','status-filter','view','archived'])$(id).addEventListener(id==='search'?'input':'change',render);
$('refresh').onclick=synchronize;
$('login-form').onsubmit=async e=>{e.preventDefault();if(loggingOut||busy||mutating||!owner)return;const epoch=generation;busy=true;render();let password=$('password').value;$('password').value='';try{const session=await request('/api/login',{password});password='';if(!current(epoch))return;authenticated=session.authenticated;csrf=session.csrfToken||null;error();}catch{if(current(epoch))error(t('loginFailed'));}finally{password='';if(current(epoch)){busy=false;render();}}if(current(epoch)&&authenticated)await synchronize();};
$('auth-button').onclick=async()=>{
 if(loggingOut||busy||mutating||!owner)return;
 if(!authenticated){$('login-panel').hidden=false;$('password').focus();return;}
 // Reserve the entire interaction, including the asynchronous confirmation.
 loggingOut=true;busy=true;const epoch=++generation;render();
 try{
  if(!await confirmAction(t('logoutConfirm')))return;
  if(epoch!==generation)return;
  await request('/api/logout',{});if(epoch!==generation)return;authenticated=false;csrf=null;
  let cleared=true;try{await storageTask(()=>purgeState());}catch{cleared=false;storageOK=false;}
  if(epoch!==generation)return;
  state={catalog:null,queue:[]};conflict=null;undoId=null;editorRevision=null;$('undo-bar').hidden=true;lastStatus='locked';
  // Remove detached private dialog content as well as visible cards.
  $('editor').close();$('title-form').reset();$('conflict-review').textContent='';
  error(cleared?'':t('purgeError'));
 }catch(e){if(epoch===generation)error(e.message);}finally{if(epoch===generation){loggingOut=false;busy=false;mutating=false;render();}}
};
$('discard').onclick=async()=>{const epoch=generation;if(loggingOut||busy||mutating||!conflict||!await confirmAction(t('discardConfirm'))||!current(epoch)||!conflict)return;if(await persist({catalog:conflict,queue:[]},epoch)&&current(epoch)){conflict=null;render();await synchronize();}};
$('reapply').onclick=async()=>{const epoch=generation;if(loggingOut||busy||mutating||!conflict||!await confirmAction(t('reapplyConfirm'))||!current(epoch)||!conflict)return;try{const queue=reapplyQueue(conflict,state.queue);if(await persist({catalog:conflict,queue},epoch)&&current(epoch)){conflict=null;render();await synchronize();}}catch{if(current(epoch))error(t('reviewError'));}};
$('undo').onclick=async()=>{if(undoId&&await enqueue('restore',{id:undoId})){undoId=null;$('undo-bar').hidden=true;}};
$('export').onclick=async()=>{
 if(!exportable()){error(t('exportError'));return;}
 const epoch=generation;busy=true;render();
 try{
  // Export only a fresh server response, never the cached projection or queued edits.
  const session=await request('/api/session');if(!current(epoch))return;
  authenticated=session.authenticated===true;csrf=authenticated?session.csrfToken:null;
  if(!authenticated)throw new Error('Authentication unavailable');
  const catalog=await request('/api/catalog');if(!current(epoch))return;
  const blob=new Blob([JSON.stringify(catalog,null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=node('a');
  a.href=url;a.download='catalog.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);error();
 }catch{
  if(!current(epoch))return;
  // A failed freshness check must not leave a stale authenticated flag behind.
  authenticated=false;csrf=null;lastStatus=navigator.onLine?'expired':'offline';error(t('exportError'));
 }finally{if(current(epoch)){busy=false;render();}}
};
window.addEventListener('online',()=>void synchronize());window.addEventListener('offline',()=>{lastStatus='offline';render();});document.addEventListener('visibilitychange',()=>{if(!document.hidden)void synchronize();});
async function start(){owner=true;const epoch=generation;try{const loaded=await loadState();if(!current(epoch))return;state=loaded;lastStatus=state.catalog?'cached':'locked';}catch{if(!current(epoch))return;storageOK=false;error(t('storageError'));}translate();await synchronize();}
translate();
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>error(t('failed')));
if(navigator.locks){navigator.locks.request('cinema-library-owner',{ifAvailable:true},async lock=>{if(!lock){lastStatus='anotherTab';render();return;}await start();await new Promise(()=>{});}).catch(()=>{lastStatus='unsupported';render();});}else{lastStatus='unsupported';render();}
