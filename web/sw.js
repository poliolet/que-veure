// Fixed, public shell only. API and all other responses bypass this worker.
const CACHE='cinema-shell-v1';
const SHELL=['/','/index.html','/styles.css','/app.js','/storage.js','/manifest.webmanifest','/icon.svg'];
self.addEventListener('install',event=>{event.waitUntil(caches.open(CACHE).then(cache=>cache.addAll(SHELL)));});
self.addEventListener('activate',event=>{event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('cinema-shell-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim()));});
self.addEventListener('fetch',event=>{
 const url=new URL(event.request.url);
 if(event.request.method!=='GET'||url.origin!==self.location.origin||url.search||!SHELL.includes(url.pathname))return;
 event.respondWith(fetch(event.request).then(response=>{
  // Deliberately never write runtime responses to CacheStorage.
  return response;
 }).catch(()=>caches.match(url.pathname).then(cached=>cached||Response.error())));
});
