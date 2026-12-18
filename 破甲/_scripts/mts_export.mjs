import fs from 'node:fs/promises';
const ROOT='D:/work/天穹谋断/破甲';
const SRC=ROOT+'/data/mts';
const DST=ROOT+'/成果/态势数据';
await fs.mkdir(DST,{recursive:true});
const files=(await fs.readdir(SRC)).filter(f=>f.endsWith('.json')&&!f.startsWith('_'));
let n=0,total=0;
for(const f of files){
  const j=JSON.parse(await fs.readFile(SRC+'/'+f,'utf8'));
  const o=j.object!==undefined?j.object:j;
  const out={_dataset:f.replace(/\.json$/,''),_code:j.code||'',_msg:j.msg||'',data:o};
  const txt=JSON.stringify(out,null,1);
  await fs.writeFile(DST+'/'+f, txt,'utf8');
  total+=txt.length; n++;
}
console.log('EXPORTED',n,'files',(total/1024/1024).toFixed(2),'MB');