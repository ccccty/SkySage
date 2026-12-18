import { api, sleep } from './api2.mjs';
import fs from 'node:fs/promises';
const OUT='D:/work/天穹谋断/破甲/data/intel';
const wl=JSON.parse(await fs.readFile('D:/work/天穹谋断/破甲/_scripts/wordlists.json','utf8'));
const cols=['C02','C03','C08','C04'];
const keys=[...wl.extra,...wl.countries,...wl.hz.slice(0,320)];
const plan=[];
plan.push(...keys.slice(0,600).map(k=>['C02',k]));
plan.push(...wl.countries.map(k=>['C03',k]));
plan.push(...wl.countries.slice(0,50).map(k=>['C08',k]));
plan.push(...wl.countries.slice(0,40).map(k=>['C04',k]));
const stateFile=OUT+'/_state_cols.json';
let done=new Set();
try{ done=new Set(JSON.parse(await fs.readFile(stateFile,'utf8'))); }catch(e){}
try{ for(const line of (await fs.readFile(OUT+'/_cols.jsonl','utf8')).split('\n')){ if(!line.trim())continue; try{ const o=JSON.parse(line); if(o._sliceCol&&o._sliceKey) done.add(o._sliceCol+'|'+o._sliceKey); }catch(e){} } }catch(e){}
const remain=plan.filter(([c,k])=>!done.has(c+'|'+k));
console.log('PLAN',plan.length,'REMAIN',remain.length);
let batch=[]; let ok=0,err=0;
for(const [col,key] of remain){
  let good=false;
  for(let a=0;a<3&&!good;a++){
    try{
      const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:{key,participle:true,searchColumn:col,page:1,size:10,requestTimeStamp:Date.now()}});
      const d=(r.object&&r.object.data)||[];
      for(const it of d){ if(it.articleId) batch.push({...it,_sliceKey:key,_sliceCol:col}); }
      ok++; good=true;
    }catch(e){ await sleep(4000*(a+1)); }
  }
  if(!good) err++;
  done.add(col+'|'+key);
  if(batch.length>=40){ await fs.appendFile(OUT+'/_cols.jsonl',batch.map(o=>JSON.stringify(o)).join('\n')+'\n','utf8'); batch=[]; await fs.writeFile(stateFile,JSON.stringify([...done]),'utf8'); }
  await sleep(520);
}
if(batch.length) await fs.appendFile(OUT+'/_cols.jsonl',batch.map(o=>JSON.stringify(o)).join('\n')+'\n','utf8');
await fs.writeFile(stateFile,JSON.stringify([...done]),'utf8');
console.log('COLS DONE ok',ok,'err',err);