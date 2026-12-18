// 天网 API 客户端 v2：guest 登录 + wasm 真实签名 + 响应解压
import crypto from 'node:crypto';
import zlib from 'node:zlib';
import fs from 'node:fs/promises';
import { loadWasm, encodeStr } from './glue.mjs';

export const BASE='https://i.utenet.cn';
const UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const H0={'User-Agent':UA,'Accept':'application/json, text/plain, */*','Origin':BASE,'Referer':BASE+'/','Accept-Language':'zh-CN,zh;q=0.9'};
export const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let ready=false, JWT=null;
export async function init(){
  if(!ready){ const w=await fs.readFile('D:/work/天穹谋断/破甲/js/index-BrKEq8Fh.wasm'); await loadWasm(w); ready=true; }
  if(!JWT){
    const r=await fetch(BASE+'/server-api/api/auth/jwt/token',{method:'POST',headers:{...H0,'Content-Type':'application/json'},body:JSON.stringify({username:'guest',password:'ZIXHTWITg+Jfsu6qfezwkw=='}),signal:AbortSignal.timeout(20000)});
    const j=await r.json(); JWT=j.data;
  }
  return JWT;
}
const ser=o=>{const u=new URLSearchParams();Object.keys(o||{}).sort().forEach(k=>{const v=o[k];if(v!==undefined&&v!==null)u.append(k,typeof v==='object'?JSON.stringify(v):v)});return u.toString()};
export function decodeObject(j){
  if(j&&typeof j.object==='string'&&j.object.length>100&&/^[A-Za-z0-9+/=]+$/.test(j.object.slice(0,60))){
    const b=Buffer.from(j.object,'base64');
    for(const fn of [zlib.inflateSync,zlib.gunzipSync,zlib.inflateRawSync]){ try{ j.object=JSON.parse(fn(b).toString('utf8')); break; }catch(e){} }
  }
  return j;
}
export async function api(path,{method='GET',params=null,data=null,retry=3}={}){
  await init();
  const rid=crypto.randomUUID().replace(/-/g,'');
  const body=data!==null?JSON.stringify(data):null;
  const sign=encodeStr(rid+ser(params)+(body||''));
  const h={...H0,'Cookie':'Authorization='+JWT+'; loginType=0',requestId:rid,sign};
  if(body)h['Content-Type']='application/json';
  let url=BASE+path; const q=ser(params); if(q)url+='?'+q;
  try{
    const r=await fetch(url,{method,headers:h,body:body||undefined,signal:AbortSignal.timeout(20000)});
    const txt=await r.text();
    let j; try{ j=JSON.parse(txt); }catch(e){ return {raw:txt,status:r.status}; }
    return decodeObject(j);
  }catch(e){
    if(retry>0){ await sleep(2000); return api(path,{method,params,data,retry:retry-1}); }
    throw e;
  }
}