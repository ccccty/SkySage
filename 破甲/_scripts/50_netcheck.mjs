import { api, sleep } from './api2.mjs';
for(let i=0;i<5;i++){
  try{ const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:{key:'导弹',participle:true,searchColumn:'',page:1,size:10,requestTimeStamp:Date.now()}});
    console.log(i,'OK', r.code, (r.object&&r.object.data&&r.object.data.length));
  }catch(e){ console.log(i,'ERR', e.message, e.cause&&e.cause.code); }
  await sleep(1500);
}
const r=await fetch('https://i.utenet.cn/',{headers:{'User-Agent':'Mozilla/5.0'}});
console.log('root', r.status);