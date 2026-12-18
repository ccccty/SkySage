
import fs from 'node:fs/promises';
const D='D:/work/天穹谋断/破甲/api/decoded/';
const files=await fs.readdir(D);
console.log('FILES',files.length);
// search tree
const st=JSON.parse(await fs.readFile(D+'news_C01___server_api_api_search_intelligence_get_search_tree.json','utf8'));
const lines=[];
function walk(n,depth){ for(const x of n||[]){ lines.push('  '.repeat(depth)+x.name+' #'+x.id+' userTag='+x.isUserTag); if(x.children&&x.children.length) walk(x.children,depth+1);} }
walk(st.object.children,0);
await fs.writeFile('D:/work/天穹谋断/破甲/api/_search_tree.txt',lines.join('\n'),'utf8');
console.log('TREE LINES',lines.length);
console.log(lines.slice(0,80).join('\n'));
