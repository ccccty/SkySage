import fs from 'node:fs/promises';
const ROOT='D:/work/天穹谋断/破甲';
const SRC=ROOT+'/data/mts';
const DST=ROOT+'/成果/态势数据CSV';
await fs.mkdir(DST,{recursive:true});
function esc(v){ const s=typeof v==='object'?JSON.stringify(v):String(v==null?'':v); return '"'+s.replace(/"/g,'""').replace(/\r?\n/g,' ')+'"'; }
function rowsOf(o){
  if(Array.isArray(o)) return o;
  if(o&&typeof o==='object'){
    for(const k of ['features','data','list','records','items','rows','datas']){ if(Array.isArray(o[k])) return o[k].map(x=>x&&x.properties?{...x.properties,_lon:(x.geometry&&x.geometry.coordinates&&x.geometry.coordinates[0]),_lat:(x.geometry&&x.geometry.coordinates&&x.geometry.coordinates[1])}:x); }
    return [o];
  }
  return [];
}
const files=(await fs.readdir(SRC)).filter(f=>f.endsWith('.json')&&!f.startsWith('_'));
const report=[];
for(const f of files){
  const j=JSON.parse(await fs.readFile(SRC+'/'+f,'utf8'));
  const rows=rowsOf(j.object);
  if(!rows.length){ report.push(f+' EMPTY'); continue; }
  const cols=[...new Set(rows.flatMap(x=>Object.keys(x||{})))];
  const lines=[cols.map(esc).join(',')];
  for(const r of rows) lines.push(cols.map(c=>esc(r&&r[c])).join(','));
  await fs.writeFile(DST+'/'+f.replace(/\.json$/,'.csv'), lines.join('\n'),'utf8');
  report.push(f+' rows='+rows.length+' cols='+cols.length);
}
console.log(report.join('\n'));