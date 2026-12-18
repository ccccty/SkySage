
const BASE='https://i.utenet.cn';
const UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const H0={'User-Agent':UA,'Accept':'application/json, text/plain, */*','Origin':BASE,'Referer':BASE+'/','Accept-Language':'zh-CN,zh;q=0.9'};
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let JWT='';
async function login(){
  const r=await fetch(BASE+'/server-api/api/auth/jwt/token',{method:'POST',headers:{...H0,'Content-Type':'application/json'},body:JSON.stringify({username:'guest',password:'ZIXHTWITg+Jfsu6qfezwkw=='})});
  const j=await r.json();
  console.log('LOGIN',r.status,JSON.stringify(j).slice(0,200));
  return j.data;
}
JWT=await login();
async function call(path,{method='GET',params=null,data=null,cookie=true,auth=true}={}){
  const h={...H0};
  if(cookie) h['Cookie']='Authorization='+JWT+'; loginType=0';
  if(auth) h['Authorization']=JWT;
  let url=BASE+path;
  if(params){const u=new URLSearchParams();Object.keys(params).sort().forEach(k=>{if(params[k]!=null)u.append(k,params[k])});url+='?'+u.toString();}
  let body=null;
  if(data!==null){h['Content-Type']='application/json';body=JSON.stringify(data);}
  const r=await fetch(url,{method,headers:h,body});
  const txt=await r.text();
  return {status:r.status,txt};
}
const tests=[
 ['GET','/server-api/api/search/mts/api/wm/index',null,null],
 ['GET','/server-api/api/search/mts/api/ir/warstats',null,null],
 ['GET','/server-api/api/search/mts/api/aircraft',null,null],
 ['POST','/server-api/api/search/intelligence/query',null,{}],
 ['POST','/server-api/api/search/intelligence/recommend',null,{}],
];
for(const [m,p,pa,d] of tests){
  const r=await call(p,{method:m,params:pa,data:d});
  console.log('==',m,p,'->',r.status,r.txt.length,'|',r.txt.slice(0,220).replace(/\s+/g,' '));
  await sleep(400);
}
