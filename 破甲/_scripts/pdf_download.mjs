import fs from 'node:fs/promises';
import path from 'node:path';
const ROOT='D:/work/天穹谋断/破甲';
const OUT=ROOT+'/成果/研报PDF';
await fs.mkdir(OUT,{recursive:true});
const csv=await fs.readFile(ROOT+'/成果/07_研报附件清单.csv','utf8');
const lines=csv.split('\n').slice(1).filter(Boolean);
const UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
let ok=0,fail=0;
for(const line of lines){
  const m=line.match(/,"([^"]*)","([^"]*)",(""|[^,]*),"([^"]*)","([^"]*)","([^"]*)"$/);
  if(!m){ continue; }
  const name=m[4], url=m[6];
  if(!url||!name) { fail++; continue; }
  const safe=name.replace(/[\\/:*?"<>|]/g,'_').slice(0,120);
  const target=path.join(OUT,safe.endsWith('.pdf')?safe:safe+'.pdf');
  try{
    const existing=await fs.stat(target).catch(()=>null);
    if(existing&&existing.size>1000){ ok++; continue; }
    const r=await fetch(url,{headers:{'User-Agent':UA,Referer:'https://i.utenet.cn/'},signal:AbortSignal.timeout(60000)});
    if(!r.ok){ fail++; console.log('HTTP',r.status,name); continue; }
    const b=Buffer.from(await r.arrayBuffer());
    await fs.writeFile(target,b);
    ok++; console.log('OK',(b.length/1024).toFixed(0)+'KB',name);
  }catch(e){ fail++; console.log('ERR',name,e.message); }
  await new Promise(r=>setTimeout(r,900));
}
console.log('PDF DONE ok',ok,'fail',fail);