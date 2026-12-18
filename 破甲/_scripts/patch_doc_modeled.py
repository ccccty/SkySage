# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\docs\武器型号库扩充_20261124.md'
s = io.open(p, encoding='utf-8').read()
add = '''
### 有三维模型的检索（2026-11-24 追加）

- 表加 `model_key` 列，按名称关键词回填：13 个型号有模型（10 个唯一模型，S-300/S-400 共用、T-90/T-90M 共用、Iskander/匕首导弹共用）
- `GET /api/v1/weapons?has_model=1` 过滤，`facets.modeled` 返回计数
- 列表页类型行新增「有三维模型 13」筛选 chip，与类型/类别/国别可叠加
- 有模型的卡片右上角显示「三维」徽标
- 详情页 `model_key` 优先取列值，回退到名称匹配

- 关键词映射已收窄：`匕首` → `匕首导弹`（避免「匕首近迫武器系统」这类误配）

'''
anchor = '## 二、采集口径'
if anchor in s and '有三维模型的检索' not in s:
    s = s.replace(anchor, add + anchor)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('doc updated')
else:
    print('skip', '有三维模型的检索' in s)