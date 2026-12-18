import { api } from './api2.mjs';
import fs from 'node:fs/promises';
const addr='NvDtkp6uZi0xGZfGbAWHYYmKSRe02aOToWEiygeyFbo2xStzOFX8c4QarlA09uMRVABNkU3R1MN2mvvi1XCV_Q==';
const r=await api('/server-api/api/search/rest/qb-search/intelligence/detail',{params:{secretName:addr,type:'C01'}});
console.log('CODE', r.code, r.msg, 'success', r.success);
const o=r.object||{};
console.log('KEYS', Object.keys(o).join(', '));
for(const k of Object.keys(o).slice(0,25)){ const v=o[k]; console.log('  ',k,'=>',typeof v==='object'?JSON.stringify(v).slice(0,120):String(v).slice(0,120)); }
await fs.writeFile('D:/work/天穹谋断/破甲/api/_sample_detail.json', JSON.stringify(o,null,1),'utf8');