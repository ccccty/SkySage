
import http from 'node:http';
import fs from 'node:fs/promises';
import crypto from 'node:crypto';
const PORT=9333;
const OUT='D:/work/天穹谋断/破甲';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function getJson(path){return new Promise((res,rej)=>{http.get({host:'127.0.0.1',port:PORT,path},r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>{try{res(JSON.parse(d))}catch(e){rej(new Error(d.slice(0,200)))}})}).on('error',rej)})}
const list=await getJson('/json/list');
const page=list.find(t=>t.url.includes('i.utenet.cn'))||list.find(t=>t.type==='page');
if(!page) throw new Error('no page');
const ws=new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r=>ws.addEventListener('open',r));
let id=0; const pend=new Map();
function send(m,p={}){return new Promise((res,rej)=>{const i=++id;pend.set(i,{res,rej});ws.send(JSON.stringify({id:i,method:m,params:p}))})}
const reqMap=new Map();    // requestId -> {method,url,headers,postData}
const respMap=new Map();   // requestId -> {url,status,mime}
const log=[];              // all server-api requests
const savedSet=new Set();
await fs.mkdir(OUT+'/api/bodies',{recursive:true});
let routeTag='init';
ws.addEventListener('message',async ev=>{
  const m=JSON.parse(ev.data);
  if(m.id&&pend.has(m.id)){const{res,rej}=pend.get(m.id);pend.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result);return}
  const p=m.params||{};
  if(m.method==='Network.requestWillBeSent'){
    const r=p.request;
    if(r.url.includes('/server-api/')){
      const rec={route:routeTag,ts:Date.now(),reqId:p.requestId,method:r.method,url:r.url,requestIdH:r.headers.requestId,sign:r.headers.sign,postData:r.postData,cookie:'(browser)'};
      reqMap.set(p.requestId,rec); log.push(rec);
    }
  } else if(m.method==='Network.responseReceived'){
    const r=p.response;
    if(r.url.includes('/server-api/')) respMap.set(p.requestId,{url:r.url,status:r.status,mime:r.mimeType});
  } else if(m.method==='Network.loadingFinished'){
    const info=respMap.get(p.requestId); const rec=reqMap.get(p.requestId);
    if(info&&rec&&info.mime.includes('json')&&info.status===200){
      try{
        const b=await send('Network.getResponseBody',{requestId:p.requestId});
        const txt=b.base64Encoded?Buffer.from(b.body,'base64').toString('utf8'):b.body;
        const h=crypto.createHash('md5').update(rec.url+((rec.postData)||'')).digest('hex').slice(0,8);
        const name=routeTag+'__'+rec.url.replace(/^https?:\/\/[^/]+/,'').replace(/[^A-Za-z0-9]+/g,'_').slice(0,90)+'__'+h+'.json';
        if(!savedSet.has(name)){savedSet.add(name);await fs.writeFile(OUT+'/api/bodies/'+name,txt,'utf8');}
      }catch(e){}
    }
  }
});
await send('Network.enable',{maxTotalBufferSize:400*1024*1024,maxResourceBufferSize:200*1024*1024});
await send('Page.enable');await send('Runtime.enable');

const routes=[
 ['home','/'],
 ['situation','/page-situation'],
 ['news_C01','/intelligence-search?searchColumn=JTVCJTIyQzAxJTIyJTVE'],
 ['report_C02','/intelligence-search?searchColumn=JTVCJTIyQzAyJTIyJTVE'],
 ['law_C03','/intelligence-search?searchColumn=JTVCJTIyQzAzJTIyJTVE'],
 ['image_C04','/intelligence-search?searchColumn=JTVCJTIyQzA0JTIyJTVE'],
 ['paper_C08','/intelligence-search?searchColumn=JTVCJTIyQzA4JTIyJTVE'],
 ['thinktank','/think-tanks'],
 ['tt_E01','/think-tanks?thinkTanksCode=E01'],
 ['tt_E02','/think-tanks?thinkTanksCode=E02'],
 ['tt_E03','/think-tanks?thinkTanksCode=E03'],
 ['topic','/topic'],
 ['sources','/source-list'],
 ['track','/flight-track-separate'],
 ['fleetusa','/usa/fleet-tracker'],
 ['trace','/trace-replay'],
 ['about','/about'],
];
for(const [tag,path] of routes){
  routeTag=tag;
  try{ await send('Page.navigate',{url:'https://i.utenet.cn'+path}); }catch(e){ console.log('NAV FAIL',tag,e.message); }
  await sleep(12000);
  console.log('DONE',tag,'total reqs so far',log.length,'bodies',savedSet.size);
}
await fs.writeFile(OUT+'/api/_tour_requests.json',JSON.stringify(log,null,1),'utf8');
console.log('TOTAL REQUESTS',log.length,'BODIES',savedSet.size);
const uniq=[...new Set(log.map(r=>r.method+' '+r.url.replace(/\?.*$/,'')))];
console.log('UNIQUE ENDPOINTS',uniq.length);
console.log(uniq.join('\n'));
process.exit(0);
