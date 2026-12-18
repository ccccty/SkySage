import fs from 'node:fs/promises';
const dir='D:/work/天穹谋断/参考站点/天网-实时防务情报_files/';
const files=(await fs.readdir(dir)).filter(f=>f.endsWith('.css'));
console.log('CSS FILES', files.join(', '));
const vars={}; const colors={};
for(const f of files){
  const t=await fs.readFile(dir+f,'utf8');
  for(const m of t.matchAll(/--([a-zA-Z0-9-]+)\s*:\s*([^;{}]+);/g)){ vars[m[1]]=m[2].trim(); }
  for(const m of t.matchAll(/#([0-9a-fA-F]{3,8})\b/g)){ const k='#'+m[1].toLowerCase(); colors[k]=(colors[k]||0)+1; }
}
const top=Object.entries(colors).sort((a,b)=>b[1]-a[1]).slice(0,40);
console.log('TOP COLORS');
for(const [k,v] of top) console.log('  ',k,v);
const vv=Object.entries(vars).filter(([k])=>/color|bg|background|primary|text|border|theme|blue|dark/i.test(k));
console.log('VARS', vv.length);
for(const [k,v] of vv.slice(0,60)) console.log('  --'+k+': '+v);