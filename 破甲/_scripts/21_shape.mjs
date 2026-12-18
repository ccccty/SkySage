
import fs from 'node:fs/promises';
const D='D:/work/天穹谋断/破甲/api/decoded/';
function shape(v,depth=0,path='',out=[],maxArr=2){
  if(depth>3) return out;
  if(Array.isArray(v)){
    out.push(path+' : array['+v.length+']');
    if(v.length) shape(v[0],depth+1,path+'[0]',out,maxArr);
  } else if(v&&typeof v==='object'){
    const ks=Object.keys(v);
    out.push(path+' : { '+ks.join(', ')+' }');
    for(const k of ks.slice(0,12)) shape(v[k],depth+1,path+'.'+k,out,maxArr);
  } else {
    out.push(path+' : '+typeof v+' = '+String(v).slice(0,60));
  }
  return out;
}
const files=(await fs.readdir(D)).filter(f=>f.startsWith('situation'));
for(const f of files){
  if(f.includes('wm_countries_info')&&f.length>0){
    const j=JSON.parse(await fs.readFile(D+f,'utf8'));
    console.log('##### '+f+' ('+(JSON.stringify(j).length)+' bytes)');
    console.log(shape(j.object,'',(k=>k)('root')).slice(0,60).join('\n'));
    break;
  }
}
for(const f of files.filter(x=>x.includes('mts_api_events')||x.includes('mts_api_aircraft')||x.includes('warzone')||x.includes('sitdeck'))){
  const j=JSON.parse(await fs.readFile(D+f,'utf8'));
  console.log('\n##### '+f);
  console.log(shape(j.object,'','root').slice(0,40).join('\n'));
}
