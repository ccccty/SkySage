# -*- coding: utf-8 -*-
import os
from docx import Document
base = r"D:\资产_产出\攻坚队\20261215_最终验收\提交材料_天穹谋断"
meta = {
 "天穹谋断_数据线索清单_V1.0.docx": ("天穹谋断数据线索清单（V1.0）","防务情报与装备知识领域子库数据线索汇总"),
 "天穹谋断_领域子库数据集验收报告_V1.4.1.docx": ("防务情报与装备知识语料库数据集验收报告（V1.4.1）","防务情报与装备知识领域子库数据集采集验收"),
 "天穹谋断_软件测试报告_V0.9.9.docx": ("天穹谋断平台软件测试报告（V0.9.9）","天穹谋断平台 V0.9.9 软件测试"),
}
for fn,(title,subject) in meta.items():
    p=os.path.join(base,fn)
    d=Document(p)
    cp=d.core_properties
    cp.title=title; cp.subject=subject; cp.author="天穹谋断项目组"; cp.last_modified_by="天穹谋断项目组"
    d.save(p); print('meta updated', fn)
