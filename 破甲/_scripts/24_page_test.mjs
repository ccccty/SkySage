
import { api, sleep } from './api_client.mjs';
function body(p,size,key=''){
  return {key,participle:true,searchColumn:'C01',page:p,size:size,requestTimeStamp:Date.now()};
}
for(const [p,s] of [[1,10],[2,10],[1,50],[3,10],[5,10]]){
  const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:body(p,s)});
  const o=r.object||{};
  console.log('page',p,'size',s,'->',r.code,r.msg,'total=',o.totalCounts,'pages=',o.totalPages,'cur=',o.currentPage,'items=',(o.data||[]).length,'isLimit=',o.isLimit);
  await sleep(700);
}
