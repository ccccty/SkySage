# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\docs\武器型号库扩充_20261124.md'
s = io.open(p, encoding='utf-8').read()
start = s.find('型号库从 17 个')
end = s.find('## 二、采集口径')
new = '''型号库从 17 个（纯导弹）扩到 **675 个**，覆盖四类：

| 类型 | 数量 |
|---|---|
| 导弹 | 267 |
| 飞机 | 202 |
| 舰船 | 110 |
| 坦克 | 96 |

信源：high 26 / medium 649。国别：美国 148、苏联 73、中国 47、俄罗斯 44、英国 40、法国 39、日本 39、德国 35、伊朗 30、土耳其 17、印度 17、中国台湾 16、未知 15、加拿大 13。

### 数据治理（两个子智能体接力）

| 指标 | 治理前 | 治理后 |
|---|---|---|
| 总条数 | 772 | 675 |
| 摘要 40–70 字占比 | 68.6% | **100%** |
| 摘要越界 | 231 | 0 |
| 摘要为空 | 11 | 0 |
| country 空 | 120 | 7（3.3%） |
| source_level 空 | 11 | 0 |
| 概念页 | 95 | 0 |
| 重名 | 0 | 0 |

删除 95 条概念/战术/部件页（面對空飛彈、Radar lock-on、Hypersonic glide vehicle、Ballistic missile flight phases 等），原始行导出 catalog_removed.json；合并 1 组真实重复（战斧巡航导弹 → Tomahawk 战斧，保留原始行并补齐字段）。

另修正国别 3 条（Ka-20 美国→苏联、WS-51 美国→英国、天馬飛彈 中国→中国台湾）、类别错标 4 条（F-16 missile→aircraft 等），恢复治理误删的 4 个真实型号（Khordad 15、Raad、Freyja、Tabas 防空系统）。

'''
if start > 0 and end > start:
    s = s[:start] + new + s[end:]
    io.open(p, 'w', encoding='utf-8').write(s)
    print('doc rewritten')
else:
    print('anchor miss')