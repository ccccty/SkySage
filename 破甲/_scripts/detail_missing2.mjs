import { api, sleep } from './api2.mjs';
import fs from 'node:fs/promises';
const OUT='D:/work/天穹谋断/破甲/data/intel';
const detDir=OUT+'/details';
await fs.mkdir(detDir,{recursive:true});
const items=JSON.parse(await fs.readFile(OUT+'/items_all.json','utf8'));
// 优先研报与法令（C02/C03/C08/E0*），其次资讯
const pri=a=>['C02','C0201','C0205','C03','C08','E0103','E0102','E0101'].includes(a.articleType)?0:1;
const items2=items.slice().sort((a,b)=>pri(a)-pri(b));
const have=new Set((await fs.readdir(detDir)).filter(f=>f.endsWith('.json')).map(f=>f.replace(/\.json$/,'')));
const missing=items2.filter(x=>x.articleAddress&&!have.has(x.articleId));
console.log('MISSING',missing.length);
const N=2;
const parts=Array.from({length:N},()=>[]);
missing.forEach((x,i)=>parts[i%N].push(x));
async function worker(idx,list){
  let ok=0,fail=0;
  for(const it of list){
    const p=detDir+'/'+it.articleId+'.json';
    const ex=await fs.stat(p).catch(()=>null);
    if(ex){ continue; }
    let good=false;
    for(let a=0;a<2&&!good;a++){
      try{ const r=await api('/server-api/api/search/rest/qb-search/intelligence/detail',{params:{secretName:it.articleAddress,type:it.articleType}});
        if(r.success&&r.object){ await fs.writeFile(p,JSON.stringify(r.object,null,1),'utf8'); ok++; good=true; } else { fail++; good=true; }
      }catch(e){ await sleep(7000*(a+1)); }
    }
    if(!good){ fail++; if(fail>30){ console.log('w'+idx+' STOP'); break; } }
    if(ok%25===0) console.log('w'+idx,'ok',ok,'fail',fail);
    await sleep(1300);
  }
  console.log('w'+idx+' done ok',ok,'fail',fail);
}
await Promise.all(parts.map((p,i)=>worker(i,p)));
console.log('ALL DETAIL DONE');