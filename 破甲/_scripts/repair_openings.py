# -*- coding: utf-8 -*-
"""改写两篇与标题同句开头的首段，避免正文复述标题。"""
import json, os, sys
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8')
from gen_research import write_md, zh_len  # noqa: E402

NEW = {
    25: ('中段拦截与末段拦截的突防窗口差异，源于攻防双方在时间、能量和信息三个维度上的不对称分配。',
         '攻防双方在时间、能量和信息三个维度上的分配并不对称，中段与末段因此成为两种性质不同的作战问题。'),
    34: ('波罗的海方向的导弹部署前沿化，实质是把拦截弹、远程打击武器和传感器前推到爱沙尼亚、拉脱维亚、立陶宛三国纵深只有几百公里的空间里。',
         '把拦截弹、远程打击武器和传感器前推到爱沙尼亚、拉脱维亚、立陶宛三国纵深只有几百公里的空间里，实际压缩的是预警与决策时间。'),
}
DRAFTS = os.path.join(ROOT, '破甲', '_data', 'drafts.json')
briefs = {b['seq']: b for b in json.load(open(os.path.join(ROOT, '破甲', '_data', 'briefs.json'), encoding='utf-8'))}
by_seq = {d['seq']: d for d in json.load(open(DRAFTS, encoding='utf-8'))}
for seq, (old, new) in NEW.items():
    d = by_seq[seq]
    assert d['body'].startswith(old), d['body'][:60]
    d['body'] = new + d['body'][len(old):]
    d['chars'] = zh_len(d['body'])
    d['path'] = write_md(briefs[seq], d['body'])
    print(seq, d['chars'], d['body'][:80])
json.dump([by_seq[k] for k in sorted(by_seq)], open(DRAFTS, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
