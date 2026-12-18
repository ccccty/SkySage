# 武器型号知识库（快速飞行器数据库）导入与查询

把七部的单文件 HTML 知识库（3.8 MB，内嵌 gzip+base64 数据）拆出来，建成平台表并提供型号查询接口。

## 数据在哪

D:\work\天穹谋断\七部\快速飞行器数据库查询系统-知识库增强版.html
数据不在外链，而是脚本里的 const D_GZ = "H4sI..."（gzip+base64）。

解包：

    import re, base64, gzip, json
    src = open(html, encoding='utf-8').read()
    m = re.search(r'const D_GZ = "([A-Za-z0-9+/=]+)"', src)
    data = json.loads(gzip.decompress(base64.b64decode(m.group(1))).decode('utf-8'))

## 顶层结构

| 键 | 内容 |
|---|---|
| tree / nodes / paths | 12 个一级类目、241 个三级节点（code → 中文名 / 路径） |
| items | 8289 条文献题录（i 编号、t 题名、s DOI、c 分类码、e 装备、p 平台、y 国别、yr 年、n 摘要、oc 期刊） |
| models | 型号（n 名称、kw 英文代号、eq 装备类型、ctry 国别、c 文献数、l3 三级节点分布、ids 文献编号） |
| news | 407 条动态（t 标题、u 链接、s 来源、ds 日期、ab 摘要） |
| cp | 2804 条采集页面（t 标题、c 分类、s 主题、r 射程档、d 正文摘要） |
| voc | 词表：equip 10 类、plat 4 类、ctry 16 个 |

## 平台表

weapon_models / weapon_taxonomy / weapon_parts / weapon_docs / weapon_doc_models / weapon_news / weapon_pages / weapon_params
导入脚本：七部\_scripts\import_fvdb.py、import_pages_params.py、expand_models.py

## 接口

backend/weapons.py，prefix /api/v1/weapons：

- GET /stats 各类计数
- GET /taxonomy 三级分类树
- GET / 型号列表（q/category/country 过滤 + 分面）
- GET /{id} 型号详情（部件分布 + 参数 + 相关情报 + 文献）
- GET /{id}/docs 文献分页（可按 part 环节码、q 关键词过滤）

## 已知边界

- 型号只有 14 个有谱系意义的（Scud、Tomahawk、Minuteman、THAAD、Patriot、Hellfire、Pershing、SM-3、Iron Dome、Javelin、Trident、S-400、PAC-3、Exocet），另有 V-2、F-16 由题名提取补充。
- 参数表稀疏：文献摘要是研究性描述，绝大多数不含射程/重量/长度等定量值。LLM 抽取只拿到 8 条，剩下的不能编，前端显示「库内文献未记载该型号的定量参数」。
- 型号详情里的「相关情报」取自平台 documents（3450 条），比 weapon_news（407 条）覆盖好。

## 前端

apps/web/src/WeaponModels.vue，两个模式（list / detail），挂在门户 IntelPortal 的 weapons / weapon-detail 两个路由上，导航项「武器型号」。
