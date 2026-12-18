import fs from 'node:fs';
const p = 'D:/work/天穹谋断/apps/web/src/portal-yuanting.css';
fs.appendFileSync(p, "\n/* —— 跳转焦点环：鼠标导航不显示，键盘可用 —— */\n.portal h1[tabindex=\"-1\"]:focus { outline: none; }\n.portal h1[tabindex=\"-1\"]:focus-visible { outline: 2px solid var(--portal-accent); outline-offset: 4px; }\n.portal-main:focus, #portal-main:focus { outline: none; }\n.portal-globe-label, .portal-globe-label strong { color: #eaf0ff; }\n.portal-globe-label small { color: #a9c0f0; }\n", 'utf8');
console.log('ok', fs.statSync(p).size);