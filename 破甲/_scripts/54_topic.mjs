import { api, sleep } from './api2.mjs';
import fs from 'node:fs/promises';
const OUT='D:/work/天穹谋断/破甲/data/misc';
// 专题文章分页全量
let all=[];
for(let page=1;page<=40;page++){
  const r=await api('/server-api/api/search/topic/article/status',{method:'POST',data:{page,size:50,sort:'createTime',key:'',label:''}});
  const o=r.object||{};
  const d=o.data||[];
  console.log('page',page,'got',d.length,'total',o.totalCounts,'pages',o.totalPages,'limit',o.isLimit);
  if(!d.length) break;
  all=all.concat(d);
  if(d.length<50) break;
  await sleep(500);
}
await fs.writeFile(OUT+'/topic_articles.json',JSON.stringify(all,null,1),'utf8');
console.log('TOPIC ARTICLES', all.length);
// 智库查询
for(const sc of ['','E01','E02','E03']){
  const r=await api('/server-api/api/search/thinktank/query',{method:'POST',data:{key:'',participle:true,searchColumn:sc,page:1,size:10,requestTimeStamp:Date.now()}});
  const o=r.object||{};
  console.log('thinktank sc='+sc,'items',(o.data||[]).length,'total',o.totalCounts,'limit',o.isLimit,'first',JSON.stringify((o.data||[])[0]||{}).slice(0,180));
  await sleep(500);
}