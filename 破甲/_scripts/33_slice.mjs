import fs from 'node:fs/promises';
import { execFileSync } from 'node:child_process';
const t=await fs.readFile('D:/work/天穹谋断/参考站点/天网-实时防务情报_files/index-D42utQh4.js.下载','utf8');
const endIdx=t.indexOf('const C82="/situation/assets');
const anchor=t.indexOf('Array(128).fill(void 0)');
for(const back of [0,120,300,800,2000]){
  const start=anchor-back;
  const seg=t.slice(start,endIdx);
  await fs.writeFile('D:/work/天穹谋断/破甲/_scripts/_seg_try.js', seg);
  try{ execFileSync(process.execPath,['--check','D:/work/天穹谋断/破甲/_scripts/_seg_try.js'],{stdio:'pipe'}); console.log('OK back='+back, 'len='+seg.length); }
  catch(e){ console.log('SYNTAX FAIL back='+back, (e.stderr||'').toString().split('\n').slice(0,3).join(' | ')); }
}