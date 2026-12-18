import fs from 'node:fs/promises';
const t=await fs.readFile('D:/work/天穹谋断/参考站点/天网-实时防务情报_files/index-D42utQh4.js.下载','utf8');
function ctx(kw,before=400,after=600,max=2){const out=[];let i=-1,n=0;while((i=t.indexOf(kw,i+1))!==-1&&n<max){out.push('### '+kw+' @'+i+'\n'+t.slice(Math.max(0,i-before),i+after).replace(/\s+/g,' '));n++;}return out.join('\n\n')}
for(const k of ['/mts/api/pipelines','/mts/api/pizza','/mts/api/satellite/sentinel','/mts/api/carriers/track','/mts/api/fleet/track','/mts/api/aircraft/trace','military-video-query']) console.log(ctx(k));