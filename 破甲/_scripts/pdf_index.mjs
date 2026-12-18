import fs from 'node:fs/promises';
const ROOT='D:/work/天穹谋断/破甲';
const csv=await fs.readFile(ROOT+'/成果/07_研报附件清单.csv','utf8');
const lines=csv.split('\n').slice(1).filter(Boolean);
const rows=[];
for(const line of lines){
  const m=line.match(/^"([^"]*)","([^"]*)","([^"]*)","([^"]*)","([^"]*)"/);
  if(m) rows.push({id:m[1],title:m[2],source:m[3],time:m[4],name:m[5]});
}
const files=new Set((await fs.readdir(ROOT+'/成果/研报PDF')).filter(f=>f.endsWith('.pdf')));
const L=['# 研报 PDF 原文目录','', '共 '+files.size+' 份，存放于 成果/研报PDF/',''];
L.push('| # | 标题 | 来源 | 时间 | 文件名 |');
L.push('|---|---|---|---|---|');
let i=0;
for(const r of rows){
  const safe=r.name.replace(/[\\/:*?"<>|]/g,'_').slice(0,120);
  const fn=(safe.endsWith('.pdf')?safe:safe+'.pdf');
  if(!files.has(fn)) continue;
  i++;
  L.push('| '+i+' | '+r.title.replace(/\|/g,'/')+' | '+r.source+' | '+r.time+' | '+fn+' |');
}
await fs.writeFile(ROOT+'/成果/08_研报PDF目录.md', L.join('\n'),'utf8');
console.log('PDF INDEX', i);