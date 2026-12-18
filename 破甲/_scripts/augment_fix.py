# -*- coding: utf-8 -*-
"""定点补强：给指定篇目补足具体型号/机构点名，只允许使用给定事实。"""
import json, os, re, sys
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
sys.stdout.reconfigure(encoding='utf-8')
from gen_research import call, clean, lint, write_md, zh_len  # noqa: E402

FACTS = {
    18: '俄罗斯3M22“锆石”是现役吸气式（超燃冲压）高超声速反舰导弹，公开说法为最大速度约Ma 8、射程约1000公里，2020年前后开始上舰试装；'
        '美国国防部2026财年为高超声速助推滑翔与相关吸气式技术列了39亿美元预算；HRBCC混合火箭基组合循环方案见公开文献研究。',
    25: '美国地基中段防御（GMD）由导弹防御局（MDA）主管，拦截弹为GBI，配外大气层杀伤飞行器EKV；'
        '末段拦截主力为THAAD与PAC-3 MSE，前者由洛马生产；2026年公开评估称美国战区反导拦截弹库存远低于高强度冲突需求。',
    38: '俄罗斯“天竺葵-2”（Geran-2）为 Shahed-136 的本地化版本，单价约2万至5万美元；'
        '“柳叶刀”（Lancet）系列巡飞弹由卡拉什尼科夫集团旗下的ZALA生产，单价约3.5万美元量级；'
        '乌克兰方面用FPV穿越机与拦截无人机应对，单架成本数百至数千美元。',
}
PROMPT = '''这是平台的一篇专题研判正文，需要补强具体的型号与机构点名。可用的确定事实如下：
{facts}

要求：
1 把这些具体型号与机构自然织进现有段落，不要另起一段堆事实，不要改动原有结论与已有数字。
2 补强后仍然点名至少两个具体型号或项目、一个具体机构、一个具体数字。
3 保持 1500 字以上，段落衔接仍然是研判口吻，不用套话、不用破折号、不用加粗。
4 只输出修改后的正文，不要说明。

正文：
{body}'''

DRAFTS = os.path.join(ROOT, '破甲', '_data', 'drafts.json')
BRIEFS = os.path.join(ROOT, '破甲', '_data', 'briefs.json')
briefs = {b['seq']: b for b in json.load(open(BRIEFS, encoding='utf-8'))}
by_seq = {d['seq']: d for d in json.load(open(DRAFTS, encoding='utf-8'))}
for seq in [int(x) for x in sys.argv[1].split(',')]:
    d = by_seq[seq]
    body, _ = call([{'role': 'user', 'content': PROMPT.format(facts=FACTS[seq], body=d['body'])}])
    body = clean(body)
    d['body'] = body
    d['chars'] = zh_len(body)
    d['issues'] = lint(body)
    d['path'] = write_md(briefs[seq], body)
    print('%02d %-24s %4d字 issues=%s' % (seq, d['title'], d['chars'], d['issues']))
json.dump([by_seq[k] for k in sorted(by_seq)], open(DRAFTS, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
