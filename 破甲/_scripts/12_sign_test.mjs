
import crypto from 'node:crypto';
const BASE='https://i.utenet.cn';
const UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const H0={'User-Agent':UA,'Accept':'application/json, text/plain, */*','Origin':BASE,'Referer':BASE+'/','Accept-Language':'zh-CN,zh;q=0.9'};
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const r0=await fetch(BASE+'/server-api/api/auth/jwt/token',{method:'POST',headers:{...H0,'Content-Type':'application/json'},body:JSON.stringify({username:'guest',password:'ZIXHTWITg+Jfsu6qfezwkw=='})});
const JWT=(await r0.json()).data;
const ser=o=>{const u=new URLSearchParams();Object.keys(o||{}).sort().forEach(k=>{const v=o[k];if(v!==undefined&&v!==null)u.append(k,v)});return u.toString()};
async function call(path,{method='GET',params=null,data=null,enc='std'}={}){
  const rid=crypto.randomUUID().replace(/-/g,'');
  const body = data!==null? JSON.stringify(data): null;
  const payload = rid + ser(params) + (method.toLowerCase()==='post'? (body||''):'');
  const sign = Buffer.from(payload,'utf8').toString(enc==='url'?'base64url':'base64');
  const h={...H0,'Cookie':'Authorization='+JWT+'; loginType=0',requestId:rid,sign};
  if(body)h['Content-Type']='application/json';
  let url=BASE+path; const q=ser(params); if(q)url+='?'+q;
  const r=await fetch(url,{method,headers:h,body:body||undefined});
  return {status:r.status,txt:await r.text()};
}
for(const [m,p,d] of [['GET','/server-api/api/search/mts/api/wm/index',null],['POST','/server-api/api/search/intelligence/query',{}],['GET','/server-api/api/search/mts/api/aircraft',null]]){
  for(const enc of ['std','url']){
    const r=await call(p,{method:m,data:d,enc});
    console.log('==',enc,m,p,'->',r.status,r.txt.length,'|',r.txt.slice(0,200).replace(/\s+/g,' '));
    await sleep(400);
  }
}
