import fs from 'node:fs/promises';
const t=await fs.readFile('D:/work/天穹谋断/参考站点/天网-实时防务情报_files/index-D42utQh4.js.下载','utf8');
const endIdx=t.indexOf('const C82="/situation/assets');
const anchor=t.indexOf('Array(128).fill(void 0)');
let start=anchor;
// extend backwards to include 'let M5;' if present
const m5=t.lastIndexOf('let M5;', anchor);
if(m5>0 && anchor-m5<200) start=m5;
const seg=t.slice(start,endIdx);
const tail=[
"",
"export async function loadWasm(bytes){ const imports=b82(); const {instance,module}=await WebAssembly.instantiate(bytes, imports); M82(instance,module); return true; }",
"export function encodeStr(s){ return g82(s); }",
"export function decodeStr(s){ return g82(s); }",
"export function ready(){ return M5!==undefined; }",
""
].join('\n');
await fs.writeFile('D:/work/天穹谋断/破甲/_scripts/glue.mjs', seg+tail, 'utf8');
console.log('GLUE WRITTEN', seg.length);