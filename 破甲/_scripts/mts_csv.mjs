import fs from 'node:fs/promises';
const ROOT='D:/work/天穹谋断/破甲';
const SRC=ROOT+'/data/mts';
const DST=ROOT+'/成果/态势数据CSV';
await fs.mkdir(DST,{recursive:true});
function esc(v){ const s=typeof v==='object'?JSON.stringify(v):String(v==null?'':v); return '"'+s.replace(/"/g,'""').replace(/\r?\n/g,' ')+'"'; }
const files=(await fs.readdir(SRC)).filter(f=>f.endsWith('.json')&&!f.startsWith('_'));
const report=[];
for(const f of files){
  const j=JSON.parse(await fs.readFile(SRC+'/'+f,'utf8'));
  const o=j.object;
  if(!Array.isArray(o)||!o.length){ report.push(f+' (非数组，跳过)'); continue; }
  const cols=[...new Set(o.flatMap(x=>Object.keys(x||{})))];
  const lines=[cols.map(esc).join(',')];
  for(const r of o) lines.push(cols.map(c=>esc(r&&r[c])).join(','));
  await fs.writeFile(DST+'/'+f.replace(/\.json$/,'.csv'), lines.join('\n'),'utf8');
  report.push(f+' rows='+o.length+' cols='+cols.length);
}
console.log(report.join('\n'));