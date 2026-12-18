import fs from 'node:fs/promises';
const D='D:/work/天穹谋断/破甲/data/intel/details';
const files=(await fs.readdir(D)).filter(f=>f.endsWith('.json'));
let n=0;
for(const f of files){ const o=JSON.parse(await fs.readFile(D+'/'+f,'utf8')); if(!o.articleType){ n++; if(n<=5) console.log(JSON.stringify({id:o.articleId,title:String(o.title||'').slice(0,40),type:o.articleTypeName,addr:(o.articleAddress||'').slice(0,20)})); } }
console.log('undefined types',n);