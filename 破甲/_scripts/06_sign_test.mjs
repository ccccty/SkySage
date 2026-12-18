
import crypto from 'node:crypto';
const BASE='https://i.utenet.cn';
const UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
function rid(){ return crypto.randomUUID().replace(/-/g,''); }
function ser(params){ const u=new URLSearchParams(); Object.keys(params||{}).sort().forEach(k=>{const v=params[k]; if(v!==undefined&&v!==null)u.append(k,v);}); return u.toString(); }
function b64(s){ return Buffer.from(s,'utf8').toString('base64'); }
function b64url(s){ return Buffer.from(s,'utf8').toString('base64').replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,''); }
async function call(path, method='GET', params=null, data=null, enc='std'){
  const id=rid();
  const body = data? JSON.stringify(data): null;
  const payload = id + ser(params) + (method==='post'? (body||''): '');
  const sign = enc==='url'? b64url(payload): b64(payload);
  const headers={'User-Agent':UA,'Accept':'application/json, text/plain, */*','Origin':BASE,'Referer':BASE+'/','requestId':id,'sign':sign};
  let url=BASE+path; const q=ser(params); if(q) url+='?'+q;
  if(body) headers['Content-Type']='application/json';
  const r=await fetch(url,{method,headers,body:body||undefined});
  const txt=await r.text();
  return {status:r.status, txt};
}
const eps=[
 ['GET','/server-api/api/search/mts/api/wm/index',null,null],
 ['GET','/server-api/api/search/mts/api/ir/warstats',null,null],
 ['GET','/server-api/api/search/mts/api/events',null,null],
 ['GET','/server-api/api/search/mts/api/aircraft',null,null],
];
for(const [m,p,pa,d] of eps){
 for(const enc of ['std','url']){
  const r=await call(p,m,pa,d,enc);
  console.log('==',enc,m,p,'->',r.status,r.txt.length, r.txt.slice(0,300).replace(/\s+/g,' '));
  await new Promise(r=>setTimeout(r,300));
 }
}
