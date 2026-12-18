import fs from 'node:fs';
const p = 'D:/work/天穹谋断/apps/web/src/portal-yuanting.css';
fs.appendFileSync(p, "\n/* —— 态势卡复用态势底图 —— */\n.portal-globe-inline {\n  background-color: #081226;\n  background-image: linear-gradient(180deg, rgba(6, 14, 34, .1) 0%, rgba(6, 14, 34, .62) 62%, rgba(6, 14, 34, .9) 100%), url('/hero/tech-grid.webp');\n  background-size: cover, 240%;\n  background-position: center, 74% 38%;\n  background-repeat: no-repeat;\n}\n", 'utf8');
console.log('ok', fs.statSync(p).size);