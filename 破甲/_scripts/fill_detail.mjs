import { api } from './api2.mjs';
import fs from 'node:fs/promises';
const DATA='D:/work/天穹谋断/破甲/data/intel';
const items=JSON.parse(await fs.readFile(DATA+'/items_all.json','utf8'));
const have=new Set(await fs.readdir(DATA+'/details'));
const missing=items.filter(x=>x.articleAddress && !have.has(x.articleId+'.json'));
console.log('missing', missing.length);
let ok=0;
for(const it of missing){
  try{
    const r=await api('/server-api/api/search/rest/qb-search/intelligence/detail',{params:{secretName:it.articleAddress,type:it.articleType}});
    if(r.success&&r.object){ await fs.writeFile(DATA+'/details/'+it.articleId+'.json', JSON.stringify(r.object,null,1),'utf8'); ok++; }
    else console.log('fail', it.articleId, r.code, r.msg);
  }catch(e){ console.log('err', it.articleId, e.message); }
}
console.log('saved', ok);