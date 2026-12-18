# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\docs\部件参数与渲染精致化_20261124.md'
s = io.open(p, encoding='utf-8').read()
anchor = '查看器底部新增 SPEC 条（7 项），右侧面板新增「参数记载」（型号级）与「部件参数」（部件级分组，滚动区）。'
add = anchor + '''

### 部件编号锚点（2026-11-24 追加）

- 画布上按部件顺序叠加 01–07 编号圆点，位置由部件包围盒中心经 localToWorld + project 逐帧换算，随旋转、缩放、分解位移实时跟随
- 圆点背后（投影 z>1）自动淡出并禁用点击；描边色取 parts.json 的部件配色
- 点圆点等同点模型：选中高亮该部件并在工具条显示中文名、作用说明与参数
- 工具条加「01」按钮开关编号层
- 实现要点：每个部件在加载时算一次节点局部包围盒中心存进 partCenters，每帧 node.localToWorld(center) -> project(camera) -> 写 transform，直接改 DOM 样式不进 Vue 响应式，7 个锚点开销可忽略'''
if anchor in s and '部件编号锚点' not in s:
    s = s.replace(anchor, add)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('doc updated')
else:
    print('skip', '部件编号锚点' in s)