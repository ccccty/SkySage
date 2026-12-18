import { api, sleep } from './api2.mjs';
const qb=(col,p,size)=>({key:'',participle:true,searchColumn:col,page:p,size:size,requestTimeStamp:Date.now()});
for(const size of [10,20,50,100]){
  const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:qb('C01',1,size)});
  const o=r.object||{};
  console.log('size',size,'code',r.code,'total',o.totalCounts,'pages',o.totalPages,'items',(o.data||[]).length,'isLimit',o.isLimit);
  await sleep(500);
}
for(const p of [2,3,5,10]){
  const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:qb('C01',p,10)});
  const o=r.object||{};
  console.log('page',p,'items',(o.data||[]).length,'totalPages',o.totalPages,'total',o.totalCounts);
  await sleep(500);
}