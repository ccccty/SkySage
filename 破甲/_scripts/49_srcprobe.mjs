import { api, sleep } from './api2.mjs';
for(const id of [1,2,5,10,50,86,100,200,406,500,800,1000,1500]){
  try{
    const r=await api('/server-api/api/search/rest/qb-search/blogger-info',{params:{sourceId:id,plateName:''}});
    const o=r.object||{};
    console.log(id, r.code||'OK', o.channelCnName||o.channelName||'null', 'count=',o.sourceCount);
  }catch(e){ console.log(id,'ERR',e.message); }
  await sleep(400);
}