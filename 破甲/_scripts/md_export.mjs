import fs from 'node:fs/promises';
import path from 'node:path';
const ROOT='D:/work/天穹谋断/破甲';
const DET=ROOT+'/data/intel/details';
const OUT=ROOT+'/成果/情报正文';
await fs.mkdir(OUT,{recursive:true});
function html2text(h){
  if(!h) return '';
  let s=String(h);
  s=s.replace(/<script[\s\S]*?<\/script>/gi,'').replace(/<style[\s\S]*?<\/style>/gi,'');
  s=s.replace(/<br\s*\/?>/gi,'\n').replace(/<\/(p|div|h[1-6]|li|tr)>/gi,'\n');
  s=s.replace(/<img[^>]*src=["']([^"']+)["'][^>]*>/gi,'\n[图片] $1\n');
  s=s.replace(/<[^>]+>/g,'');
  s=s.replace(/&nbsp;/g,' ').replace(/&amp;/g,'&').replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&#39;/g,"'");
  s=s.replace(/\n{3,}/g,'\n\n').replace(/[ \t]+\n/g,'\n').trim();
  return s;
}
function safeName(s){ return String(s||'').replace(/[\\/:*?"<>|\n\r]/g,'_').replace(/\s+/g,' ').trim().slice(0,80); }
const files=(await fs.readdir(DET)).filter(f=>f.endsWith('.json'));
const index=[];
let n=0;
for(const f of files){
  const o=JSON.parse(await fs.readFile(DET+'/'+f,'utf8'));
  const type=o.articleType||'NA';
  const dir=OUT+'/'+type;
  await fs.mkdir(dir,{recursive:true});
  const title=html2text(o.title)||'';
  if(!title && !String(o.content||'').trim()){ continue; }
  const bodyText=html2text(o.content);
  const bodyEn=html2text(o.enContent);
  const files2=(o.fileAddress||[]).map(x=>x.name+' => '+x.url);
  const md=[
    '# '+title,'',
    '- 来源：'+(o.source||'')+(o.sourceEn?'（'+o.sourceEn+'）':''),
    '- 栏目：'+(o.articleTypeName||type),
    '- 发布时间：'+(o.reportTime||o.createTime||''),
    '- 入库时间：'+(o.createTime||''),
    '- 标签：'+((o.label||[]).join('、')||'-'),
    '- 关键词：'+((o.keywords||[]).join('、')||'-'),
    '- 原文链接：'+(o.originalUrl||'-'),
    '- 站内ID：'+o.articleId,'',
    '## 摘要','',html2text(o.summary)||'-','',
    '## 正文','',bodyText||'-','',
  ].join('\n');
  let full=md;
  if(bodyEn) full+='\n## 英文原文正文\n\n'+bodyEn+'\n';
  if(files2.length) full+='\n## 附件\n\n'+files2.map(x=>'- '+x).join('\n')+'\n';
  if((o.imgAddress||[]).length) full+='\n## 图片\n\n'+(o.imgAddress||[]).map(x=>'- '+x).join('\n')+'\n';
  const date=(o.reportTime||o.createTime||'').slice(0,10);
  const name=safeName(date+'_'+title)+'.md';
  await fs.writeFile(dir+'/'+name, full, 'utf8');
  index.push({file:type+'/'+name,articleId:o.articleId,title,source:o.source,type,reportTime:o.reportTime||o.createTime,labels:(o.label||[]).join('|'),len:bodyText.length,originalUrl:o.originalUrl||''});
  n++;
}
await fs.writeFile(ROOT+'/成果/情报正文/_index.json',JSON.stringify(index,null,1),'utf8');
console.log('EXPORTED',n,'files');