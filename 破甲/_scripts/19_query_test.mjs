
import { api, sleep } from './api_client.mjs';
const tries=[
 {searchColumn:['C01'],pageNo:1,pageSize:20},
 {searchColumn:['C01'],pageNo:2,pageSize:20},
 {searchColumn:['C01'],pageNo:1,pageSize:100},
 {searchColumn:['C01'],pageNum:2,pageSize:20},
 {searchColumn:['C01'],currentPage:2,pageSize:20},
];
for(const p of tries){
  const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:p});
  const o=r.object||{};
  console.log(JSON.stringify(p),'-> code=',r.code,'msg=',r.msg,'total=',o.totalCounts,'pages=',o.totalPages,'cur=',o.currentPage,'items=',(o.data||[]).length, 'isLimit=',o.isLimit);
  await sleep(600);
}
