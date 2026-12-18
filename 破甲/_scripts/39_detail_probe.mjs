import { api, sleep } from './api2.mjs';
import fs from 'node:fs/promises';
const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:{key:'乌克兰',participle:true,searchColumn:'C01',page:1,size:10,requestTimeStamp:Date.now()}});
const d=r.object.data[0];
await fs.writeFile('D:/work/天穹谋断/破甲/api/_sample_item.json',JSON.stringify(d,null,1),'utf8');
console.log('KEYS', Object.keys(d).join(', '));
for(const k of Object.keys(d)){ const v=d[k]; console.log(' ', k, '=>', typeof v==='object'?JSON.stringify(v).slice(0,160):String(v).slice(0,160)); }
// detail probe
const rid=d.articleId, addr=d.articleAddress;
const tries=[
 ['POST','/server-api/api/search/rest/qb-search/intelligence/detail',{articleId:rid,articleAddress:addr}],
 ['GET','/server-api/api/search/rest/qb-search/intelligence/detail',{articleId:rid}],
 ['GET','/server-api/api/search/rest/qb-search/intelligence/detail',{articleAddress:addr}],
];
for(const [m,p,data] of tries){
  const res = m==='POST'? await api(p,{method:'POST',data}) : await api(p,{method:'GET',params:data});
  console.log(m, JSON.stringify(data).slice(0,60), '->', res.code, res.msg, 'len', JSON.stringify(res).length);
  if(res.object) console.log('   OBJ KEYS', Object.keys(res.object).slice(0,30).join(','));
  await sleep(600);
}