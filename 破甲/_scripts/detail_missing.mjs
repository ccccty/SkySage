import { api, sleep } from './api2.mjs';
import fs from 'node:fs/promises';
const OUT='D:/work/天穹谋断/破甲/data/intel';
const detDir=OUT+'/details';
await fs.mkdir(detDir,{recursive:true});
const items=JSON.parse(await fs.readFile(OUT+'/items_all.json','utf8'));
const have=new Set((await fs.readdir(detDir)).filter(f=>f.endsWith('.json')).map(f=>f.replace(/\.json$/,'')));
const missing=items.filter(x=>x.articleAddress&&!have.has(x.articleId));
console.log('MISSING',missing.length);
let ok=0,fail=0;
for(const it of missing){
  let good=false;
  for(let a=0;a<2&&!good;a++){
    try{ const r=await api('/server-api/api/search/rest/qb-search/intelligence/detail',{params:{secretName:it.articleAddress,type:it.articleType}});
      if(r.success&&r.object){ await fs.writeFile(detDir+'/'+it.articleId+'.json',JSON.stringify(r.object,null,1),'utf8'); ok++; good=true; }
      else { fail++; good=true; }
    }catch(e){ await sleep(6000*(a+1)); }
  }
  if(!good){ fail++; if(fail>20){ console.log('STOP too many fails'); break; } }
  if(ok%20===0) console.log('ok',ok,'fail',fail);
  await sleep(1800);
}
console.log('MISSING DETAIL DONE ok',ok,'fail',fail);