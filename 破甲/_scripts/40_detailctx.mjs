import fs from 'node:fs/promises';
const t=await fs.readFile('D:/work/天穹谋断/参考站点/天网-实时防务情报_files/index-D42utQh4.js.下载','utf8');
const kw='qb-search/intelligence/detail';
let i=-1,n=0;
while((i=t.indexOf(kw,i+1))!==-1 && n<8){
  console.log('\n### @'+i);
  console.log(t.slice(Math.max(0,i-300), i+500).replace(/\s+/g,' '));
  n++;
}