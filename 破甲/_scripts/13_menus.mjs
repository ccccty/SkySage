
import fs from 'node:fs/promises';
const d='D:/work/天穹谋断/破甲/api/';
const menus=JSON.parse(await fs.readFile(d+'_server_api_api_auth_jwt_app_menus.json','utf8'));
function walk(n,depth=0,out=[]){
  if(!n) return out;
  const arr=Array.isArray(n)?n:[n];
  for(const x of arr){
    if(typeof x!=='object'||!x) continue;
    const name=x.name||x.title||x.menuName||x.label||'';
    if(name) out.push('  '.repeat(depth)+'- '+name+(x.path||x.url?(' ['+(x.path||x.url)+']'):'')+(x.id?(' #'+x.id):''));
    for(const k of ['children','menus','subMenus','routes','items']) if(x[k]) walk(x[k],depth+1,out);
  }
  return out;
}
console.log('MENUS RAW KEYS', Object.keys(menus));
const out=walk(menus.data||menus);
console.log('ITEMS',out.length);
console.log(out.join('\n').slice(0,6000));
