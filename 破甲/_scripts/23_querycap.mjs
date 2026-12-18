
import http from 'node:http';
const PORT=9333;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function getJson(path){return new Promise((res,rej)=>{http.get({host:'127.0.0.1',port:PORT,path},r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>{try{res(JSON.parse(d))}catch(e){rej(new Error(d.slice(0,200)))}})}).on('error',rej)})}
const ver=await getJson('/json/version');
const bws=new WebSocket(ver.webSocketDebuggerUrl);
await new Promise(r=>bws.addEventListener('open',r));
let bid=0;const bp=new Map();
const bsend=(m,p={})=>new Promise((res,rej)=>{const i=++bid;bp.set(i,{res,rej});bws.send(JSON.stringify({id:i,method:m,params:p}))});
bws.addEventListener('message',ev=>{const m=JSON.parse(ev.data);if(m.id&&bp.has(m.id)){const{res,rej}=bp.get(m.id);bp.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result)}});
const created=await bsend('Target.createTarget',{url:'about:blank'});
await sleep(800);
const list=await getJson('/json/list');
const page=list.find(t=>t.id===created.targetId);
const ws=new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r=>ws.addEventListener('open',r));
let id=0;const p=new Map();
const send=(m,pa={})=>new Promise((res,rej)=>{const i=++id;p.set(i,{res,rej});ws.send(JSON.stringify({id:i,method:m,params:pa}))});
ws.addEventListener('message',ev=>{
  const m=JSON.parse(ev.data);
  if(m.id&&p.has(m.id)){const{res,rej}=p.get(m.id);p.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result);return}
  if(m.method==='Network.requestWillBeSent'){
    const r=m.params.request;
    if(r.url.includes('/server-api/')){
      console.log('REQ',r.method,r.url.replace('https://i.utenet.cn',''));
      if(r.postData) console.log('   BODY',r.postData.slice(0,600));
      if(r.headers.requestId) console.log('   RID',r.headers.requestId,'SIGN',r.headers.sign.slice(0,40));
    }
  }
});
await send('Network.enable');
await send('Page.enable');
await send('Page.navigate',{url:'https://i.utenet.cn/intelligence-search?searchColumn=JTVCJTIyQzAxJTIyJTVE'});
await sleep(16000);
process.exit(0);
