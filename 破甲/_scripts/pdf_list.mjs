import fs from 'node:fs/promises';
const D='D:/work/天穹谋断/破甲/data/intel/details';
const files=(await fs.readdir(D)).filter(f=>f.endsWith('.json'));
const rows=[];
for(const f of files){
  const o=JSON.parse(await fs.readFile(D+'/'+f,'utf8'));
  if((o.fileAddress||[]).length){
    for(const x of o.fileAddress){
      rows.push({articleId:o.articleId, 标题:String(o.title||'').replace(/<[^>]+>/g,''), 来源:o.source||'', 时间:o.reportTime||o.createTime||'', 附件名:x.name||'', 站内路径:x.url||'', 下载地址:x.url?('https://i.utenet.cn'+x.url):''  });
    }
  }
}
function esc(v){ return '"'+String(v==null?'':v).replace(/"/g,'""')+'"'; }
const cols=['articleId','标题','来源','时间','附件名','站内路径','下载地址'];
const csv=[cols.map(esc).join(',')].concat(rows.map(r=>cols.map(c=>esc(r[c])).join(','))).join('\n');
await fs.writeFile('D:/work/天穹谋断/破甲/成果/07_研报附件清单.csv',csv,'utf8');
console.log('PDF ROWS',rows.length);