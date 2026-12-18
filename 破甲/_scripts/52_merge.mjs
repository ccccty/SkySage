import fs from 'node:fs/promises';
const OUT='D:/work/天穹谋断/破甲/data/intel';
const files=(await fs.readdir(OUT)).filter(f=>f.endsWith('.jsonl'));
const map=new Map();
for(const f of files){
  const txt=await fs.readFile(OUT+'/'+f,'utf8');
  for(const line of txt.split('\n')){
    if(!line.trim())continue;
    try{ const o=JSON.parse(line); if(o.articleId&&!map.has(o.articleId)) map.set(o.articleId,o); }catch(e){}
  }
}
const all=[...map.values()];
await fs.writeFile(OUT+'/items_all.json',JSON.stringify(all,null,1),'utf8');
console.log('FILES',files.join(','),'UNIQUE',all.length);
const byType={}; for(const a of all){ byType[a.articleType]=(byType[a.articleType]||0)+1; }
console.log('BY TYPE',JSON.stringify(byType));
const srcs={}; for(const a of all){ srcs[a.source]=1; } console.log('SOURCES',Object.keys(srcs).length);
const dates=all.map(a=>a.createTime).filter(Boolean).sort(); console.log('DATE RANGE',dates[0],'~',dates[dates.length-1]);