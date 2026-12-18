import http from 'node:http';
import fs from 'node:fs/promises';
const PORT=9333;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function getJson(p){return new Promise((res,rej)=>{http.get({host:'127.0.0.1',port:PORT,path:p},r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>{try{res(JSON.parse(d))}catch(e){rej(new Error(d.slice(0,200)))}})}).on('error',rej)})}
const ver=await getJson('/json/version');
const bws=new WebSocket(ver.webSocketDebuggerUrl);
await new Promise(r=>bws.addEventListener('open',r));
let bid=0;const bp=new Map();
const bsend=(m,p={})=>new Promise((res,rej)=>{const i=++bid;bp.set(i,{res,rej});bws.send(JSON.stringify({id:i,method:m,params:p}))});
bws.addEventListener('message',ev=>{const m=JSON.parse(ev.data);if(m.id&&bp.has(m.id)){const{res,rej}=bp.get(m.id);bp.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result)}});
const created=await bsend('Target.createTarget',{url:'about:blank'});
await sleep(700);
const list=await getJson('/json/list');
const page=list.find(t=>t.id===created.targetId);
const ws=new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r=>ws.addEventListener('open',r));
let id=0;const p=new Map();
const send=(m,pa={})=>new Promise((res,rej)=>{const i=++id;p.set(i,{res,rej});ws.send(JSON.stringify({id:i,method:m,params:pa}))});
const reqs=[]; const bodies=[];
ws.addEventListener('message',async ev=>{
  const m=JSON.parse(ev.data);
  if(m.id&&p.has(m.id)){const{res,rej}=p.get(m.id);p.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result);return}
  if(m.method==='Network.requestWillBeSent'){const r=m.params.request;if(r.url.includes('/server-api/'))reqs.push({rid:m.params.requestId,method:r.method,url:r.url,postData:r.postData});}
  if(m.method==='Network.loadingFinished'){const rec=reqs.find(x=>x.rid===m.params.requestId); if(rec&&rec.url.includes('detail')){try{const b=await send('Network.getResponseBody',{requestId:m.params.requestId}); bodies.push({url:rec.url,len:b.body.length,b64:b.base64Encoded}); }catch(e){}}}
});
await send('Network.enable');
await send('Page.enable');
const u='https://i.utenet.cn/information-details?url=NvDtkp6uZi0xGZfGbAWHYYmKSRe02aOToWEiygeyFbo2xStzOFX8c4QarlA09uMRVABNkU3R1MN2mvvi1XCV_Q==&type=C01';
await send('Page.navigate',{url:u});
await sleep(15000);
console.log('REQS:');
for(const r of reqs) console.log(r.method, r.url.replace('https://i.utenet.cn',''), '|', (r.postData||'').slice(0,250));
console.log('DETAIL BODIES', JSON.stringify(bodies));
process.exit(0);