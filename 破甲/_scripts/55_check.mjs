import { api, sleep } from './api2.mjs';
const t0=Date.now();
try{ const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:{key:'导弹',participle:true,searchColumn:'',page:1,size:10,requestTimeStamp:Date.now()}});
  console.log('OK', r.code, (r.object&&r.object.data&&r.object.data.length), 'ms', Date.now()-t0);
}catch(e){ console.log('ERR', e.message, e.name, 'ms', Date.now()-t0); }
const t1=Date.now();
try{ const d=await api('/server-api/api/search/rest/qb-search/intelligence/detail',{params:{secretName:'NvDtkp6uZi0xGZfGbAWHYYmKSRe02aOToWEiygeyFbo2xStzOFX8c4QarlA09uMRVABNkU3R1MN2mvvi1XCV_Q==',type:'C01'}});
  console.log('DETAIL', d.code, !!d.object, 'ms', Date.now()-t1);
}catch(e){ console.log('DETAIL ERR', e.message, 'ms', Date.now()-t1); }