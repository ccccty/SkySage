import { api, sleep } from './api2.mjs';
import fs from 'node:fs/promises';
const OUT='D:/work/天穹谋断/破甲/data/mts';
await fs.mkdir(OUT,{recursive:true});
const P='/server-api/api/search/mts/api/';
const eps=[
 ['events',{east:180,north:90,south:-90,west:-180}],
 ['aircraft',{east:180,north:90,south:-90,west:-180}],
 ['fleet',null],['vip',null],['pizza',null],
 ['bases',null],['cables',null],['cable-landings',null],['pipelines',null],['power-plants',null],['mines',null],
 ['live/source',null],['sitdeck/cookie',null],['warzone/stats',null],
 ['wm/index',null],['wm/countries-info',null],
 ['wargame',null],['ai/consensus',null],['force/comparison',null],
 ['ir/warstats',null],['ir/leader',null],['ir/operations',null],['ir/assets',null],['ir/timeline-event',null],
 ['carriers/list',null],['carriers/track',null],['fleet/track',null],['aircraft/trace',null],
 ['aircraft/search',{key:'F-35'}],['fleet/search',{key:'carrier'}],
 ['hct/countries',null],['cctv',null],['satellite/sentinel',null],
];
const report=[];
for(const [ep,params] of eps){
  const name=ep.replace(/\//g,'_');
  try{
    const r=await api(P+ep,{method:'GET',params});
    const ok=r.success===true||r.code==='';
    const size=JSON.stringify(r).length;
    report.push({ep,ok,code:r.code,msg:r.msg,size});
    if(ok){ await fs.writeFile(OUT+'/'+name+'.json', JSON.stringify(r,null,1),'utf8'); }
    console.log((ok?'OK  ':'FAIL')+' '+ep+' code='+(r.code||'')+' size='+size+' '+(r.msg||''));
  }catch(e){ console.log('ERR '+ep+' '+e.message); report.push({ep,err:e.message}); }
  await sleep(500);
}
await fs.writeFile(OUT+'/_mts_report.json',JSON.stringify(report,null,1),'utf8');
console.log('DONE', report.filter(x=>x.ok).length, '/', eps.length);