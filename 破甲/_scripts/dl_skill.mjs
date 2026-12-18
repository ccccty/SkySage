import fs from 'node:fs/promises';
import path from 'node:path';
const OWNER='ConardLi', REPO='garden-skills', PREFIX='skills/beautiful-article';
const DST='D:/work/天穹谋断/tools/garden-skills/beautiful-article';
const api='https://api.github.com/repos/'+OWNER+'/'+REPO+'/git/trees/main?recursive=1';
const r=await fetch(api,{headers:{'User-Agent':'dsh'}});
const j=await r.json();
const files=(j.tree||[]).filter(x=>x.type==='blob'&&x.path.startsWith(PREFIX+'/'));
console.log('files', files.length);
let ok=0, fail=0;
for(const f of files){
  const rel=f.path.slice(PREFIX.length+1);
  const out=path.join(DST, rel);
  await fs.mkdir(path.dirname(out),{recursive:true});
  try{
    const res=await fetch('https://ghfast.top/https://raw.githubusercontent.com/'+OWNER+'/'+REPO+'/main/'+f.path);
    if(!res.ok) throw new Error('HTTP '+res.status);
    const buf=Buffer.from(await res.arrayBuffer());
    await fs.writeFile(out, buf); ok++;
  }catch(e){ fail++; console.log('fail', rel, e.message); }
}
console.log('saved', ok, 'failed', fail);