import http from 'node:http';
const PORT=9334;
function getJson(p){return new Promise((res,rej)=>{http.get({host:'127.0.0.1',port:PORT,path:p},r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>{try{res(JSON.parse(d))}catch(e){rej(new Error(d.slice(0,200)))}})}).on('error',rej)})}
const list=await getJson('/json/list');
const page=list.find(t=>t.url.includes('8600'))||list.find(t=>t.type==='page');
const ws=new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r=>ws.addEventListener('open',r));
let id=0;const p=new Map();
const send=(m,pa={})=>new Promise((res,rej)=>{const i=++id;p.set(i,{res,rej});ws.send(JSON.stringify({id:i,method:m,params:pa}))});
ws.addEventListener('message',ev=>{const m=JSON.parse(ev.data);if(m.id&&p.has(m.id)){const{res,rej}=p.get(m.id);p.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result)}});
await send('Runtime.enable');
const res=await send('Runtime.evaluate',{expression:"(function(){\n  const el = document.querySelector('.portal-page-title') || document.querySelector('h1');\n  if (!el) return 'none';\n  const s = getComputedStyle(el);\n  const h = document.querySelector('.portal-page-title h1');\n  const hs = h ? getComputedStyle(h) : null;\n  return JSON.stringify({\n    el: el.className,\n    border: s.border, outline: s.outline, outlineColor: s.outlineColor, outlineWidth: s.outlineWidth, outlineStyle: s.outlineStyle,\n    boxShadow: s.boxShadow, background: s.backgroundColor,\n    h1: h ? {outline: hs.outline, outlineColor: hs.outlineColor, border: hs.border} : null\n  });\n})()",returnByValue:true});
console.log(res.result && res.result.value);
process.exit(0);