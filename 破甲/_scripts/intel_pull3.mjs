import { api, sleep } from './api2.mjs';
import fs from 'node:fs/promises';
const OUT='D:/work/天穹谋断/破甲/data/intel';
await fs.mkdir(OUT,{recursive:true});
const wl=JSON.parse(await fs.readFile('D:/work/天穹谋断/破甲/_scripts/wordlists.json','utf8'));
const alpha='abcdefghijklmnopqrstuvwxyz0123456789'.split('');
const tree=JSON.parse(await fs.readFile('D:/work/天穹谋断/破甲/api/decoded/news_C01___server_api_api_search_intelligence_get_search_tree.json','utf8'));
const tags=[]; (function w(n){for(const x of n||[]){ if(x.name) tags.push(x.name); if(x.children) w(x.children);} })(tree.object.children);
const keys=[...new Set([...wl.hz,...wl.extra,...wl.countries,...tags,...alpha])].filter(k=>k&&String(k).trim());
const done=new Set();
try{ const s=JSON.parse(await fs.readFile(OUT+'/_state.json','utf8')); for(const k of s.done) done.add(k); }catch(e){}
for(const f of (await fs.readdir(OUT)).filter(x=>x.endsWith('.jsonl'))){ try{ for(const line of (await fs.readFile(OUT+'/'+f,'utf8')).split('\n')){ if(!line.trim())continue; try{ const o=JSON.parse(line); if(o._sliceKey) done.add(o._sliceKey); if(o._sliceCol) done.add(o._sliceCol+'|'+o._sliceKey); }catch(e){} } }catch(e){} }
// 已采集条目里出现过的 key 视为完成（items.jsonl 无记录，按 done 计）
const remain=keys.filter(k=>!done.has(k));
console.log('KEYS',keys.length,'DONE',done.size,'REMAIN',remain.length);
const N=2;
const parts=Array.from({length:N},()=>[]);
remain.forEach((k,i)=>parts[i%N].push(k));
async function worker(idx,myKeys){
  const file=OUT+'/_w'+idx+'.jsonl';
  let batch=[]; let ok=0,err=0;
  for(const key of myKeys){
    let attempt=0, good=false;
    while(attempt<3 && !good){
      try{
        const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:{key,participle:true,searchColumn:'',page:1,size:10,requestTimeStamp:Date.now()}});
        const d=(r.object&&r.object.data)||[];
        for(const it of d){ if(it.articleId) batch.push({...it,_sliceKey:key}); }
        ok++; good=true;
      }catch(e){ attempt++; err++; await sleep(4000*attempt); }
    }
    if(batch.length>=40){ await fs.appendFile(file,batch.map(o=>JSON.stringify(o)).join('\n')+'\n','utf8'); batch=[]; }
    await sleep(520);
  }
  if(batch.length) await fs.appendFile(file,batch.map(o=>JSON.stringify(o)).join('\n')+'\n','utf8');
  console.log('worker',idx,'ok',ok,'err',err);
}
await Promise.all(parts.map((p,i)=>worker(i,p)));
console.log('SLICE DONE');