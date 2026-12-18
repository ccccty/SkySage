import fs from 'node:fs/promises';
const ROOT='D:/work/天穹谋断/破甲';
const OUT=ROOT+'/成果';
await fs.mkdir(OUT,{recursive:true});
function esc(v){ const s=String(v==null?'':v).replace(/\r?\n/g,' ').replace(/"/g,'""'); return '"'+s+'"'; }
function toCsv(rows,cols){ return [cols.map(esc).join(',')].concat(rows.map(r=>cols.map(c=>esc(r[c])).join(','))).join('\n'); }
function clean(s){ return String(s||'').replace(/<[^>]+>/g,'').replace(/&nbsp;/g,' ').trim(); }
// 情报条目
let items=[];
try{ items=JSON.parse(await fs.readFile(ROOT+'/data/intel/items_all.json','utf8')); }catch(e){ console.log('no items_all'); }
const uniq=new Map(); for(const it of items){ if(it.articleId&&!uniq.has(it.articleId)) uniq.set(it.articleId,it); }
const list=[...uniq.values()];
const rows=list.map(it=>({
  articleId: it.articleId, 标题: clean(it.title), 栏目: it.articleTypeName||it.articleType,
  来源: it.source||'', 来源ID: it.sourceId||'', 发布时间: it.reportTime||'', 入库时间: it.createTime||'',
  标签: (it.label||[]).join('|'), 摘要: clean(it.summary).slice(0,500), 匹配切片: it._sliceKey||''
}));
await fs.writeFile(OUT+'/01_情报条目清单.csv', toCsv(rows,['articleId','标题','栏目','来源','来源ID','发布时间','入库时间','标签','摘要','匹配切片']),'utf8');
console.log('items csv',rows.length);
// 正文索引
try{
  const idx=JSON.parse(await fs.readFile(OUT+'/情报正文/_index.json','utf8'));
  await fs.writeFile(OUT+'/02_正文清单.csv', toCsv(idx,['articleId','title','source','type','reportTime','labels','len','originalUrl','file']),'utf8');
  console.log('detail csv',idx.length);
}catch(e){ console.log('no detail index', e.message); }
// 来源统计
const src={}; for(const it of list){ const k=it.source||'(未知)'; src[k]=src[k]||{来源:k,来源ID:it.sourceId,条数:0}; src[k].条数++; }
await fs.writeFile(OUT+'/03_来源分布.csv', toCsv(Object.values(src).sort((a,b)=>b.条数-a.条数),['来源','来源ID','条数']),'utf8');
// 标签体系
try{
  const st=JSON.parse(await fs.readFile(ROOT+'/api/decoded/news_C01___server_api_api_search_intelligence_get_search_tree.json','utf8'));
  const rows2=[]; (function w(n,parent){ for(const x of n||[]){ rows2.push({一级:parent||x.name,标签:x.name,ID:x.id,可检索:x.isSearch,用户标签:x.isUserTag}); if(x.children&&x.children.length) w(x.children,parent||x.name); } })(st.object.children,'');
  await fs.writeFile(OUT+'/04_标签体系.csv', toCsv(rows2,['一级','标签','ID','可检索','用户标签']),'utf8');
  console.log('tags',rows2.length);
}catch(e){ console.log('tree err',e.message); }
// 栏目树
try{
  const col=JSON.parse(await fs.readFile(ROOT+'/api/decoded/home___server_api_api_manager_rest_rtdi_column_query.json','utf8'));
  const rows3=[]; (function w(n,p){ for(const x of n||[]){ rows3.push({编码:x.code,名称:x.name,父级:p||x.pCode||'',ID:x.id,排序:x.sort}); if(x.children&&x.children.length) w(x.children,x.code); } })(col.object,'');
  await fs.writeFile(OUT+'/05_栏目树.csv', toCsv(rows3,['编码','名称','父级','ID','排序']),'utf8');
  console.log('cols',rows3.length);
}catch(e){ console.log('col err',e.message); }
// MTS 数据集统计
const mtsDir=ROOT+'/data/mts';
const files=(await fs.readdir(mtsDir)).filter(f=>f.endsWith('.json')&&!f.startsWith('_'));
const mrows=[];
for(const f of files){
  const j=JSON.parse(await fs.readFile(mtsDir+'/'+f,'utf8'));
  const o=j.object;
  const n=Array.isArray(o)?o.length:(o&&typeof o==='object'?1:0);
  const sample=Array.isArray(o)?o[0]:(o||{});
  mrows.push({数据集:f.replace(/\.json$/,''),记录数:n,字段:Object.keys(sample||{}).slice(0,25).join('|'),字节:JSON.stringify(j).length});
}
await fs.writeFile(OUT+'/06_态势数据集清单.csv', toCsv(mrows,['数据集','记录数','字段','字节']),'utf8');
console.log('mts',mrows.length);