# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\docs\四项改造_20261124.md'
s = io.open(p, encoding='utf-8').read()
s = s.replace("（入库数字见下节表格）",
"""实际入库：39 篇，正文合计 77,316 字，平均 1,982 字/篇。研报中心 is_current=1 由 196 增至 235（其中专题研判 39 篇）。

分布：关键技术 12、地缘冲突 13、武器型号 14。

抽样标题：波罗的海方向的导弹部署前沿化 / 印太基地链的分散化与射程覆盖 / 核军控退潮后的导弹部署连锁 / 三叉戟 IID5 延寿与海基核威慑 / 标枪反坦克导弹的攻顶逻辑与产能链 / 飞毛腿导弹的扩散路径与实战偏差 / 南海岛礁部署的导弹射程覆盖 / 试验鉴定体系对新型号定型的牵制。

入库脚本：破甲\_scripts\research_import.py（按标题幂等，支持 --dry-run）。""")
io.open(p, 'w', encoding='utf-8').write(s)
print('doc updated')
