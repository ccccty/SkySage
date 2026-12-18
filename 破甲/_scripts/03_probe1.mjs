
const BASE='https://i.utenet.cn';
const H={
 'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
 'Accept':'application/json, text/plain, */*',
 'Accept-Language':'zh-CN,zh;q=0.9',
 'Origin':BASE, 'Referer':BASE+'/',
};
const eps=[
 '/server-api/api/search/intelligence/query',
 '/server-api/api/search/rest/qb-search/intelligence/detail',
 '/server-api/api/analysis/rest/qb-search/column/detail',
 '/server-api/api/search/thinktank/query',
 '/server-api/api/search/mts/api/wm/index',
 '/server-api/api/search/mts/api/wm/countries-info',
 '/server-api/api/search/mts/api/ir/warstats',
 '/server-api/api/search/mts/api/events',
 '/server-api/api/search/mts/api/aircraft',
 '/server-api/api/search/mts/api/bases',
];
const sleep=(ms)=>new Promise(r=>setTimeout(r,ms));
for(const ep of eps){
  for(const [method,body] of [['GET',null],['POST','{}']]){
    try{
      const r=await fetch(BASE+ep,{method,headers:{...H,...(body?{'Content-Type':'application/json'}:{})},body:body||undefined});
      const txt=await r.text();
      console.log('==',method,ep,'->',r.status,r.headers.get('content-type'),txt.length);
      console.log(txt.slice(0,400).replace(/\s+/g,' '));
    }catch(e){console.log('==',method,ep,'ERR',e.message);}
    await sleep(400);
  }
}
