import fs from 'node:fs/promises';
const D='D:/work/天穹谋断/破甲/data/misc/';
for(const f of ['thinktank_aggregation.json','topic_category.json','topic_authority.json','topic_article_status.json','topics.json','thinktank_aggregation_topic.json']){
  try{
    const j=JSON.parse(await fs.readFile(D+f,'utf8'));
    console.log('\n##### '+f, 'code=',j.code, 'success=',j.success);
    const o=j.object;
    if(Array.isArray(o)) console.log('array['+o.length+']', JSON.stringify(o[0]).slice(0,500));
    else console.log(JSON.stringify(o).slice(0,700));
  }catch(e){ console.log(f,'ERR',e.message); }
}