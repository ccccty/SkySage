# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\docs\武器三维建模与研报美化_20261124.md'
s = io.open(p, encoding='utf-8').read()
old = """状态：进行中（子智能体 report-polisher 执行中）。"""
new = """完成情况（子智能体 report-polisher 交付）：

- 12 篇升级：标题全部改为带判断的短句（不超过 20 字），导语 83–109 字结论前置，二级标题 3–5 个，每节 311–583 字，原文事实与数字（857 枚、114.35 亿美元、7720 万美元、27 亿美元、12–13 公顷等）全部保留。
- 其余 28 篇只改标题（改成带判断的短句），正文一字未动；3 篇导语超 120 字的做了分段，未删字。
- 配图 23 张对应 23 处引用：公有领域 20（U.S. Navy/Army/Air Force、DARPA、NASA，17 U.S.C. §105）、CC BY-SA 2、CC BY 1。全部压到宽度 ≤1600 px、单张 <400 KB，落 破甲\研判\assets\，台账 assets\_sources.md 记录文件/篇目/画面/Commons 页/作者/许可；同批复制到 apps\web\public\research-assets\。
- 前端：manuscriptPreview.ts 的 renderer.image 原来只认 artifact://，其余整段吞掉；已扩白名单（/research-assets/、assets/、./assets/ 映射站内），外部 URL 仍拦截，新增 1 条单测（vitest 4/4 通过）。
- 摘要函数改为读到第一个 ## 为止并跳过图片行，升级稿摘要是干净的 78–109 字导语。
- 入库：research_import.py --repair 校正 40 篇、失败 0，is_current=1 共 236，专题研判 40 条，无重复 title。DB 内标题同步改名，id 与上架记录保留。
- 两处配图为同型装备示意（g07_1 波兰爱国者阵地、k11 NASA 固体助推器试车），题注如实写明；地缘冲突/06 只有 1 张（星州 THAAD 阵地无合规授权现场照片，改用驻韩美军第 35 防空炮兵旅爱国者连 IBCS 认证照片）。"""
if old in s:
    s = s.replace(old, new)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('doc updated')
else:
    print('anchor miss')
