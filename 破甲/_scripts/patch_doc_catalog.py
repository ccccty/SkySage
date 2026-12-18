# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\docs\武器型号库扩充_20261124.md'
s = io.open(p, encoding='utf-8').read()
old = s[s.find('型号库从 17 个'):s.find('## 二、采集口径')]
new = '''型号库从 17 个（纯导弹）扩到 **772 个**，覆盖四类：

| 类型 | 数量 | 说明 |
|---|---|---|
| 导弹 | 293 | 防空、反舰、弹道、巡航、空空、反坦克、地地、反导拦截、潜射 |
| 飞机 | 240 | 战斗机、轰炸机、攻击机、运输机、无人机、直升机、预警机 |
| 舰船 | 136 | 驱逐舰、航母、护卫舰、潜艇、两栖舰、轻型护卫舰、核潜艇 |
| 坦克 | 103 | 主战坦克、轻型坦克、步兵战车、自行火炮、装甲输送车 |

信源分布：high 26（CSIS Missile Threat 15 + GlobalSecurity 2 + 手工核定 6 + 早期条目 3） / medium 735（Wikipedia） / 空 11（待治理回填）。

国别分面：美国 180、苏联 68、俄罗斯 58、中国 46、日本 44、英国 38、德国 38、法国 34、印度 16、中国台湾 15、以色列 12、加拿大 10、伊朗 10。

两类写入：catalog_scraper（465 条，摘要 40–70 字达标、字段完整率 100%）与一次快速 Wikipedia 拉取（307 条，摘要与字段存在已知问题，正在治理）。

'''
if old:
    s = s.replace(old, new)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('doc numbers updated')
else:
    print('anchor miss')