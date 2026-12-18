import fs from 'node:fs';
const p = 'D:/work/天穹谋断/apps/web/src/portal-dark.css';
fs.appendFileSync(p, "\n/* —— 收口微调 —— */\n.portal-region-bars { flex: 1; align-content: start; }\n.portal-situation-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 10px 12px; border-top: 1px solid var(--portal-line); color: var(--portal-muted); font-size: 12px; }\n.portal-situation-foot a { display: inline-flex; align-items: center; gap: 5px; color: var(--portal-accent); }\n.portal-report-card { display: flex; flex-direction: column; gap: 7px; }\n.portal-report-card h3 { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; min-height: 2.9em; }\n.portal-report-card p { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; min-height: 4.8em; }\n.portal-report-card small { margin-top: auto; }\n.portal-page-title h1 { font-size: clamp(24px, 3vw, 34px); letter-spacing: .1em; }\n.portal-page-title { border-bottom: 1px solid var(--portal-line); padding-bottom: 12px; margin-bottom: 16px; }\n.portal-page-title p { font-size: 13px; }\n.portal-report-tabs a { letter-spacing: .06em; }\n.portal-result-icon { color: #35566b; }\n", 'utf8');
const v = 'D:/work/天穹谋断/apps/web/src/IntelPortal.vue';
let s = fs.readFileSync(v, 'utf8');
const anchor = `                <div v-if="regions.length" class="portal-region-bars" aria-label="地区分布">`;
if (s.includes(anchor)) console.log('anchor ok');
const tail = `                </div>
              </aside>`;
if (s.includes(tail)) {
  s = s.replace(tail, `                </div>
                <div class="portal-situation-foot"><span>按区域浏览情报与设施</span><a href="#global-situation">态势地图${'<'}ArrowUpRight :size="14" ${'/'}>${'<'}ArrowUpRight :size="14" ${'/'}></a></div>
              </aside>`);
  fs.writeFileSync(v, s, 'utf8');
  console.log('foot added');
} else console.log('tail not found');