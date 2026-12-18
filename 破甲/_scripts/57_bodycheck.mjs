import fs from 'node:fs/promises';
const D='D:/work/天穹谋断/破甲/data/intel/details';
const files=(await fs.readdir(D)).filter(f=>f.endsWith('.json'));
const byType={}; let totalChars=0; let withPdf=0; const samples=[];
for(const f of files){
  const o=JSON.parse(await fs.readFile(D+'/'+f,'utf8'));
  const t=o.articleType; byType[t]=byType[t]||{n:0,chars:0,pdf:0};
  const c=String(o.content||'').replace(/<[^>]+>/g,'').length;
  byType[t].n++; byType[t].chars+=c; totalChars+=c;
  if((o.fileAddress||[]).length){ byType[t].pdf++; withPdf++; }
}
console.log('types:');
for(const [k,v] of Object.entries(byType)) console.log('  '+k, 'n='+v.n, 'avgChars='+Math.round(v.chars/v.n), 'withPdf='+v.pdf);
console.log('total body chars', totalChars, 'avg', Math.round(totalChars/files.length));
// 抽查最长的一篇
const arr=[];
for(const f of files){ const o=JSON.parse(await fs.readFile(D+'/'+f,'utf8')); arr.push({f,c:String(o.content||'').replace(/<[^>]+>/g,'').length,t:o.articleType,title:String(o.title).slice(0,40)}); }
arr.sort((a,b)=>b.c-a.c);
console.log('TOP:', JSON.stringify(arr.slice(0,5)));