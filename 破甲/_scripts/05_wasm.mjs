
import fs from 'node:fs/promises';
const UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const url='https://i.utenet.cn/situation/assets/index-BrKEq8Fh.wasm';
const r=await fetch(url,{headers:{'User-Agent':UA,Referer:'https://i.utenet.cn/'}});
console.log('STATUS',r.status,r.headers.get('content-type'),r.headers.get('content-length'));
const b=Buffer.from(await r.arrayBuffer());
await fs.writeFile('D:/work/天穹谋断/破甲/js/index-BrKEq8Fh.wasm',b);
console.log('BYTES',b.length);
const mod=await WebAssembly.compile(b);
const ex=WebAssembly.Module.exports(mod);
console.log('EXPORTS',ex.length);
console.log(ex.map(e=>e.kind+':'+e.name).join(', '));
const im=WebAssembly.Module.imports(mod);
console.log('IMPORTS',im.length, im.map(i=>i.module+'.'+i.name).slice(0,20).join(', '));
// strings
const strs=[...b.toString('latin1').matchAll(/[ -~]{6,}/g)].map(m=>m[0]);
const uniq=[...new Set(strs)];
console.log('STRINGS',uniq.length);
console.log(uniq.filter(s=>/md5|sha|hash|hex|encode|sign|util|panic|__wbindgen|string/i.test(s)).slice(0,80).join('\n'));
