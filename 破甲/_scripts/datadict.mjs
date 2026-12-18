import fs from 'node:fs/promises';
const ROOT='D:/work/天穹谋断/破甲';
const D=ROOT+'/api/decoded';
const files=(await fs.readdir(D)).filter(f=>f.endsWith('.json'));
function shape(v,depth,path,out){
  if(depth>2) return;
  if(Array.isArray(v)){ out.push({path,type:'array['+v.length+']',sample:''}); if(v[0]) shape(v[0],depth+1,path+'[]',out); }
  else if(v&&typeof v==='object'){ for(const k of Object.keys(v).slice(0,40)) shape(v[k],depth+1,path?path+'.'+k:k,out); }
  else out.push({path,type:typeof v,sample:String(v).slice(0,60)});
}
const lines=['# 数据字典（由接口响应样本自动提取）',''];
const seen=new Set();
for(const f of files){
  const key=f.replace(/^[a-z_0-9]+___/,'').replace(/__[0-9a-f]{8}\.json$/,'').replace(/\.json$/,'');
  if(seen.has(key)) continue; seen.add(key);
  let j; try{ j=JSON.parse(await fs.readFile(D+'/'+f,'utf8')); }catch(e){ continue; }
  const o=j.object;
  if(o===undefined||o===null) continue;
  const rows=[]; shape(o,0,'object',rows);
  if(!rows.length) continue;
  lines.push('## '+key.replace(/_/g,'/'),'');
  lines.push('| 字段路径 | 类型 | 样例 |');
  lines.push('|---|---|---|');
  for(const r of rows.slice(0,50)) lines.push('| '+r.path+' | '+r.type+' | '+String(r.sample).replace(/\|/g,'/').replace(/\n/g,' ')+' |');
  lines.push('');
}
await fs.writeFile(ROOT+'/成果/数据字典.md', lines.join('\n'),'utf8');
console.log('DICT SECTIONS', seen.size, 'chars', lines.join('\n').length);