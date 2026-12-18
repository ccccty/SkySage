
import crypto from 'node:crypto';
import { login, BASE, decodeObject, sleep } from './api_client.mjs';
const UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const H0={'User-Agent':UA,'Accept':'application/json, text/plain, */*','Origin':BASE,'Referer':BASE+'/','Accept-Language':'zh-CN,zh;q=0.9'};
const JWT=await login();
const ser=o=>{const u=new URLSearchParams();Object.keys(o||{}).sort().forEach(k=>{const v=o[k];if(v!==undefined&&v!==null)u.append(k,v)});return u.toString()};
async function raw(path,{method='GET',params=null,data=null,mode='ok',cookieExtra=''}){
  const rid=crypto.randomUUID().replace(/-/g,'');
  const body=data!==null?JSON.stringify(data):null;
  let sign=null;
  if(mode==='ok') sign=Buffer.from(rid+ser(params)+(body||''),'utf8').toString('base64');
  if(mode==='bad') sign='AAAA'+Buffer.from('garbage','utf8').toString('base64');
  const h={...H0,'Cookie':'Authorization='+JWT+'; loginType=0; userInfo='+encodeURIComponent('{"username":"guest","name":"guest"}')+cookieExtra};
  if(mode!=='none'){h['requestId']=rid;h['sign']=sign;}
  if(body)h['Content-Type']='application/json';
  let url=BASE+path;const q=ser(params);if(q)url+='?'+q;
  const r=await fetch(url,{method,headers:h,body:body||undefined});
  let t=await r.text(); let j=null; try{j=decodeObject(JSON.parse(t))}catch(e){}
  return {status:r.status,code:j&&j.code,msg:j&&j.msg,len:t.length};
}
const qb={key:'',participle:true,searchColumn:'C01',page:1,size:10,requestTimeStamp:Date.now()};
for(const mode of ['none','bad','ok']){
  console.log('query sign='+mode, JSON.stringify(await raw('/server-api/api/search/intelligence/query',{method:'POST',data:qb,mode})));
  await sleep(500);
}
console.log('aircraft coords', JSON.stringify(await raw('/server-api/api/search/mts/api/aircraft',{params:{east:180,north:90,south:-90,west:-180},mode:'ok'})));
console.log('aircraft coords nosign', JSON.stringify(await raw('/server-api/api/search/mts/api/aircraft',{params:{east:180,north:90,south:-90,west:-180},mode:'none'})));
