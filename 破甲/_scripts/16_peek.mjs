
import fs from 'node:fs/promises';
const d='D:/work/天穹谋断/破甲/api/bodies/';
async function show(f,max=1200){
  const t=await fs.readFile(d+f,'utf8');
  console.log('\n===== '+f+' ('+t.length+') =====');
  console.log(t.slice(0,max));
}
await show('news_C01___server_api_api_search_intelligence_query__7210d85a.json',1500);
await show('news_C01___server_api_api_search_intelligence_get_search_tree__af4d1a55.json',1200);
await show('situation___server_api_api_search_mts_api_wm_index__13c8af15.json',1909);
await show('situation___server_api_api_search_mts_api_warzone_stats__e5f5414e.json',1200);
