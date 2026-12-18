
import fs from 'node:fs/promises';
const log=JSON.parse(await fs.readFile('D:/work/天穹谋断/破甲/api/_tour_requests.json','utf8'));
const seen=new Set();
const lines=[];
for(const r of log){
  const path=r.url.replace('https://i.utenet.cn','');
  const key=r.method+' '+path.split('?')[0]+'|'+(r.postData||'').slice(0,200);
  const k2=r.method+' '+path.split('?')[0];
  if(seen.has(k2)) continue;
  seen.add(k2);
  lines.push('### '+r.route+' | '+r.method+' '+path);
  if(r.postData) lines.push('    BODY: '+r.postData.slice(0,500));
  if(r.requestIdH) lines.push('    SIGNED rid='+r.requestIdH);
}
await fs.writeFile('D:/work/天穹谋断/破甲/api/_request_templates.txt',lines.join('\n'),'utf8');
console.log(lines.join('\n').slice(0,9000));
