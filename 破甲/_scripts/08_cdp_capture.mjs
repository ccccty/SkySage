
import { spawn } from 'node:child_process';
import fs from 'node:fs/promises';
import http from 'node:http';

const CHROME='C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const PROFILE='D:\\work\\天穹谋断\\破甲\\_chrome';
const OUT='D:/work/天穹谋断/破甲';
const PORT=9333;

function getJson(path){return new Promise((res,rej)=>{http.get({host:'127.0.0.1',port:PORT,path},r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>{try{res(JSON.parse(d))}catch(e){rej(e)}})}).on('error',rej)})}

async function ensureChrome(){
  try { return await getJson('/json/version'); } catch {}
  const env={...process.env}; delete env.ELECTRON_RUN_AS_NODE;
  const p=spawn(CHROME,[
    '--headless=new','--remote-debugging-port='+PORT,'--user-data-dir='+PROFILE,
    '--no-first-run','--no-default-browser-check','--disable-gpu','--window-size=1600,1000',
    'about:blank'
  ],{detached:true,stdio:'ignore',env});
  p.unref();
  for(let i=0;i<60;i++){ await new Promise(r=>setTimeout(r,500)); try{ return await getJson('/json/version'); }catch{} }
  throw new Error('chrome not up');
}

const ver=await ensureChrome();
console.log('CHROME', ver.Browser);

const tgt=await getJson('/json/new?https://i.utenet.cn/');
console.log('TARGET', tgt.id, tgt.url);

const ws=new WebSocket(tgt.webSocketDebuggerUrl);
let id=0; const pend=new Map();
function send(method,params={}){ return new Promise((res,rej)=>{ const i=++id; pend.set(i,{res,rej}); ws.send(JSON.stringify({id:i,method,params})); }); }
const reqs=[]; const resps=[];
ws.addEventListener('message',async ev=>{
  const m=JSON.parse(ev.data);
  if(m.id&&pend.has(m.id)){ const {res,rej}=pend.get(m.id); pend.delete(m.id); m.error?rej(new Error(JSON.stringify(m.error))):res(m.result); return; }
  if(m.method==='Network.requestWillBeSent'){
    const r=m.params.request;
    if(r.url.includes('/server-api/')||r.url.includes('/api/')) reqs.push({t:Date.now(),reqId:m.params.requestId,method:r.method,url:r.url,headers:r.headers,postData:r.postData});
  }
  if(m.method==='Network.responseReceived'){
    const r=m.params.response;
    if((r.url.includes('/server-api/')||r.url.includes('/api/'))&&r.mimeType.includes('json')) resps.push({reqId:m.params.requestId,url:r.url,status:r.status});
  }
});
await new Promise(r=>ws.addEventListener('open',r));
await send('Network.enable',{maxTotalBufferSize:200*1024*1024,maxResourceBufferSize:100*1024*1024});
await send('Page.enable');
await send('Runtime.enable');
await new Promise(r=>setTimeout(r,25000));

// dump captured requests
await fs.writeFile(OUT+'/api/_captured_requests.json', JSON.stringify(reqs,null,1),'utf8');
console.log('REQUESTS', reqs.length);
for(const q of reqs.slice(0,12)) console.log(q.method, q.url.slice(0,160), '| rid=', q.headers.requestId, '| sign=', (q.headers.sign||'').slice(0,60), '| body=', (q.postData||'').slice(0,120));

// fetch bodies
let saved=0;
for(const rp of resps){
  try{
    const b=await send('Network.getResponseBody',{requestId:rp.reqId});
    const txt=b.base64Encoded? Buffer.from(b.body,'base64').toString('utf8'): b.body;
    const safe=rp.url.replace(/^https?:\/\/[^/]+/,'').replace(/[^A-Za-z0-9]+/g,'_').slice(0,120);
    await fs.writeFile(OUT+'/api/'+safe+'.json', txt, 'utf8');
    saved++;
  }catch(e){}
}
console.log('SAVED_BODIES', saved, 'of', resps.length);
process.exit(0);
