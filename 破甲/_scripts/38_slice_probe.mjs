import { api, sleep } from './api2.mjs';
const base=(o)=>({key:'',participle:true,searchColumn:'',page:1,size:10,requestTimeStamp:Date.now(),...o});
async function q(o,label){
  const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:base(o)});
  const d=(r.object&&r.object.data)||[];
  console.log(label,'->',r.code,'items',d.length,'total',r.object&&r.object.totalCounts);
  for(const it of d.slice(0,4)) console.log('   ',it.articleType,'|',(it.title||it.enTitle||'').slice(0,60),'|',it.createTime,'| addr',(it.articleAddress||'').slice(0,24));
  await sleep(600);
  return d;
}
await q({key:'乌克兰'},'KEY=乌克兰');
await q({key:'无人机'},'KEY=无人机');
await q({searchColumn:'C0101'},'COL C0101');
await q({searchColumn:'C02'},'COL C02');
await q({key:'美国',searchColumn:'C01'},'KEY=美国+C01');