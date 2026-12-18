# -*- coding: utf-8 -*-
import os, shutil, math
import openpyxl
from openpyxl.styles import Font, Alignment, Border, Side

SRC = r"D:\微信\xwechat_files\wxid_gl1tn7sj1olf22_b57c\msg\file\2026-12\个人成果及交接物清单.xlsx"
OUT = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\个人成果及交接物清单_崔天一.xlsx"
shutil.copyfile(SRC, OUT)
wb = openpyxl.load_workbook(OUT)
ws = wb.active
ws.delete_rows(2, 4)
for rng in list(ws.merged_cells.ranges):
    ws.unmerge_cells(str(rng))

UNIT = "上海无线电设备研究所"
TEAM = "数据攻坚队"
rows = [
 ["天穹谋断科研情报与成果生产平台（V0.9.9）系统代码包","代码类","主导",
  "集情报门户、信源采集、情报流、资料与证据、太空态势、项目书/论文/专利写作、多模态仿真与成果中心于一体；前后端离线可运行，内置采集依赖与浏览器内核，已完成 356 项自动化测试。",
  "D:\\work\\天穹谋断；D:\\work\\天穹谋断_移植版\\发布","平台组","已完成"],
 ["天穹谋断平台使用说明与运维手册","手册/报告","主导",
  "覆盖启动停止、换机部署、模型与检索配置、数据目录、故障排查与已知边界，含 RUNBOOK、README 与便携版部署说明。",
  "D:\\work\\天穹谋断\\docs\\RUNBOOK.md；D:\\work\\天穹谋断\\README.md；D:\\work\\天穹谋断_移植版\\便携版部署说明.txt","平台组","已完成"],
 ["天玄·万卷海外语料专项（多语种采集与治理）","数据集/方案","主导",
  "承担海外语料源站拓展与多语种采集治理，牵头构建多语种、多站点采集链路与失效自适应机制，建立质量分级、去重过滤与合规校验流程；交付语料可用率与领域覆盖度显著提升，获中国航天科技体系与创新研究院感谢信。",
  "D:\\资产_产出\\攻坚队\\1204信源收集\\HT-8Y.xlsx；D:\\work\\天穹谋断\\engines\\sourcing\\config\\intel_feeds.json；D:\\work\\天穹谋断\\知识库灌库","采集组","已完成"],
 ["天穹谋断数据线索清单（V1.0）","报告/清单","独立完成",
  "汇总 15 条数据线索，覆盖防务资讯语料、太空专题、装备型号参数与文献、三维模型、多模态仿真、快速飞行器数据库、QY 知识库与平台运行数据，标明来源、分类、采集方式与提交人。",
  "D:\\资产_产出\\攻坚队\\20261215_最终验收\\提交材料_天穹谋断","数据组","已完成"],
 ["防务情报与装备知识语料库数据集验收报告（V1.4.1）","报告","独立完成",
  "验收 10 个数据集、26,711 个文件/记录、2.44 GB；按网页全采、定制采集、外部采集三线组织，完成清单比对、四性核验与问题闭环。",
  "D:\\资产_产出\\攻坚队\\20261215_最终验收\\提交材料_天穹谋断","数据组","已完成"],
 ["天穹谋断平台软件测试报告（V0.9.9）","报告","独立完成",
  "记录后端 253 项、前端 103 项共 356 项自动化测试全部通过，以及 17 个模块级场景、12 组详细用例、遗留事项与处理建议。",
  "D:\\资产_产出\\攻坚队\\20261215_最终验收\\提交材料_天穹谋断；测试记录\\pytest_result.txt、vitest_result.txt","质量组","已完成"],
 ["海外语料多语种采集链路与失效自适应机制","代码类","主导",
  "面向多语种、多站点语料的采集链路：源站可达性探测、直连订阅源与 Google News 镜像互补、代理切换、403/429 限流退避、失效源自动降级；支撑 698 条信源配置与 665 条在库信源。",
  "D:\\work\\天穹谋断\\engines\\sourcing；backend\\intel_hub.py；config\\intel_feeds.json","采集组","已完成"],
 ["防务情报语料库（实时态势与专题语料）","数据集","主导",
  "9,222 条情报版本与 63 条订阅摘要入库，覆盖实时态势、地区局势、航天、舰船、武器动态、军机、航展等板块，支持中文标题/摘要、来源追溯与正文补抓。",
  "D:\\work\\天穹谋断\\runtime\\platform.sqlite3；破甲\\成果\\情报正文；runtime\\files","情报组","已完成"],
 ["太空态势与防护专题语料及标签体系","数据集","主导",
  "2,687 条太空域语料，按 SSA/SPT/CSW/ENB/POL 五域、18 个二级、47 个三级节点打标；配套 64 个航天信源与 212 条检索查询。",
  "D:\\work\\天穹谋断\\runtime\\platform.sqlite3；scripts\\space_*.py；docs\\太空态势与防护分类表_v1.*","太空组","已完成"],
 ["太空专题研判与精选研报","报告/数据集","参与",
  "12 个固定专题（SP-T01～SP-T12），251 个研报版本、22 个主题，含正文、证据引用与精选研报合订本。",
  "D:\\work\\天穹谋断\\runtime\\platform.sqlite3；docs\\精选研报_太空态势_20261208.md","研报组","已完成"],
 ["武器装备知识库与三维模型库","数据集","参与",
  "8,289 篇公开文献、1,068 个型号、2,040 条参数、58 个部件、241 个分类节点；392 个 GLB 模型（约 934 MB）及 4 份署名清单。",
  "D:\\work\\天穹谋断\\runtime\\platform.sqlite3；data\\weapon-models；七部\\_fvdb.json","装备组","已完成"],
 ["多模态仿真数据集（空空领域三模态基线 100 帧）","数据集","参与",
  "可见光/红外/雷达三模态 100 帧、1,612 个文件、1.67 GB；含像素级标注、数据卡、配置与 SHA256，质检通过。",
  "D:\\work\\天穹谋断\\runtime\\files\\job_eb8001a04b764994\\1\\products","仿真组","已完成"],
 ["知识库灌库清单（QY 图文完整）","数据集/清单","参与",
  "21,507 篇文献的题录、正文路径、图表/图注/摘要路径清单，支撑知识库检索与测评集建设；8Y 语料持续灌库。",
  "D:\\work\\天穹谋断\\知识库灌库\\知识库调用以及灌库\\知识库调用以及灌库\\qy_ingest_list.tsv","知识库组","进行中"],
 ["天穹谋断项目汇报与演示材料","方案/报告","主导",
  "包含项目总览、信源与情报采集、情报流、仿真数据工作台、论文生成台、成果中心等页面截图、汇报网页与演示视频，用于节点汇报与验收。",
  "D:\\资产_产出\\攻坚队\\20261127_项目汇报；20261209_项目汇报；D:\\work\\天穹谋断\\汇报截图","项目组","已完成"],
]

thin = Side(style='thin', color='000000')
border = Border(left=thin, right=thin, top=thin, bottom=thin)
widths = {'A':10,'B':8,'C':22,'D':36,'E':15,'F':13,'G':64,'H':58,'I':12,'J':12}
for col,w in widths.items():
    ws.column_dimensions[col].width = w
ws.row_dimensions[1].height = 75

start_row = 2
for i,r in enumerate(rows):
    rr = start_row + i
    vals = [TEAM, "崔天一", UNIT] + r
    for ci,v in enumerate(vals, start=1):
        c = ws.cell(row=rr, column=ci, value=v)
        c.border = border
        c.font = Font(name='Microsoft YaHei', size=11, bold=False)
        c.alignment = Alignment(horizontal='center' if ci<=3 or ci in (6,9,10) else 'left', vertical='center', wrap_text=True)
    maxlines = 1
    for ci in range(1,11):
        v = str(ws.cell(row=rr, column=ci).value or '')
        w = list(widths.values())[ci-1]
        def disp(s): return sum(2 if ord(ch)>127 else 1 for ch in s)
        lines = sum(max(1, math.ceil(disp(seg) / max(4, (w-2)))) for seg in v.split('\n'))
        maxlines = max(maxlines, lines)
    ws.row_dimensions[rr].height = max(30, maxlines*15)

end_row = start_row + len(rows) - 1
for col in (1,2,3):
    ws.merge_cells(start_row=start_row, start_column=col, end_row=end_row, end_column=col)
    ws.cell(row=start_row, column=col).alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

for ci in range(1,11):
    c = ws.cell(row=1, column=ci)
    c.font = Font(name='Microsoft YaHei', size=12, bold=True)
    c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    c.border = border

ws.freeze_panes = 'A2'
ws.auto_filter.ref = f"A1:J{end_row}"
ws.page_setup.orientation = 'landscape'
ws.page_setup.fitToWidth = 1
ws.page_setup.fitToHeight = 0
ws.sheet_properties.pageSetUpPr.fitToPage = True
ws.print_title_rows = '1:1'
ws.print_area = f"A1:J{end_row}"
wb.save(OUT)
print("saved", OUT, "rows", end_row, "merged", openpyxl.load_workbook(OUT).active.merged_cells.ranges)
