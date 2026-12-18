import { api, sleep } from './api2.mjs';
import fs from 'node:fs/promises';
const BASE='D:/work/天穹谋断/破甲/data/intel';
const OUT=BASE+'/details';
await fs.mkdir(OUT,{recursive:true});
const items=JSON.parse(await fs.readFile(BASE+'/items_all.json','utf8'));
const done=new Set((await fs.readdir(OUT)).filter(f=>f.endsWith('.json')).map(f=>f.replace(/\.json$/,'')));
console.log('ITEMS',items.length,'ALREADY',done.size);
let ok=0,fail=0,skip=0;
for(const it of items){
  if(!it.articleAddress||done.has(it.articleId)) { skip++; continue; }
  let good=false;
  for(let a=0;a<3&&!good;a++){
    try{
      const r=await api('/server-api/api/search/rest/qb-search/intelligence/detail',{params:{secretName:it.articleAddress,type:it.articleType}});
      if(r.success&&r.object){ await fs.writeFile(OUT+'/'+it.articleId+'.json',JSON.stringify(r.object,null,1),'utf8'); ok++; good=true; }
      else { fail++; good=true; }
    }catch(e){ await sleep(4000*(a+1)); }
  }
  if(!good) fail++;
  if((ok+fail)%25===0) console.log('detail',ok+fail,'ok',ok,'fail',fail);
  await sleep(450);
}
console.log('DETAIL DONE ok',ok,'fail',fail,'skip',skip);