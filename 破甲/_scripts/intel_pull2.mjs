import { api, sleep } from './api2.mjs';
import fs from 'node:fs/promises';
const OUT='D:/work/天穹谋断/破甲/data/intel';
await fs.mkdir(OUT,{recursive:true});
const wl=JSON.parse(await fs.readFile('D:/work/天穹谋断/破甲/_scripts/wordlists.json','utf8'));
const alpha='abcdefghijklmnopqrstuvwxyz0123456789'.split('');
const tree=JSON.parse(await fs.readFile('D:/work/天穹谋断/破甲/api/decoded/news_C01___server_api_api_search_intelligence_get_search_tree.json','utf8'));
const tags=[]; (function w(n){for(const x of n||[]){ if(x.name) tags.push(x.name); if(x.children) w(x.children);} })(tree.object.children);
const keys=[...new Set([...wl.hz,...wl.extra,...wl.countries,...tags,...alpha])].filter(k=>k&&String(k).trim());
let state={done:[],count:0};
try{ state=JSON.parse(await fs.readFile(OUT+'/_state.json','utf8')); }catch(e){}
const done=new Set(state.done);
const seen=new Map();
try{ for(const line of (await fs.readFile(OUT+'/items.jsonl','utf8')).split('\n')){ if(!line.trim())continue; try{const o=JSON.parse(line); seen.set(o.articleId,o);}catch(e){} } }catch(e){}
for(const f of (await fs.readdir(OUT)).filter(x=>x.startsWith('_done'))){ try{ const arr=JSON.parse(await fs.readFile(OUT+'/'+f,'utf8')); for(const k of arr) done.add(k); }catch(e){} }
const remain=keys.filter(k=>!done.has(k));
console.log('KEYS',keys.length,'DONE',done.size,'REMAIN',remain.length,'SEEN',seen.size);
const N=2;
const parts=Array.from({length:N},()=>[]);
remain.forEach((k,i)=>parts[i%N].push(k));
async function worker(idx,myKeys){
  const file=OUT+'/_part'+idx+'.jsonl';
  let batch=[];
  const local=[];
  for(const key of myKeys){
    try{
      const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:{key,participle:true,searchColumn:'',page:1,size:10,requestTimeStamp:Date.now()}});
      const d=(r.object&&r.object.data)||[];
      for(const it of d){ if(!it.articleId) continue; batch.push({...it,_sliceKey:key}); local.push(it.articleId); }
    }catch(e){ console.log('w'+idx+' ERR '+key+' '+e.message); }
    if(batch.length>=40){ await fs.appendFile(file,batch.map(o=>JSON.stringify(o)).join('\n')+'\n','utf8'); batch=[]; }
    await sleep(760);
  }
  if(batch.length) await fs.appendFile(file,batch.map(o=>JSON.stringify(o)).join('\n')+'\n','utf8');
  await fs.writeFile(OUT+'/_done'+idx+'.json',JSON.stringify(myKeys),'utf8');
  console.log('worker',idx,'finished',myKeys.length);
}
await Promise.all(parts.map((p,i)=>worker(i,p)));
console.log('WORKERS DONE');