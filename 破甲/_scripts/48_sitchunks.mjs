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
const created=await bsend('Target.createTarget',{url:'https://i.utenet.cn/page-situation'});
await sleep(2000);
const list=await getJson('/json/list');
const page=list.find(t=>t.id===created.targetId);
const ws=new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r=>ws.addEventListener('open',r));
let id=0;const p=new Map();
const send=(m,pa={})=>new Promise((res,rej)=>{const i=++id;p.set(i,{res,rej});ws.send(JSON.stringify({id:i,method:m,params:pa}))});
const js=new Set(); const reqs=[];
ws.addEventListener('message',ev=>{
  const m=JSON.parse(ev.data);
  if(m.id&&p.has(m.id)){const{res,rej}=p.get(m.id);p.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result);return}
  if(m.method==='Network.responseReceived'){const r=m.params.response;if(r.url.endsWith('.js'))js.add(r.url);}
  if(m.method==='Network.requestWillBeSent'){const r=m.params.request;if(r.url.includes('/server-api/'))reqs.push({method:r.method,url:r.url,postData:r.postData});}
});
await send('Network.enable');
await send('Page.enable');
await send('Page.navigate',{url:'https://i.utenet.cn/page-situation'});
await sleep(18000);
console.log('JS FILES', js.size);
const arr=[...js];
await fs.writeFile('D:/work/天穹谋断/破甲/js/_situation_chunks.json',JSON.stringify(arr,null,1),'utf8');
// download
const UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
for(const u of arr){
  try{
    const name=u.split('/').pop();
    const r=await fetch(u,{headers:{'User-Agent':UA,Referer:'https://i.utenet.cn/'}});
    const b=Buffer.from(await r.arrayBuffer());
    await fs.writeFile('D:/work/天穹谋断/破甲/js/'+name,b);
  }catch(e){ console.log('dl fail',u); }
}
console.log('REQS', reqs.length);
for(const r of reqs) console.log(r.method, r.url.replace('https://i.utenet.cn','').slice(0,120), '|', (r.postData||'').slice(0,150));
process.exit(0);