import fs from 'node:fs';
const p = 'D:/work/天穹谋断/apps/web/src/portal-dark.css';
fs.appendFileSync(p, "\n/* —— 详情侧栏相关条目 —— */\n.portal-reference a > span { min-width: 0; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; line-height: 1.45; }\n.portal-reference a > svg { flex: 0 0 auto; }\n", 'utf8');
console.log('css ok', fs.statSync(p).size);