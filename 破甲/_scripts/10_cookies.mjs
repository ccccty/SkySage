
import http from 'node:http';
import fs from 'node:fs/promises';
const PORT=9333;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function getJson(path){return new Promise((res,rej)=>{http.get({host:'127.0.0.1',port:PORT,path},r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>{try{res(JSON.parse(d))}catch(e){rej(new Error(d.slice(0,200)))}})}).on('error',rej)})}
const ver=await getJson('/json/version');
const bws=new WebSocket(ver.webSocketDebuggerUrl);
await new Promise(r=>bws.addEventListener('open',r));
let id=0; const pend=new Map();
function send(method,params={}){return new Promise((res,rej)=>{const i=++id;pend.set(i,{res,rej});bws.send(JSON.stringify({id:i,method,params}))})}
bws.addEventListener('message',ev=>{const m=JSON.parse(ev.data);if(m.id&&pend.has(m.id)){const{res,rej}=pend.get(m.id);pend.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result)}});
const ck=await send('Storage.getCookies',{browserContextId:undefined});
console.log('COOKIES', JSON.stringify(ck.cookies.map(c=>({n:c.name,v:c.value.slice(0,60),d:c.domain,p:c.path})),null,1));
// localStorage of page
const list=await getJson('/json/list');
const page=list.find(t=>t.url.includes('i.utenet.cn'));
if(page){
  const ws=new WebSocket(page.webSocketDebuggerUrl);
  await new Promise(r=>ws.addEventListener('open',r));
  let i2=0; const p2=new Map();
  const s2=(m,p={})=>new Promise((res,rej)=>{const i=++i2;p2.set(i,{res,rej});ws.send(JSON.stringify({id:i,method:m,params:p}))});
  ws.addEventListener('message',ev=>{const m=JSON.parse(ev.data);if(m.id&&p2.has(m.id)){const{res,rej}=p2.get(m.id);p2.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result)}});
  const ls=await s2('Runtime.evaluate',{expression:'JSON.stringify({ls:Object.fromEntries(Object.entries(localStorage)),ss:Object.fromEntries(Object.entries(sessionStorage)),cookie:document.cookie})',returnByValue:true});
  console.log('STORAGE', ls.result.value.slice(0,2000));
}
process.exit(0);
