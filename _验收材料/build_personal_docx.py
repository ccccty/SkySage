# -*- coding: utf-8 -*-
import os, copy, shutil
from docx import Document
from docx.text.paragraph import Paragraph
from docx.enum.text import WD_ALIGN_PARAGRAPH

SRC = r"D:\微信\xwechat_files\wxid_gl1tn7sj1olf22_b57c\msg\file\2026-12\数据攻坚队结队个人总结.docx"
OUT = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断\数据攻坚队结队个人总结_崔天一.docx"
shutil.copyfile(SRC, OUT)
d = Document(OUT)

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

def find(pred):
    for p in d.paragraphs:
        if pred(p.text.strip()):
            return p
    raise ValueError('not found')

title = d.paragraphs[0]
p_body = find(lambda t: t.startswith('阐明本人所在'))
p_bullet = find(lambda t: t.startswith('本人在攻坚期间'))
p_bullet2 = find(lambda t: t.startswith('本次攻坚任务'))
heading2 = find(lambda t: t == '二、学习与收获')
heading3 = find(lambda t: t == '三、未来工作展望')

tmpl_body = copy.deepcopy(p_body._p)
tmpl_bullet = copy.deepcopy(p_bullet._p)

def add_after(anchor, tmpl_el, text, center=False):
    new_el = copy.deepcopy(tmpl_el)
    anchor._p.addnext(new_el)
    np = Paragraph(new_el, anchor._parent)
    set_para_text(np, text)
    if center:
        np.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return np

# 副标题行
add_after(title, tmpl_body, "姓名：崔天一　　单位：上海无线电设备研究所　　日期：2026年12月16日", center=True)

body_paras = [
 "本人来自上海无线电设备研究所，参加数据攻坚队，主要承担海外语料源站拓展与多语种采集治理工作，并参与天穹谋断科研情报与成果生产平台的研发、联调与验收材料编制。",
 "海外语料方向，负责多语种、多站点采集链路的方案设计与实施，建立源站可用性探测、直连订阅源与 Google News 镜像互补、代理切换、403/429 限流退避和失效源降级等机制；牵头建设质量分级、去重过滤与合规校验流程，完成信源目录由 673 条扩充至 698 条，其中航天板块由 39 条扩充至 64 条。",
 "平台与数据产品方向，参与信源采集、情报流、统一数据中心和仿真数据工作台等模块的研发与联调，支撑 665 个在库信源接入、防务情报语料入库、太空态势与防护专题语料 2,687 条建库及五域分类体系落地；参与 100 帧三模态仿真数据集（1,612 个文件、1.67 GB）的生成与质检。作为主要编制人完成《天穹谋断数据线索清单（V1.0）》《防务情报与装备知识语料库数据集验收报告（V1.4.1）》和《天穹谋断平台软件测试报告（V0.9.9）》，组织完成 356 项自动化测试验证。",
]
set_para_text(p_body, body_paras[0])
anchor = p_body
for t in body_paras[1:]:
    anchor = add_after(anchor, tmpl_body, t)

bullets2 = [
 "多语种语料采集与治理：掌握 RSS/Atom、网页与 Google News 镜像等多通道采集方法，熟悉源站探测、限流退避、代理切换、URL 去重与标题归一等工程手段，形成从源站发现、采集、清洗、分级到入库的完整口径。",
 "平台工程能力：在 Vue 3/TypeScript、FastAPI 与 SQLite 技术栈上完成前后端模块联调，熟悉任务队列、运行日志、版本化产物与异常重试等工程机制，能够独立排查采集链路和接口联调问题。",
 "数据质量与测试方法：参与建立质量分级、去重过滤与合规校验流程；按照测试用例设计、边界条件覆盖与回归验证的要求完成 356 项自动化测试，理解了测试记录与验收证据的对应关系。",
 "领域知识：通过反导反无、太空态势与防护、武器装备型号等分类体系梳理，掌握了 5 域 18 个二级 47 个三级节点、12 个一级装备类目与 241 个分类节点的组织方法，提升了对情报数据产品设计与验收规范的认识。",
 "协作与交付：在与研究院及所内团队的协同中，学习需求对齐、接口约定、节点交付与验收文档编制，提升了把技术工作转化为可交付成果的能力。",
]
set_para_text(p_bullet, bullets2[0])
anchor = p_bullet
for t in bullets2[1:]:
    anchor = add_after(anchor, tmpl_bullet, t)

bullets3 = [
 "将本次形成的多语种采集链路、失效自适应机制、质量分级与合规校验流程带回原单位，纳入科研情报与语料数据工程的标准作业流程，用于后续多语种数据底座建设。",
 "回原单位后，结合科研情报、知识库与型号数据管理工作，推广天穹谋断平台在信源管理、情报流监测、专题研判和验收留痕方面的做法，推动数据产品实现可追溯、可验收、可复用。",
 "持续完善知识库测评集与质量指标，围绕覆盖率、可用率、去重率和时效性建立常态化监测，把本轮验收口径固化为版本管理与质量复核制度。",
 "跟踪天玄大模型与天玄·万卷大数据集的语料需求，在海外源站拓展、多语种语料治理和合规校验方面持续提供支撑，加强跨单位数据协作。",
 "个人层面，继续补强数据工程、分布式采集与大模型语料工程能力，在后续任务中承担更完整的数据产品设计与交付职责。",
]
set_para_text(p_bullet2, bullets3[0])
anchor = p_bullet2
for t in bullets3[1:]:
    anchor = add_after(anchor, tmpl_bullet, t)

cp = d.core_properties
cp.title = "数据攻坚队结队个人总结（崔天一）"
cp.subject = "数据攻坚队结队个人总结"
cp.author = "崔天一"
cp.last_modified_by = "崔天一"
d.save(OUT)
print("saved")
d2 = Document(OUT)
for i,p in enumerate(d2.paragraphs):
    print(i, '['+p.style.name+']', p.text[:90])
