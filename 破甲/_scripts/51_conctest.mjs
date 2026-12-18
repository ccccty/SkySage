import { api, sleep } from './api2.mjs';
async function w(n){
  for(let i=0;i<6;i++){
    try{ const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:{key:'导弹'+n,participle:true,searchColumn:'',page:1,size:10,requestTimeStamp:Date.now()}}); console.log('w'+n,i,'OK',(r.object&&r.object.data&&r.object.data.length)); }
    catch(e){ console.log('w'+n,i,'ERR',e.message,'|cause',e.cause&&(e.cause.code||e.cause.message)); console.log((e.stack||'').split('\n').slice(0,5).join(' / ')); }
    await sleep(300);
  }
}
await Promise.all([w(1),w(2)]);