
import fs from 'node:fs/promises';
const t=await fs.readFile('D:/work/天穹谋断/参考站点/天网-实时防务情报_files/index-D42utQh4.js.下载','utf8');
function ctx(kw,before=700,after=900,max=3){const out=[];let i=-1,n=0;while((i=t.indexOf(kw,i+1))!==-1&&n<max){out.push('### @'+i+'\n'+t.slice(Math.max(0,i-before),i+after).replace(/\s+/g,' '));n++;}return out.join('\n\n')}
console.log(ctx('searchColumn',500,800,2));
console.log('\n\n===== intelligence/query call =====');
const i=t.indexOf('/server-api/api/search/intelligence/query');
console.log(t.slice(i-1200,i+600).replace(/\s+/g,' '));
