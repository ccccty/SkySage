(async()=>{
  const rid=crypto.randomUUID().replace(/-/g,'');
  const body=JSON.stringify({key:'',participle:true,searchColumn:'C01',page:1,size:10,requestTimeStamp:Date.now()});
  const sign=btoa(rid+body);
  const r=await fetch('/server-api/api/search/intelligence/query',{method:'POST',headers:{'Content-Type':'application/json',requestId:rid,sign},body});
  const t=await r.text();
  const r2=await fetch('/server-api/api/search/mts/api/aircraft?east=180&north=90&south=-90&west=-180',{headers:{requestId:crypto.randomUUID().replace(/-/g,''),sign:'x'}});
  const t2=await r2.text();
  return JSON.stringify({q:r.status+':'+t.slice(0,220), ac:r2.status+':'+t2.slice(0,220)});
})()