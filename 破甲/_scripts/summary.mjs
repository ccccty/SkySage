import fs from 'node:fs/promises';
const ROOT='D:/work/天穹谋断/破甲';
const items=JSON.parse(await fs.readFile(ROOT+'/data/intel/items_all.json','utf8'));
let det=[];
try{ det=JSON.parse(await fs.readFile(ROOT+'/成果/情报正文/_index.json','utf8')); }catch(e){ try{ for(const f of (await fs.readdir(ROOT+'/data/intel/details')).filter(x=>x.endsWith('.json'))){ det.push(JSON.parse(await fs.readFile(ROOT+'/data/intel/details/'+f,'utf8'))); } }catch(e2){} }
const byType={}, bySource={}, byMonth={};
for(const it of items){ byType[it.articleTypeName||it.articleType]=(byType[it.articleTypeName||it.articleType]||0)+1; bySource[it.source||'(未知)']=(bySource[it.source||'(未知)']||0)+1; const m=(it.reportTime||it.createTime||'').slice(0,7); if(m) byMonth[m]=(byMonth[m]||0)+1; }
const L=[];
L.push('# 成果汇总','');
L.push('采集时间：2026-11-23（Asia/Shanghai）');
L.push('');
L.push('## 一、情报条目');
L.push('');
L.push('去重后条目总数：**'+items.length+'** 条');
L.push('');
L.push('| 栏目 | 条数 |');
L.push('|---|---|');
for(const [k,v] of Object.entries(byType).sort((a,b)=>b[1]-a[1])) L.push('| '+k+' | '+v+' |');
L.push('');
L.push('## 二、正文');
L.push('');
L.push('已抓取正文：**'+det.length+'** 篇（中英文正文各一份，含来源、时间、标签、原文链接、附件）');
L.push('');
L.push('## 三、来源分布（Top 20）');
L.push('');
L.push('| 来源 | 条数 |');
L.push('|---|---|');
for(const [k,v] of Object.entries(bySource).sort((a,b)=>b[1]-a[1]).slice(0,20)) L.push('| '+k+' | '+v+' |');
L.push('');
L.push('## 四、时间分布');
L.push('');
L.push('| 月份 | 条数 |');
L.push('|---|---|');
for(const [k,v] of Object.entries(byMonth).sort()) L.push('| '+k+' | '+v+' |');
L.push('');
L.push('## 五、态势数据集');
L.push('');
function rowsOf(o){ if(Array.isArray(o)) return o; if(o&&typeof o==='object'){ for(const k of ['features','data','list','records','items','rows','datas']){ if(Array.isArray(o[k])) return o[k]; } return [o]; } return []; }
const mts=[]; for(const f of (await fs.readdir(ROOT+'/data/mts')).filter(x=>x.endsWith('.json')&&!x.startsWith('_'))){ const j=JSON.parse(await fs.readFile(ROOT+'/data/mts/'+f,'utf8')); mts.push({n:f.replace('.json',''),c:rowsOf(j.object).length,b:JSON.stringify(j).length}); }
L.push('| 数据集 | 记录数 | 体积 |');
L.push('|---|---|---|');
for(const m of mts.sort((a,b)=>b.b-a.b)) L.push('| '+m.n+' | '+m.c+' | '+(m.b/1024).toFixed(0)+' KB |');
L.push('');
await fs.writeFile(ROOT+'/成果/00_成果汇总.md', L.join('\n'),'utf8');
console.log('summary written', items.length, det.length, mts.length);