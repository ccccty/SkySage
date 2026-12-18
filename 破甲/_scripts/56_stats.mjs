import fs from 'node:fs/promises';
const D='D:/work/天穹谋断/破甲/data/intel/details';
const files=(await fs.readdir(D)).filter(f=>f.endsWith('.json'));
let withContent=0, withFile=0, withEn=0; const types={};
for(const f of files){
  const o=JSON.parse(await fs.readFile(D+'/'+f,'utf8'));
  types[o.articleType]=(types[o.articleType]||0)+1;
  if(o.content&&String(o.content).replace(/<[^>]+>/g,'').trim().length>50) withContent++;
  if((o.fileAddress||[]).length) withFile++;
  if(o.enContent&&String(o.enContent).replace(/<[^>]+>/g,'').trim().length>50) withEn++;
}
console.log('details',files.length,'withContent',withContent,'withFile',withFile,'withEn',withEn);
console.log('types',JSON.stringify(types));
// 样例：某篇 C01 正文长度
for(const f of files.slice(0,3)){ const o=JSON.parse(await fs.readFile(D+'/'+f,'utf8')); console.log(f.slice(0,8), o.articleType, 'content len', String(o.content||'').length, 'en len', String(o.enContent||'').length); }