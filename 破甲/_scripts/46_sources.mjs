import { api, sleep } from './api2.mjs';
import fs from 'node:fs/promises';
async function t1(name,path,opts){ const r=await api(path,opts); console.log('== '+name, r.code, r.msg, 'SIZE', JSON.stringify(r).length); await sleep(400); return r; }
// 来源清单：分页 source/query
let all=[];
for(let page=1;page<=80;page++){
  const r=await api('/server-api/api/search/intelligence/source/query',{method:'POST',data:{page,size:50,key:'',sourceIds:[]}});
  const d=(r.object&&(r.object.data||[]))||[];
  const meta=r.object?{total:r.object.totalCounts,pages:r.object.totalPages,cur:r.object.currentPage,limit:r.object.isLimit}:null;
  console.log('page',page,'got',d.length,'meta',JSON.stringify(meta));
  if(!d.length) break;
  all=all.concat(d);
  if(d.length<50) break;
  await sleep(450);
}
await fs.writeFile('D:/work/天穹谋断/破甲/data/misc/sources_query_all.json',JSON.stringify(all,null,1),'utf8');
console.log('source/query total',all.length);
await t1('military-video []','/server-api/api/search/intelligence/military-video-query',{method:'POST',data:{page:1,size:100,sourceIds:[],key:'',plateName:''}});
const st=await api('/server-api/api/search//intelligence/source/statistic',{method:'POST',data:{sourceIds:[],key:''}});
console.log('source_statistic', JSON.stringify(st).slice(0,400));
const bi=await api('/server-api/api/search/rest/qb-search/blogger-info',{params:{sourceId:86,plateName:''}});
console.log('blogger-info', JSON.stringify(bi).slice(0,500));