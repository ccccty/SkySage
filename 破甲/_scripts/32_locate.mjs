import fs from 'node:fs/promises';
const t=await fs.readFile('D:/work/天穹谋断/参考站点/天网-实时防务情报_files/index-D42utQh4.js.下载','utf8');
const endIdx=t.indexOf('const C82="/situation/assets');
// find start: search backwards for 'C7=' declaration
const anchor=t.indexOf('Array(128).fill(void 0)');
const seg0=t.lastIndexOf('C7', anchor);
const seg1=t.lastIndexOf(';', seg0-200);
console.log('anchor',anchor,'seg0',seg0,'seg1',seg1);
console.log('PREVIEW START:', t.slice(seg1+1, seg1+120));
console.log('PREVIEW END:', t.slice(endIdx-120, endIdx+60));
console.log('LEN', endIdx-(seg1+1));