import fs from 'node:fs/promises';
import { execFileSync } from 'node:child_process';
const ROOT='D:/work/天穹谋断/破甲';
const OUT=ROOT+'/data/intel';
const files=(await fs.readdir(OUT)).filter(f=>f.endsWith('.jsonl'));
const map=new Map();
for(const f of files){
  const txt=await fs.readFile(OUT+'/'+f,'utf8');
  for(const line of txt.split('\n')){ if(!line.trim())continue; try{ const o=JSON.parse(line); if(o.articleId&&!map.has(o.articleId)) map.set(o.articleId,o); }catch(e){} }
}
const all=[...map.values()];
await fs.writeFile(OUT+'/items_all.json',JSON.stringify(all,null,1),'utf8');
console.log('MERGED',files.length,'files ->',all.length,'unique');
const detDir=OUT+'/details';
const have=new Set((await fs.readdir(detDir)).filter(f=>f.endsWith('.json')).map(f=>f.replace(/\.json$/,'')));
const missing=all.filter(x=>x.articleAddress&&!have.has(x.articleId));
console.log('MISSING DETAILS',missing.length);
const node=process.execPath;
function run(script){ try{ const out=execFileSync(node,[ROOT+'/_scripts/'+script],{encoding:'utf8',timeout:600000}); console.log(script+': '+out.trim()); }catch(e){ console.log(script+' ERR '+(e.stdout||e.message).toString().slice(0,300)); } }
run('md_export.mjs');
run('combine.mjs');
run('csv_export.mjs');
run('summary.mjs');
run('pdf_list.mjs');