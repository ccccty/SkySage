import fs from 'node:fs/promises';
import crypto from 'node:crypto';
import { loadWasm, encodeStr } from './glue.mjs';
const wasm=await fs.readFile('D:/work/天穹谋断/破甲/js/index-BrKEq8Fh.wasm');
await loadWasm(wasm);
const BASE='https://i.utenet.cn';
const UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const H0={'User-Agent':UA,'Accept':'application/json, text/plain, */*','Origin':BASE,'Referer':BASE+'/','Accept-Language':'zh-CN,zh;q=0.9'};
const r0=await fetch(BASE+'/server-api/api/auth/jwt/token',{method:'POST',headers:{...H0,'Content-Type':'application/json'},body:JSON.stringify({username:'guest',password:'ZIXHTWITg+Jfsu6qfezwkw=='})});
const JWT=(await r0.json()).data;
const ser=o=>{const u=new URLSearchParams();Object.keys(o||{}).sort().forEach(k=>{const v=o[k];if(v!==undefined&&v!==null)u.append(k,v)});return u.toString()};
async function call(path,{method='GET',params=null,data=null}={}){
  const rid=crypto.randomUUID().replace(/-/g,'');
  const body=data!==null?JSON.stringify(data):null;
  const sign=encodeStr(rid+ser(params)+(body||''));
  const h={...H0,'Cookie':'Authorization='+JWT+'; loginType=0',requestId:rid,sign};
  if(body)h['Content-Type']='application/json';
  let url=BASE+path;const q=ser(params);if(q)url+='?'+q;
  const r=await fetch(url,{method,headers:h,body:body||undefined});
  const txt=await r.text();
  return {status:r.status,txt};
}
const qb={key:'',participle:true,searchColumn:'C01',page:1,size:10,requestTimeStamp:Date.now()};
const a=await call('/server-api/api/search/intelligence/query',{method:'POST',data:qb});
console.log('QUERY', a.status, a.txt.slice(0,150));
const b=await call('/server-api/api/search/mts/api/aircraft',{params:{east:180,north:90,south:-90,west:-180}});
console.log('AIRCRAFT', b.status, b.txt.slice(0,150));