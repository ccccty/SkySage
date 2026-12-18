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
console.log('TOTAL KEYS',keys.length,'DONE',done.size,'SEEN',seen.size);
let newCount=0; let batch=[];
async function flush(){ if(!batch.length)return; await fs.appendFile(OUT+'/items.jsonl', batch.map(o=>JSON.stringify(o)).join('\n')+'\n','utf8'); batch=[]; }
let i=0;
for(const key of keys){
  i++;
  if(done.has(key)) continue;
  try{
    const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:{key,participle:true,searchColumn:'',page:1,size:10,requestTimeStamp:Date.now()}});
    const d=(r.object&&r.object.data)||[];
    for(const it of d){
      if(!it.articleId||seen.has(it.articleId)) continue;
      const rec={...it, _sliceKey:key};
      seen.set(it.articleId,rec); batch.push(rec); newCount++;
    }
  }catch(e){ console.log('ERR key='+key+' '+e.message); }
  done.add(key);
  if(i%40===0){ await flush(); await fs.writeFile(OUT+'/_state.json',JSON.stringify({done:[...done],count:seen.size}),'utf8'); console.log('progress',i+'/'+keys.length,'items',seen.size); }
  await sleep(520);
}
await flush();
await fs.writeFile(OUT+'/_state.json',JSON.stringify({done:[...done],count:seen.size}),'utf8');
console.log('FINISHED keys',done.size,'items',seen.size,'new',newCount);