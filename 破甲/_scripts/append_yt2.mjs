import fs from 'node:fs';
const p = 'D:/work/天穹谋断/apps/web/src/portal-yuanting.css';
fs.appendFileSync(p, "\n/* —— 态势卡文字对比 —— */\n.portal-globe-inline { position: relative; }\n.portal-globe-inline::after { content: \"\"; position: absolute; inset: auto 0 0 0; height: 62%; background: linear-gradient(180deg, rgba(8, 18, 45, 0), rgba(8, 18, 45, .88)); pointer-events: none; }\n.portal-globe-inline .portal-globe-label { position: relative; z-index: 2; }\n.portal-globe-inline .portal-globe-label small { color: #b9cdf5; }\n", 'utf8');
console.log('ok', fs.statSync(p).size);