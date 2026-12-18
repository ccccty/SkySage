import { spawn } from 'node:child_process';
import fs from 'node:fs/promises';
import http from 'node:http';
const CHROME='C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const PORT=9334;
function getJson(p){return new Promise((res,rej)=>{http.get({host:'127.0.0.1',port:PORT,path:p},r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>{try{res(JSON.parse(d))}catch(e){rej(new Error(d.slice(0,200)))}})}).on('error',rej)})}
let ver; try{ ver=await getJson('/json/version'); }catch(e){
  const env={...process.env}; delete env.ELECTRON_RUN_AS_NODE;
  const p=spawn(CHROME,['--headless=new','--remote-debugging-port='+PORT,'--user-data-dir=D:\\work\\天穹谋断\\破甲\\_shot','--no-first-run','--disable-gpu','--window-size=1680,1100','about:blank'],{detached:true,stdio:'ignore',env});
  p.unref();
  for(let i=0;i<40;i++){ await sleep(400); try{ ver=await getJson('/json/version'); break; }catch(e){} }
}
const bws=new WebSocket(ver.webSocketDebuggerUrl);
await new Promise(r=>bws.addEventListener('open',r));
let bid=0;const bp=new Map();
const bsend=(m,p={})=>new Promise((res,rej)=>{const i=++bid;bp.set(i,{res,rej});bws.send(JSON.stringify({id:i,method:m,params:p}))});
bws.addEventListener('message',ev=>{const m=JSON.parse(ev.data);if(m.id&&bp.has(m.id)){const{res,rej}=bp.get(m.id);bp.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result)}});
const created=await bsend('Target.createTarget',{url:'about:blank'});
await sleep(600);
const list=await getJson('/json/list');
const page=list.find(t=>t.id===created.targetId);
const ws=new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r=>ws.addEventListener('open',r));
let id=0;const p=new Map();
const send=(m,pa={})=>new Promise((res,rej)=>{const i=++id;p.set(i,{res,rej});ws.send(JSON.stringify({id:i,method:m,params:pa}))});
ws.addEventListener('message',ev=>{const m=JSON.parse(ev.data);if(m.id&&p.has(m.id)){const{res,rej}=p.get(m.id);p.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result)}});
await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride',{width:1680,height:1100,deviceScaleFactor:1,mobile:false});
await send('Page.navigate',{url:'http://127.0.0.1:8600/#portal'});
await sleep(6500);
const shot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true});
await fs.writeFile('D:/work/天穹谋断/破甲/_shot/portal-home.png', Buffer.from(shot.data,'base64'));
console.log('saved home');
await send('Page.navigate',{url:'http://127.0.0.1:8600/#reports'});
await sleep(5000);
const shot2=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true});
await fs.writeFile('D:/work/天穹谋断/破甲/_shot/reports.png', Buffer.from(shot2.data,'base64'));
console.log('saved reports');
process.exit(0);