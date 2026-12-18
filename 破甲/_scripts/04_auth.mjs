
import fs from 'node:fs/promises';
const t = await fs.readFile('D:/work/天穹谋断/参考站点/天网-实时防务情报_files/index-D42utQh4.js.下载','utf8');
function ctx(kw, before=500, after=900, max=6){
  const out=[]; let i=-1, n=0;
  while((i=t.indexOf(kw,i+1))!==-1 && n<max){ out.push('### '+kw+' @'+i+'\n'+t.slice(Math.max(0,i-before),i+after).replace(/\s+/g,' ')); n++; }
  return out.join('\n\n');
}
const kws=['interceptors.request','Authorization','"x-token"','x-token','X-Token','signature','sign=','nonce','siteToken','access_token','token:','getToken','setToken'];
for(const k of kws){ const c=ctx(k); if(c) console.log('\n========== '+k+' ==========\n'+c); }
