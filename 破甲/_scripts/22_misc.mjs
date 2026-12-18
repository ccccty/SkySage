
import fs from 'node:fs/promises';
const D='D:/work/天穹谋断/破甲/api/decoded/';
for(const f of (await fs.readdir(D)).filter(x=>x.includes('column_query')||x.includes('thinktank_aggregation')||x.includes('intelligence_statistic')||x.includes('power_get')||x.includes('query_hot_message'))){
  const j=JSON.parse(await fs.readFile(D+f,'utf8'));
  const o=j.object;
  console.log('\n##### '+f);
  if(Array.isArray(o)) console.log('array['+o.length+']', JSON.stringify(o[0]).slice(0,600));
  else console.log(JSON.stringify(o).slice(0,1200));
}
