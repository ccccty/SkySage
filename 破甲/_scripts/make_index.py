# -*- coding: utf-8 -*-
import json, os, re, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\work\天穹谋断'
drafts = json.load(open(os.path.join(ROOT, '破甲', '_data', 'drafts.json'), encoding='utf-8'))
CATS = ['武器型号', '关键技术', '地缘冲突']
lines = ['# 专题研判目录（40 篇自研）', '',
         '全部稿件由平台 DeepSeek 依据情报库、文献库与型号库素材生成，正文入库后挂 portal_report_editions 上架。', '']
total = 0
for cat in CATS:
    rows = [d for d in drafts if d['cat'] == cat]
    lines.append('## %s（%d 篇）' % (cat, len(rows)))
    lines.append('')
    lines.append('| 序号 | 标题 | topic | 字数 |')
    lines.append('| --- | --- | --- | --- |')
    for d in rows:
        total += d['chars']
        lines.append('| %02d | %s | %s | %d |' % (d['catno'], d['title'], d['topic'], d['chars']))
    lines.append('')
count = len(drafts)
lines.append('合计 %d 篇，正文 %d 字，篇均 %d 字。' % (count, total, total // count))
open(os.path.join(ROOT, '破甲', '研判', '_index.md'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
print('index written', total, total // count)

# 样章
for seq in (1, 31):
    d = [x for x in drafts if x['seq'] == seq][0]
    print('=' * 30)
    print(d['title'], '|', d['cat'], '|', d['topic'], '|', d['chars'], '字')
    print(re.sub(r'\s+', ' ', d['body'])[:220])
