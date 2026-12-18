import fs from 'node:fs/promises';
import { loadWasm, encodeStr } from './glue.mjs';
const wasm=await fs.readFile('D:/work/天穹谋断/破甲/js/index-BrKEq8Fh.wasm');
await loadWasm(wasm);
console.log('WASM LOADED');
const recs=JSON.parse(await fs.readFile('D:/work/天穹谋断/破甲/api/_capture_full_headers.json','utf8'));
const r=recs.find(x=>x.url.includes('intelligence/query'));
const rid=r.headers.requestId, body=r.postData, realSign=r.headers.sign;
let got;
try{ got=encodeStr(rid+body); }catch(e){ console.log('ENCODE ERR', e.message); }
console.log('REAL', realSign.slice(0,80));
console.log('GOT ', (got||'').slice(0,80));
console.log('MATCH', got===realSign, 'len', (got||'').length, realSign.length);
const rid2=(await import('node:crypto')).randomUUID().replace(/-/g,'');
console.log('SAMPLE', encodeStr(rid2+'{}').slice(0,60));