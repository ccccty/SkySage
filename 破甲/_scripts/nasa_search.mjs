import fs from 'node:fs/promises';
const OUT='D:/work/天穹谋断/破甲/_shot/candidates';
await fs.mkdir(OUT,{recursive:true});
const queries=['rocket launch night','satellite orbit earth','artemis launch','space launch vehicle'];
const picked=[];
for(const q of queries){
  const url='https://images-api.nasa.gov/search?q='+encodeURIComponent(q)+'&media_type=image&page_size=4';
  const r=await fetch(url);
  const j=await r.json();
  const items=(j.collection&&j.collection.items)||[];
  for(const it of items){
    const d=it.data&&it.data[0]||{};
    const href=it.href;
    if(!href) continue;
    picked.push({q, nasa_id:d.nasa_id, title:d.title, href, date:d.date_created});
  }
}
console.log('CANDIDATES', picked.length);
for(const p of picked) console.log(' ', p.nasa_id, '|', (p.title||'').slice(0,60));
await fs.writeFile(OUT+'/_candidates.json', JSON.stringify(picked,null,1),'utf8');