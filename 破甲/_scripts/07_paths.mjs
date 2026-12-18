
import fs from 'node:fs/promises';
const t = await fs.readFile('D:/work/天穹谋断/参考站点/天网-实时防务情报_files/index-D42utQh4.js.下载','utf8');
// 1) all /server-api paths
const all=[...new Set([...t.matchAll(/\/server-api\/[A-Za-z0-9_\-\/\$\{\}\:\.]{2,90}/g)].map(m=>m[0]))];
console.log('SERVER_API PATHS', all.length);
console.log(all.join('\n'));
// 2) token/login context
function ctx(kw, before=300, after=600, max=4){const out=[];let i=-1,n=0;while((i=t.indexOf(kw,i+1))!==-1&&n<max){out.push('### '+kw+' @'+i+'\n'+t.slice(Math.max(0,i-before),i+after).replace(/\s+/g,' '));n++;}return out.join('\n\n');}
for(const k of ['localStorage.getItem("token")','user/info','/login','visitor','anonymous','guest','userId','header.user']) console.log('\n===== '+k+' =====\n'+ctx(k));
