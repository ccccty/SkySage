
import fs from 'node:fs/promises';
const BASE='https://i.utenet.cn';
const UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
// 1) verify big chunk still online
for (const p of ['/static/js/index-D42utQh4.js','/static/js/index-legacy-544ba48b.js']) {
  const r = await fetch(BASE+p,{method:'HEAD',headers:{'User-Agent':UA}});
  console.log(p, r.status, r.headers.get('content-length'), r.headers.get('etag'));
}
// 2) contexts for api endpoints from local big bundle
const t = await fs.readFile('D:/work/天穹谋断/参考站点/天网-实时防务情报_files/index-D42utQh4.js.下载','utf8');
const re=/\/api\/[A-Za-z0-9_\-\/\$\{\}\:\.]{2,80}/g;
const seen=new Set(); const ctx=[];
let m;
while((m=re.exec(t))){
  const v=m[0];
  if(v.startsWith('/api/search/mts/api/')) continue;
  if(seen.has(v)) continue; seen.add(v);
  ctx.push('### '+v+'\n'+t.slice(Math.max(0,m.index-350), m.index+250).replace(/\s+/g,' ')+'\n');
}
await fs.writeFile('D:/work/天穹谋断/破甲/api/_contexts.txt', ctx.join('\n'),'utf8');
console.log('CTX', ctx.length);
