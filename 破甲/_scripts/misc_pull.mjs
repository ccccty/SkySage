import { api, sleep } from './api2.mjs';
import fs from 'node:fs/promises';
const OUT='D:/work/天穹谋断/破甲/data/misc';
await fs.mkdir(OUT,{recursive:true});
async function save(name,path,opts){
  try{ const r=await api(path,opts); await fs.writeFile(OUT+'/'+name+'.json',JSON.stringify(r,null,1),'utf8');
    const n=Array.isArray(r.object)?r.object.length:(r.object&&r.object.data?r.object.data.length:'-');
    console.log('OK '+name+' items='+n+' code='+(r.code||'')+' size='+JSON.stringify(r).length);
    return r;
  }catch(e){ console.log('ERR '+name+' '+e.message); return null; }
}
// 智库聚合/分类
await save('thinktank_aggregation','/server-api/api/search/thinktank/aggregation',{method:'POST',data:{}}); await sleep(500);
await save('thinktank_aggregation_topic','/server-api/api/search/thinktank/aggregation/topic',{method:'POST',data:{}}); await sleep(500);
// 专题
await save('topic_category','/server-api/api/search/topic/category',{method:'POST',params:{parentId:''},data:{}}); await sleep(500);
await save('topic_authority','/server-api/api/search/topic/list/authority/query',{method:'POST',data:{searchType:'D'}}); await sleep(500);
// 来源清单分页全量
let allSrc=[];
for(let page=1;page<=60;page++){
  const r=await api('/server-api/api/search/intelligence/source/query',{method:'POST',data:{page,size:50,key:'',sourceIds:[null]}});
  const d=(r.object&&(r.object.data||r.object.list||r.object.records))||[];
  if(!d.length){ console.log('sources page',page,'empty'); break; }
  allSrc=allSrc.concat(d);
  console.log('sources page',page,'got',d.length,'total',allSrc.length,'meta',JSON.stringify(r.object).slice(0,120).replace(/\s+/g,''));
  if(d.length<50) break;
  await sleep(450);
}
await fs.writeFile(OUT+'/sources.json',JSON.stringify(allSrc,null,1),'utf8');
// 来源统计
await save('source_statistic','/server-api/api/search//intelligence/source/statistic',{method:'POST',data:{sourceIds:[],key:''}}); await sleep(400);
// 军事影像
await save('military_video','/server-api/api/search/intelligence/military-video-query',{method:'POST',data:{page:1,size:100,sourceIds:[null],key:'',plateName:''}}); await sleep(400);
// 专题列表
let topics=[];
for(let page=1;page<=40;page++){
  const r=await api('/server-api/api/search/topic/list',{method:'POST',data:{parentId:'',page,size:24,requestTimeStamp:Date.now()}});
  const d=(r.object&&(r.object.data||r.object.list||r.object.records))||[];
  if(!d.length) break;
  topics=topics.concat(d);
  console.log('topics page',page,'got',d.length,'total',topics.length);
  if(d.length<24) break;
  await sleep(450);
}
await fs.writeFile(OUT+'/topics.json',JSON.stringify(topics,null,1),'utf8');
// 专题文章状态
await save('topic_article_status','/server-api/api/search/topic/article/status',{method:'POST',data:{page:1,size:50,sort:'createTime',key:'',label:''}}); await sleep(400);
console.log('MISC DONE');