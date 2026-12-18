import http from 'node:http';
const PORT=9334;
function getJson(p){return new Promise((res,rej)=>{http.get({host:'127.0.0.1',port:PORT,path:p},r=>{let d='';r.on('data',c=>d+=c);r.on('end',()=>{try{res(JSON.parse(d))}catch(e){rej(new Error(d.slice(0,200)))}})}).on('error',rej)})}
const list=await getJson('/json/list');
const page=list.find(t=>t.url.includes('i.utenet.cn'))||list.find(t=>t.type==='page');
const ws=new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r=>ws.addEventListener('open',r));
let id=0;const p=new Map();
const send=(m,pa={})=>new Promise((res,rej)=>{const i=++id;p.set(i,{res,rej});ws.send(JSON.stringify({id:i,method:m,params:pa}))});
ws.addEventListener('message',ev=>{const m=JSON.parse(ev.data);if(m.id&&p.has(m.id)){const{res,rej}=p.get(m.id);p.delete(m.id);m.error?rej(new Error(JSON.stringify(m.error))):res(m.result)}});
await send('Runtime.enable');
const expr = "(function(){\n  const pick = (sel) => {\n    const el = document.querySelector(sel);\n    if (!el) return null;\n    const s = getComputedStyle(el);\n    return {sel: sel, bg: s.backgroundColor, color: s.color, border: s.borderColor, size: s.fontSize, weight: s.fontWeight, font: s.fontFamily.slice(0,40)};\n  };\n  const sels = ['header','.header','.nav','nav','h2','h3','a','button','main','section','.card','footer'];\n  const out = [];\n  for (const s of sels) { const v = pick(s); if (v) out.push(v); }\n  const rootVars = {};\n  const rs = getComputedStyle(document.documentElement);\n  for (const name of ['--color-primary','--color-primary-hover','--bg-color','--text-color']) { const v = rs.getPropertyValue(name); if (v) rootVars[name] = v; }\n  return JSON.stringify({nodes: out, vars: rootVars});\n})()";
const res=await send('Runtime.evaluate',{expression:expr,returnByValue:true});
console.log(res.result && res.result.value);
process.exit(0);