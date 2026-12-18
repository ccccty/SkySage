import { api, sleep } from './api2.mjs';
const base=(o)=>({key:'',participle:true,searchColumn:'',page:1,size:10,requestTimeStamp:Date.now(),...o});
async function q(o,label){
  const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:base(o)});
  const d=(r.object&&r.object.data)||[];
  console.log(label,'->',r.code,'items',d.length,'| first:',(d[0]&&d[0].title||'').replace(/<[^>]+>/g,'').slice(0,40),'|',(d[0]&&d[0].createTime)||'');
  await sleep(500); return d;
}
await q({key:'导弹'},'A key=导弹 participle=T');
await q({key:'导弹',participle:false},'B key=导弹 participle=F');
await q({key:'导弹',sort:'reportTime'},'C sort=reportTime');
await q({key:'导弹',startTime:'2026-01-01 00:00:00',endTime:'2026-06-30 23:59:59'},'D 时间范围');
await q({key:'导弹',searchColumn:'C01'},'E col=C01');
await q({key:'航空母舰'},'F key=航空母舰');
await q({key:'五角大楼'},'G key=五角大楼');
await q({key:'a'},'H key=a');