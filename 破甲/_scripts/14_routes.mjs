
import fs from 'node:fs/promises';
const d='D:/work/天穹谋断/破甲/';
const m=JSON.parse(await fs.readFile(d+'api/_server_api_api_auth_jwt_app_menus.json','utf8'));
const lines=[];
function walk(arr,depth){
  for(const x of arr||[]){
    lines.push('  '.repeat(depth)+'- '+(x.name||'')+'  flag='+(x.flag||'')+'  id='+x.id+'  res='+JSON.stringify(x.resources||[])+(x.hidden?'  [hidden]':''));
    if(x.children&&x.children.length) walk(x.children,depth+1);
  }
}
walk(m.object,0);
await fs.writeFile(d+'api/_menus_tree.txt', lines.join('\n'),'utf8');
console.log('MENU LINES',lines.length);
console.log(lines.join('\n'));
// extract router paths from bundle
const t=await fs.readFile('D:/work/天穹谋断/参考站点/天网-实时防务情报_files/index-D42utQh4.js.下载','utf8');
const paths=[...new Set([...t.matchAll(/path:"(\/[a-zA-Z0-9_\-\/:]*)"[\s\S]{0,120}?component:/g)].map(x=>x[1]))];
console.log('\nROUTER PATHS',paths.length);
console.log(paths.join('\n'));
