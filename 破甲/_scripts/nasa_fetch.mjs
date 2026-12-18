import fs from 'node:fs/promises';
const OUT='D:/work/天穹谋断/破甲/_shot/candidates';
const list=JSON.parse(await fs.readFile(OUT+'/_candidates.json','utf8'));
const want=['SLS_MAF_20260401_ArtemisIILaunch_08','KSC-04012026-Artemis II_Launch-1','iss072e352045','B1B_Crew_Night_Launch','SLS_MAF_20260401_ArtemisIILaunch_01'];
for(const p of list){
  if(!want.includes(p.nasa_id)) continue;
  try{
    const r=await fetch(p.href);
    const j=await r.json();
    const files=(j||[]).map(x=>String(x));
    const orig=files.find(f=>/orig\.jpg$/.test(f)) || files.find(f=>/large\.jpg$/.test(f)) || files[0];
    if(!orig) continue;
    const bytes=Buffer.from(await (await fetch(orig)).arrayBuffer());
    const name=p.nasa_id.replace(/[^a-zA-Z0-9_-]/g,'_')+'.jpg';
    await fs.writeFile(OUT+'/'+name, bytes);
    console.log('saved', name, Math.round(bytes.length/1024)+'KB', orig.split('/').pop());
  }catch(e){ console.log('ERR', p.nasa_id, e.message); }
}