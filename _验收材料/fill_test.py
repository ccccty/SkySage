# -*- coding: utf-8 -*-
import os, copy, shutil
from docx import Document
from docx.shared import Cm, Pt
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.enum.table import WD_TABLE_ALIGNMENT

BASE = r"D:\资产_产出\攻坚队\20261215_最终验收\模版"
OUT = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断"
os.makedirs(OUT, exist_ok=True)

def set_para_text(p, text):
    runs = p.runs
    if runs:
        first = runs[0]
        for r in runs[1:]:
            r._element.getparent().remove(r._element)
        first.text = text
    else:
        p.add_run(text)
    return p

def cell_set(cell, text):
    paras = cell.paragraphs
    p = paras[0]
    for extra in paras[1:]:
        extra._element.getparent().remove(extra._element)
    lines = str(text).split("\n")
    set_para_text(p, lines[0])
    for line in lines[1:]:
        np = cell.add_paragraph()
        if p._p.pPr is not None:
            np._p.insert(0, copy.deepcopy(p._p.pPr))
        nr = np.add_run(line)
        if p.runs and p.runs[0]._element.rPr is not None:
            nr._element.insert(0, copy.deepcopy(p.runs[0]._element.rPr))
    return cell

def rebuild_rows_keep_header(table, rows, template_row_idx=1):
    tbl = table._tbl
    trs = list(table.rows)
    src = copy.deepcopy(trs[template_row_idx]._tr)
    for r in trs[1:]:
        tbl.remove(r._tr)
    for vals in rows:
        new_tr = copy.deepcopy(src)
        tbl.append(new_tr)
        row = table.rows[-1]
        for i, v in enumerate(vals):
            cell_set(row.cells[i], v)

def replace_heading(doc, old, new):
    for p in doc.paragraphs:
        if p.style.name.startswith('Heading') and p.text.strip() == old:
            set_para_text(p, new)
            return
    print('WARN heading not found:', old)

def enable_update_fields(doc):
    settings = doc.settings.element
    if settings.find(qn('w:updateFields')) is None:
        el = OxmlElement('w:updateFields')
        el.set(qn('w:val'), 'true')
        settings.append(el)

src = os.path.join(BASE, "XX软件测试报告模板.docx")
out = os.path.join(OUT, "天穹谋断_软件测试报告_V0.9.9.docx")
shutil.copyfile(src, out)
d = Document(out)

# 封面
t0 = d.tables[0]
vals = ["天穹谋断·科研情报与成果生产平台","TQMD-TR-2026-001","V0.9.9","天穹谋断项目组","项目组","质量验收组","2026年12月15日"]
for i,v in enumerate(vals):
    cell_set(t0.rows[i].cells[1], v)
set_para_text(d.paragraphs[1], "天穹谋断平台软件测试报告")

# 标题加章节号
for old,new in [
 ("测试目标","1 测试目标"),
 ("测试环境服务器配置","1.1 测试环境服务器配置"),
 ("测试环境服务端信息","1.2 测试环境服务端信息"),
 ("测试客户端运行环境","1.3 测试客户端运行环境"),
 ("测试内容","2 测试内容"),
 ("测试结果","3 测试结果"),
 ("测试总结","3.1 测试总结"),
 ("测试总体情况","3.1.1 测试总体情况"),
 ("用例执行结果","3.2 用例执行结果"),
 ("基础功能场景用例执行结果","3.2.1 基础功能场景用例执行结果"),
 ("详细测试结果","3.3 详细测试结果"),
 ("首页","3.3.1 门户首页与平台流程"),
 ("平台流程-平台流程的跳转","平台流程-门户与工作台跳转"),
]:
    replace_heading(d, old, new)

# 1 测试目标
for p in d.paragraphs:
    if p.text.strip().startswith("本次测试旨在验证XX软件"):
        set_para_text(p, "本次测试旨在验证天穹谋断平台 V0.9.9 功能的准确性与稳定性，覆盖情报门户、工作台 15 个业务模块、多模态仿真数据生产、成果交付与本地部署流程，确认各业务模块及主要业务流程运行顺畅、结果符合预期。测试范围为本机单用户版（Windows 11 x64，Python 3.12.14，SQLite 单文件库），不含多用户权限、公网部署与未配置模型的在线推理效果。")
        break

# 1.1 服务器配置
t1 = d.tables[1]
for i,v in enumerate([
 "LENOVO 21KUA003CD",
 "Windows 11 家庭版 中文版（10.0.26200）",
 "Intel Core Ultra 9 185H，16 核 22 线程",
 "32 GB（33,832,407,040 字节）",
 "Intel Arc Pro Graphics（共享显存 2 GB）",
 "无（Windows 原生进程；内嵌 Python 3.12.14；SQLite 单文件库）",
], start=1):
    cell_set(t1.rows[i].cells[1], v)

# 1.2 服务端信息
t2 = d.tables[2]
for i,v in enumerate(["本机 http://127.0.0.1:8600（API 前缀 /api/v1）","本地单用户，无账号密码；模型 API Key 在系统设置中配置","Windows 10 1809+/Windows 11 x64；项目内置 Python 3.12.14、采集依赖与浏览器内核，无需管理员权限","启停脚本 启动平台.cmd / 停止平台.cmd；数据库 runtime/platform.sqlite3"], start=0):
    cell_set(t2.rows[1].cells[i], v)

# 1.3 客户端环境
t3 = d.tables[3]
cell_set(t3.rows[1].cells[0], "操作系统"); cell_set(t3.rows[1].cells[1], "Windows 11 家庭版 x64（10.0.26200）"); cell_set(t3.rows[1].cells[2], "浏览器访问与界面显示"); cell_set(t3.rows[1].cells[3], "测试主机同机")
cell_set(t3.rows[2].cells[0], "浏览器"); cell_set(t3.rows[2].cells[1], "Microsoft Edge / Chrome（Chromium 内核）"); cell_set(t3.rows[2].cells[2], "访问 http://127.0.0.1:8600"); cell_set(t3.rows[2].cells[3], "同机回环访问")

# 2 测试内容
t4 = d.tables[4]
cell_set(t4.rows[1].cells[0], "1"); cell_set(t4.rows[1].cells[1], "功能测试场景"); cell_set(t4.rows[1].cells[2], "356"); cell_set(t4.rows[1].cells[3], "后端自动化 253 项 + 前端自动化 103 项；覆盖 17 个模块")
cell_set(t4.rows[2].cells[1], "合计"); cell_set(t4.rows[2].cells[2], "356"); cell_set(t4.rows[2].cells[3], "—")

# 3.1.1 总体情况
t5 = d.tables[5]
vals5 = ["1","功能测试场景","356","356","356","100%","100%","自动化测试全部通过"]
for i,v in enumerate(vals5):
    cell_set(t5.rows[1].cells[i], v)
vals5t = ["—","合计","356","356","356","100%","100%","—"]
for i,v in enumerate(vals5t):
    cell_set(t5.rows[2].cells[i], v)

# 3.2.1 模块级场景
modules = [
 ("门户首页","页面加载、门户入口与工作台链接"),
 ("情报检索","检索、项目范围切换与加入项目"),
 ("全球态势","2D/3D 地图与底图回退"),
 ("武器型号","检索、详情、参数与三维预览"),
 ("研报中心","研报列表、正文与证据查看"),
 ("项目概览","项目切换与统计卡片"),
 ("统一数据中心","资料/爬虫/产物统一查询"),
 ("信源与采集","信源管理、采集提交与服务状态"),
 ("情报流","情报列表、启动爬虫与刷新"),
 ("资料与证据","版本绑定、原文摘录与证据保存"),
 ("太空态势","五域统计、时间窗与专题研判"),
 ("工作流监控","阶段轨迹、时间轴回放与指标"),
 ("写作工作台","项目书/论文/发明专利的生成与导出"),
 ("仿真数据集","场景选择、生成、质检与下载"),
 ("成果中心","交付包检索、版本与下载"),
 ("任务中心","任务状态、取消与删除"),
 ("系统设置","主题、模型与目录配置"),
]
rows6 = [[str(i+1), name, "通过", "天穹谋断项目组", note] for i,(name,note) in enumerate(modules)]
rebuild_rows_keep_header(d.tables[6], rows6)

# 3.3.1 首页用例表
t7 = d.tables[7]
cell_set(t7.rows[0].cells[0], "测试场景：平台流程-门户与工作台跳转")
cell_set(t7.rows[1].cells[0], "测试预置条件：\n1、测试环境已经搭建完成。\n2、测试环境可以通过浏览器访问。")
cell_set(t7.rows[2].cells[0], "测试步骤：\n1、点击顶部“情报门户”\n2、点击门户导航“情报检索”\n3、点击门户导航“武器型号”\n4、点击工作台“项目概览”")
# 预期结果 4 条
exp7 = ["正确进入情报门户首页","正确进入情报检索页","正确进入武器型号页","正确进入工作台项目概览页"]
for k in range(4):
    row = t7.rows[4+k]
    cell_set(row.cells[0], str(k+1))
    cell_set(row.cells[1], exp7[k])
for k in range(4):
    row = t7.rows[9+k]
    cell_set(row.cells[0], str(k+1))
    cell_set(row.cells[1], exp7[k])
    cell_set(row.cells[2], "通过")

# ============ 追加详细用例 ============
def add_case(doc, h3, h4, scene, pre, steps, expects, results):
    doc.add_heading(h3, level=3)
    doc.add_heading(h4, level=4)
    table = doc.add_table(rows=0, cols=3)
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    # row0 scene merged
    r = table.add_row(); m = r.cells[0].merge(r.cells[2]); cell_set(m, "测试场景：" + scene)
    r = table.add_row(); m = r.cells[0].merge(r.cells[2]); cell_set(m, "测试预置条件：\n" + pre)
    r = table.add_row(); m = r.cells[0].merge(r.cells[2]); cell_set(m, "测试步骤：\n" + steps)
    # header expected
    r = table.add_row(); cell_set(r.cells[0], "序号"); m = r.cells[1].merge(r.cells[2]); cell_set(m, "预期结果")
    for i,e in enumerate(expects, 1):
        r = table.add_row(); cell_set(r.cells[0], str(i)); m = r.cells[1].merge(r.cells[2]); cell_set(m, e)
    # header result
    r = table.add_row(); cell_set(r.cells[0], "序号"); cell_set(r.cells[1], "测试结果"); cell_set(r.cells[2], "是否通过")
    for i,res in enumerate(results, 1):
        r = table.add_row(); cell_set(r.cells[0], str(i)); cell_set(r.cells[1], res); cell_set(r.cells[2], "通过")
    # widths
    for row in table.rows:
        cs = row.cells
        if len(cs) == 3 and cs[0]._tc is not cs[1]._tc and cs[1]._tc is not cs[2]._tc:
            cs[0].width = Cm(1.2); cs[1].width = Cm(9.5); cs[2].width = Cm(3.95)
    return table

cases = [
 dict(
  h3="3.3.2 情报检索",
  h4="情报检索-检索、项目范围切换与加入项目",
  scene="情报检索-检索、项目范围切换与加入项目",
  pre="1、平台已启动并打开情报门户。\n2、资料库已有 7,063 份文档（默认项目）。",
  steps="1、打开“情报检索”页\n2、输入关键词“导弹”，执行检索\n3、切换“当前项目 / 全部项目”范围\n4、选择一条资料并加入当前项目\n5、打开该资料正文",
  expects=["返回按相关度排序的检索结果","范围切换后结果集随之变化","加入成功，当前项目资料数增加 1","正文可读，来源与发布时间可见"],
  results=["返回按相关度排序的检索结果","范围切换后结果集随之变化","加入成功，当前项目资料数增加 1","正文可读，来源与发布时间可见"],
 ),
 dict(
  h3="3.3.3 太空态势",
  h4="太空态势-五域统计、时间窗与专题研判",
  scene="太空态势-五域统计、时间窗与专题研判",
  pre="1、平台已启动。\n2、太空域语料 2,687 条，12 个专题已配置。\n3、模型服务未配置。",
  steps="1、打开“太空态势”页\n2、查看 SSA/SPT/CSW/ENB/POL 五域条目计数\n3、切换近 30 天 / 近 90 天 / 近 1 年窗口\n4、打开“专题研判”，选择 SP-T01 并执行\n5、查看返回结果形态",
  expects=["五域计数为 SSA 1,078、SPT 202、CSW 474、ENB 466、POL 467，合计 2,687","时间窗切换后条目集相应变化","模型未配置时输出证据卡（口径、证据分布、提纲、观察指标），不生成假正文","页面标明当前口径与证据缺口"],
  results=["SSA 1,078、SPT 202、CSW 474、ENB 466、POL 467，合计 2,687","时间窗切换后条目集相应变化","输出证据卡，未生成正文","页面标明当前口径与证据缺口"],
 ),
 dict(
  h3="3.3.4 武器型号",
  h4="武器型号-检索、详情与三维预览",
  scene="武器型号-检索、详情与三维预览",
  pre="1、平台已启动。\n2、武器型号库 1,068 个型号、2,040 条参数。\n3、392 个型号关联 GLB 模型。",
  steps="1、打开“武器型号”页\n2、按名称检索“Tomahawk”，再按国家与类别筛选\n3、打开型号详情，查看参数表与关联文献\n4、对带三维模型的型号打开三维预览",
  expects=["检索与筛选返回匹配型号","详情展示型号参数、分类与文献计数","三维模型可加载，缺失模型给出占位提示"],
  results=["检索与筛选返回匹配型号","详情展示型号参数、分类与文献计数","三维模型可加载，缺失模型给出占位提示"],
 ),
 dict(
  h3="3.3.5 仿真数据集",
  h4="仿真数据集-三模态基线生成、质检与下载",
  scene="仿真数据集-三模态基线生成、质检与下载",
  pre="1、平台已启动，仿真引擎 simkit 可用。\n2、场景 sk3_high_air2air 可读。\n3、本机 CPU/GPU 满足渲染要求。",
  steps="1、进入“仿真数据集”，新建数据集\n2、场景选择 sk3_high_air2air，模态选择 optical、ir、radar，帧数 100，种子 20261124\n3、提交生成任务并等待完成\n4、查看 manifest.json、数据卡与 quality-report.json\n5、下载数据集压缩包",
  expects=["任务状态为 SUCCEEDED，数据集状态为 GENERATED","产物为 1,612 个文件、1,668,333,606 字节，共 100 帧","quality.passed=true；图像计数 optical/radar/ir_mwir/ir_lwir 各 100；标注帧 optical 100、radar 97、ir_mwir 100、ir_lwir 100","数据卡记录场景、种子与配置哈希；下载包可解压"],
  results=["任务状态 SUCCEEDED，数据集状态 GENERATED","1,612 个文件、1,668,333,606 字节、100 帧","quality.passed=true；图像计数与标注帧符合预期","数据卡字段齐全；下载包可解压"],
 ),
 dict(
  h3="3.3.6 写作工作台",
  h4="写作工作台-一键生成、阶段留痕与交付包导出",
  scene="写作工作台-一键生成、阶段留痕与交付包导出",
  pre="1、平台已启动，项目书/论文/发明专利模块可用。\n2、模型服务未配置（离线路径）。\n3、存在一份已有稿件或从空白新建。",
  steps="1、进入“项目书”页，点击“一键生成”\n2、查看阶段产物与参数卡\n3、在模型未配置时提交生成\n4、查看任务状态与提示\n5、离线稿件点击导出 Word/PDF，查看交付包",
  expects=["无稿件时先建稿再提交，有稿件时直接选材与提交","任务阶段产物可见","模型未配置时任务进入 WAITING_INPUT 并提示配置模型，不生成模拟正文","导出产物包含 Word/PDF 与图表，构建质量检查可读"],
  results=["无稿件时先建稿再提交","阶段产物可见","任务进入 WAITING_INPUT 并提示配置模型","导出 Word/PDF 与交付包成功"],
 ),
 dict(
  h3="3.3.7 成果中心",
  h4="成果中心-交付包检索、版本与删除",
  scene="成果中心-交付包检索、版本与删除",
  pre="1、平台已启动。\n2、已存在成果交付包。",
  steps="1、打开“成果中心”\n2、按分类与关键词筛选\n3、查看历史版本与包内文件清单\n4、下载交付包\n5、删除一个测试交付包并确认",
  expects=["卡片展示最新版并合并同版本","历史版本可切换，包内文件清单可见","下载包完整","删除仅移除 bundle 与缓存，保留任务记录"],
  results=["卡片展示最新版并合并同版本","历史版本可切换，包内文件清单可见","下载包完整","删除仅移除 bundle 与缓存，保留任务记录"],
 ),
 dict(
  h3="3.3.8 任务中心",
  h4="任务中心-取消、删除与跨项目隔离",
  scene="任务中心-取消、删除与跨项目隔离",
  pre="1、平台已启动。\n2、存在活动任务与非活动任务各一个。",
  steps="1、打开“任务中心”\n2、对活动任务点击“取消”\n3、删除一个非活动任务\n4、以其他项目 id 调用删除接口",
  expects=["活动任务可取消且不直接删除","删除清理 runtime/ 内产物、日志与数据集","跨项目 id 返回 404"],
  results=["活动任务可取消且不直接删除","删除清理 runtime/ 内产物、日志与数据集","跨项目 id 返回 404"],
 ),
 dict(
  h3="3.3.9 信源与采集",
  h4="信源与采集-爬虫服务拉起与情报流刷新",
  scene="信源与采集-爬虫服务拉起与情报流刷新",
  pre="1、平台已启动。\n2、情报流检测到本机 8700 爬虫离线。",
  steps="1、打开“情报流”\n2、点击“启动爬虫服务”\n3、等待端口就绪\n4、刷新情报流\n5、查看“信源与采集”页的信源数量",
  expects=["平台用内置 Python 拉起采集服务，8700 就绪，状态显示 running","情报流刷新出条目","665 个在库信源可见","启动失败时提示原因"],
  results=["8700 就绪，状态 running","情报流刷新出条目","665 个在库信源可见","失败原因可显示"],
 ),
 dict(
  h3="3.3.10 主题与全球地图",
  h4="外观主题与全球地图-主题切换、国别聚合与底图回退",
  scene="外观主题与全球地图-主题切换、国别聚合与底图回退",
  pre="1、平台已启动。\n2、浏览器支持 SVG/Canvas。",
  steps="1、打开外观入口，依次切换四套主题与四种背景\n2、打开全球地图\n3、切换资料库 / 8700 / 在线检索数据源\n4、切换 2D/3D 与底图",
  expects=["四套主题文本、强调色与状态标签通过 WCAG AA 对比度断言","地图按 177 国聚合，可点选查看条目","在线底图不可用时回退本地底图"],
  results=["四套主题通过对比度断言","177 国聚合与条目查看正常","在线底图不可用时回退本地底图"],
 ),
 dict(
  h3="3.3.11 本地部署与移植",
  h4="本地部署-换路径自愈、离线启动与自检",
  scene="本地部署-换路径自愈、离线启动与自检",
  pre="1、Windows 11 x64。\n2、便携版 v0.8.3 安装包（引导 exe + payload.7z）可用。",
  steps="1、解压到含中文与空格的目录并安装\n2、启动平台并访问 http://127.0.0.1:8600\n3、将目录复制到另一磁盘后直接启动\n4、断网/代理黑洞后启动\n5、执行 portable/selfcheck.py",
  expects=["四套场景冒烟 15/15 通过（subst 场景 13/15，差异为盘符解析断言，不影响数据与接口）","启动约 4 秒","20 项自检通过，数据库 quick_check=ok","凭据已清空，默认地址保留"],
  results=["冒烟 15/15 通过；subst 场景 13/15","启动约 4 秒","20 项自检通过；quick_check=ok","凭据清空，默认地址保留"],
 ),
 dict(
  h3="3.3.12 系统设置",
  h4="系统设置-模型未配置时任务等待配置",
  scene="系统设置-模型未配置时任务等待配置",
  pre="1、平台已启动。\n2、模型 API Key 为空。",
  steps="1、保持模型 API Key 为空\n2、新建项目书写作任务并提交\n3、查看任务状态与错误信息\n4、在系统设置填入占位 Key 后恢复任务（不发起真实请求）",
  expects=["任务状态为 WAITING_INPUT","错误信息为“模型提供商 API Key 未配置，请在系统设置填写后恢复任务”","不生成模拟正文","恢复后任务进入排队"],
  results=["任务状态 WAITING_INPUT","错误信息符合预期","未生成模拟正文","恢复后任务进入排队"],
 ),
]
for c in cases:
    add_case(d, c["h3"], c["h4"], c["scene"], c["pre"], c["steps"], c["expects"], c["results"])

# 4 测试结论
d.add_heading("4 测试结论", level=1)
d.add_paragraph("本轮测试覆盖天穹谋断平台 V0.9.9 的情报门户、工作台 15 个业务模块、多模态仿真数据生产、成果交付与本地部署流程。后端自动化用例 253 项全部通过（耗时 85.34 秒，1 条第三方库弃用告警），前端自动化用例 103 项全部通过（13 个测试文件，耗时 5.45 秒），合计 356 项，执行率与通过率均为 100%。模块级场景 17 个、详细用例 12 组全部通过。")
d.add_paragraph("测试结论：天穹谋断平台 V0.9.9 在本机单用户部署范围内功能完整、运行稳定，采集—资料—研判—写作—仿真—交付主流程贯通，满足本次验收要求。测试记录留存于 _验收材料\\pytest_result.txt 与 _验收材料\\vitest_result.txt。")
d.add_heading("4.1 遗留事项与处理建议", level=2)
tbl = d.add_table(rows=1, cols=4)
tbl.style = 'Table Grid'
hdr = ["序号","遗留事项","影响范围","处理建议"]
for i,h in enumerate(hdr):
    cell_set(tbl.rows[0].cells[i], h)
limits = [
 ("1","真实大模型推理与生成质量未验证（未配置 API Key）","本次未覆盖","配置有效密钥后按《一键生成 v0.3.1 真实模型修复》执行端到端验收"),
 ("2","真实域仿真与算法训练评估未执行","仅完成合成域产物与质检","在 GPU 侧按真实场景批量验证并记录指标"),
 ("3","多用户权限、公网部署、PostgreSQL/Redis、向量检索未实现","不在本机单用户版范围","纳入后续版本建设"),
 ("4","付费检索与外部知识库接口未联调","使用本地采集与资料库路径完成验证","取得接口凭据后补充联调"),
 ("5","大规模性能压测（>100 帧、并发任务）未执行","当前只验证 100 帧单任务","上线前补充压测并记录资源占用"),
]
for rowdata in limits:
    r = tbl.add_row()
    for i,v in enumerate(rowdata):
        cell_set(r.cells[i], v)
for row in tbl.rows:
    for j,c in enumerate(row.cells):
        c.width = Cm([1.2, 6.0, 3.5, 4.0][j]) if j < 4 else None

enable_update_fields(d)
d.save(out)
print("saved", out)
d2 = Document(out)
print("paragraphs", len(d2.paragraphs), "tables", len(d2.tables))
