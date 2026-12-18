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
const created=await bsend('Target.createTarget',{url:'https://i.utenet.cn/intelligence-search?searchColumn=JTVCJTIyQzAxJTIyJTVE'});
await sleep(9000);
const list=await getJson('/json/list');
const page=list.find(t=>t.id===created.targetId);
const ws=new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r=>ws.addEventListener('open',r));
let id=0;const p=new Map();
const send=(m,pa={})=>new Promise((res,rej)=>{const i=++id;p.set(i,{res,rej});ws.send(JSON.stringify({id:i,method:m,params:pa}))});
const reqs=[];
ws.addEventListener('message',ev=>{
  const m=JSON.parse(ev.data);
  if(m.id&&p.has(m.id)){const{res,rej}=p.get(m.id);p.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result);return}
  if(m.method==='Network.requestWillBeSent'){const r=m.params.request;if(r.url.includes('/server-api/'))reqs.push({method:r.method,url:r.url,postData:r.postData});}
});
await send('Network.enable');
await send('Runtime.enable');
// 找到第一条情报并点击
const res=await send('Runtime.evaluate',{expression:`(function(){const els=[...document.querySelectorAll('*')].filter(e=>e.textContent&&e.textContent.length>10&&e.children.length===0);return els.length;})()`,returnByValue:true});
console.log('leaf nodes', JSON.stringify(res.result&&res.result.value));
const clickRes=await send('Runtime.evaluate',{expression:`(function(){const a=[...document.querySelectorAll('a')].map(x=>x.getAttribute('href')).filter(Boolean);return JSON.stringify(a.slice(0,30));})()`,returnByValue:true});
console.log('LINKS', clickRes.result&&clickRes.result.value);
await sleep(2000);
console.log('REQS:');
for(const r of reqs) console.log(r.method, r.url.replace('https://i.utenet.cn',''), '|', (r.postData||'').slice(0,200));
process.exit(0);