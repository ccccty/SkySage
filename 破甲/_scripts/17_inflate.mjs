
import fs from 'node:fs/promises';
import zlib from 'node:zlib';
const SRC='D:/work/天穹谋断/破甲/api/bodies/';
const DST='D:/work/天穹谋断/破甲/api/decoded/';
await fs.mkdir(DST,{recursive:true});
const files=(await fs.readdir(SRC)).filter(f=>f.endsWith('.json'));
function tryInflate(s){
  const b=Buffer.from(s,'base64');
  for(const fn of [zlib.inflateSync,zlib.gunzipSync,zlib.inflateRawSync]){
    try{ return JSON.parse(fn(b).toString('utf8')); }catch(e){}
  }
  return null;
}
let ok=0,fail=0;
for(const f of files){
  const t=await fs.readFile(SRC+f,'utf8');
  let j=null;
  try{ j=JSON.parse(t); }catch(e){ fail++; continue; }
  if(typeof j.object==='string' && /^[A-Za-z0-9+/=]+$/.test(j.object.slice(0,80)) && j.object.length>100){
    const dec=tryInflate(j.object);
    if(dec){ j.object=dec; ok++; } else fail++;
  }
  await fs.writeFile(DST+f.replace(/__[0-9a-f]{8}\.json$/,'.json'), JSON.stringify(j,null,1),'utf8');
}
console.log('DECODED',ok,'FAIL',fail,'TOTAL',files.length);
// summarize decoded query response
const q=JSON.parse(await fs.readFile(DST+'news_C01___server_api_api_search_intelligence_query.json','utf8'));
console.log('QUERY KEYS', Object.keys(q));
const o=q.object;
console.log('OBJ KEYS', Object.keys(o||{}));
for(const k of Object.keys(o||{})){
  const v=o[k];
  console.log(' ',k,'=',Array.isArray(v)?('array['+v.length+']'):typeof v, typeof v==='object'&&!Array.isArray(v)?JSON.stringify(v).slice(0,200):(Array.isArray(v)?JSON.stringify(v[0]).slice(0,400):String(v).slice(0,120)));
}
