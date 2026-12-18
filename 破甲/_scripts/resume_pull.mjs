import { api, sleep } from './api2.mjs';
import fs from 'node:fs/promises';
const ROOT='D:/work/天穹谋断/破甲';
const OUT=ROOT+'/data/intel';
const UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
async function alive(){
  try{ const r=await fetch('https://i.utenet.cn/',{headers:{'User-Agent':UA},signal:AbortSignal.timeout(10000)}); return r.status===200; }catch(e){ return false; }
}
let wait=0;
while(!(await alive())){
  wait++;
  console.log('blocked, waiting round',wait,new Date().toISOString());
  if(wait>12) { console.log('GIVE UP'); process.exit(0); }
  await sleep(180000);
}
console.log('SITE ALIVE, resume at',new Date().toISOString());
// 1) 详情正文
const items=JSON.parse(await fs.readFile(OUT+'/items_all.json','utf8'));
const detDir=OUT+'/details';
let have=new Set((await fs.readdir(detDir)).filter(f=>f.endsWith('.json')).map(f=>f.replace(/\.json$/,'')));
let ok=0,fail=0;
for(const it of items){
  if(!it.articleAddress||have.has(it.articleId)) continue;
  let good=false;
  for(let a=0;a<2&&!good;a++){
    try{ const r=await api('/server-api/api/search/rest/qb-search/intelligence/detail',{params:{secretName:it.articleAddress,type:it.articleType}});
      if(r.success&&r.object){ await fs.writeFile(detDir+'/'+it.articleId+'.json',JSON.stringify(r.object,null,1),'utf8'); ok++; good=true; } else { fail++; good=true; }
    }catch(e){ await sleep(5000*(a+1)); }
  }
  if(!good){ fail++; if(fail>15){ console.log('too many fails, stop detail'); break; } }
  if(ok%20===0) console.log('detail ok',ok,'fail',fail);
  await sleep(1800);
}
console.log('DETAIL RESUME DONE ok',ok,'fail',fail);
// 2) 剩余切片（慢速）
const wl=JSON.parse(await fs.readFile(ROOT+'/_scripts/wordlists.json','utf8'));
const tree=JSON.parse(await fs.readFile(ROOT+'/api/decoded/news_C01___server_api_api_search_intelligence_get_search_tree.json','utf8'));
const tags=[]; (function w(n){for(const x of n||[]){ if(x.name) tags.push(x.name); if(x.children) w(x.children);} })(tree.object.children);
const keys=[...new Set([...wl.hz,...wl.extra,...wl.countries,...tags,'a','b','c','d','e','f','g','h','i','j','k','l','m','n','o','p','q','r','s','t','u','v','w','x','y','z','0','1','2','3','4','5','6','7','8','9'])];
const done=new Set();
for(const f of (await fs.readdir(OUT)).filter(x=>x.endsWith('.jsonl'))){ try{ for(const line of (await fs.readFile(OUT+'/'+f,'utf8')).split('\n')){ if(!line.trim())continue; try{ const o=JSON.parse(line); if(o._sliceKey) done.add(o._sliceKey); if(o._sliceCol) done.add(o._sliceCol+'|'+o._sliceKey); }catch(e){} } }catch(e){} }
const plan=[];
for(const k of keys){ if(!done.has(k)) plan.push(['',k]); }
for(const k of wl.countries){ if(!done.has('C02|'+k)) plan.push(['C02',k]); }
console.log('SLICE PLAN',plan.length);
let batch=[];
let n=0;
for(const [col,key] of plan){
  try{
    const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:{key,participle:true,searchColumn:col,page:1,size:10,requestTimeStamp:Date.now()}});
    const d=(r.object&&r.object.data)||[];
    for(const it of d) if(it.articleId) batch.push({...it,_sliceKey:key,_sliceCol:col});
    n++;
    if(batch.length>=40){ await fs.appendFile(OUT+'/_resume.jsonl',batch.map(o=>JSON.stringify(o)).join('\n')+'\n','utf8'); batch=[]; }
    if(n%30===0) console.log('slice',n,'/',plan.length);
  }catch(e){ console.log('slice err',key,e.message); await sleep(6000); }
  await sleep(1800);
}
if(batch.length) await fs.appendFile(OUT+'/_resume.jsonl',batch.map(o=>JSON.stringify(o)).join('\n')+'\n','utf8');
console.log('RESUME ALL DONE');