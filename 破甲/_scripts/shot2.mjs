import { spawn } from 'node:child_process';
import fs from 'node:fs/promises';
import http from 'node:http';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const PORT=9334;
function getJson(p){return new Promise((res,rej)=>{http.get({host:'127.0.0.1',port:PORT,path:p},r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>{try{res(JSON.parse(d))}catch(e){rej(new Error(d.slice(0,200)))}})}).on('error',rej)})}
const ver=await getJson('/json/version');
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
async function cap(url,name,wait=5000){
  await send('Page.navigate',{url});
  await sleep(wait);
  const s=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true});
  await fs.writeFile('D:/work/天穹谋断/破甲/_shot/'+name+'.png', Buffer.from(s.data,'base64'));
  console.log('saved',name);
}
const intel=await (await fetch('http://127.0.0.1:8600/api/v1/portal/intelligence?project_id=prj_default&limit=1')).json();
const intelId=intel.items[0].id;
const reps=await (await fetch('http://127.0.0.1:8600/api/v1/portal/reports?project_id=prj_default&kind=proposal&limit=1')).json();
const repId=reps.items[0].manuscript_id;
await cap('http://127.0.0.1:8600/#intelligence-search','search');
await cap('http://127.0.0.1:8600/#intel-detail?id='+encodeURIComponent(intelId)+'&project=prj_default','intel-detail');
await cap('http://127.0.0.1:8600/#report-detail?id='+encodeURIComponent(repId)+'&project=prj_default','report-detail');
process.exit(0);