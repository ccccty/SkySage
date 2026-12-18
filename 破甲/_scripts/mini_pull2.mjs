import { api, sleep } from './api2.mjs';
import fs from 'node:fs/promises';
const OUT='D:/work/天穹谋断/data/intel';
const keys=['加沙地带','红海航运','胡塞武装','台海局势','无人艇','星链终端','边境冲突','电子对抗','兵棋推演','战备警巡'];
let batch=[]; let ok=0;
for(const key of keys){
  try{
    const r=await api('/server-api/api/search/intelligence/query',{method:'POST',data:{key,participle:true,searchColumn:'',page:1,size:10,requestTimeStamp:Date.now()}});
    const d=(r.object&&r.object.data)||[];
    for(const it of d) if(it.articleId) batch.push({...it,_sliceKey:key,_sliceCol:''});
    ok++;
  }catch(e){ console.log('ERR',key,e.message); }
  await sleep(700);
}
await fs.appendFile(OUT+'/_mini.jsonl', batch.map(o=>JSON.stringify(o)).join('\n')+'\n','utf8');
console.log('MINI2 ok',ok,'/',keys.length,'items',batch.length);