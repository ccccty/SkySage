import fs from 'node:fs/promises';
const ROOT='D:/work/天穹谋断/破甲';
const BASE=ROOT+'/成果/情报正文';
async function walk(d){ const out=[]; for(const e of await fs.readdir(d,{withFileTypes:true})){ const p=d+'/'+e.name; if(e.isDirectory()) out.push(...await walk(p)); else if(e.name.endsWith('.md')) out.push(p); } return out; }
const files=await walk(BASE);
files.sort();
const parts=[];
for(const f of files){ parts.push(await fs.readFile(f,'utf8')); }
await fs.writeFile(ROOT+'/成果/情报正文合集.md', parts.join('\n\n---\n\n'), 'utf8');
console.log('COMBINED', files.length, 'files', (parts.join('').length/1024).toFixed(1), 'KB');