# 武器型号库采集器（catalog）

天穹谋断 · weapon_models 扩充流程。全部请求经代理 http://127.0.0.1:7897，缓存落盘可重跑。

## 1. 运行环境

    Python: D:\work\天穹谋断\.venv\Scripts\python.exe   (Python 3.12)
    依赖:   httpx, opencc-python-reimplemented
            安装: .venv\Scripts\python.exe -m pip install httpx opencc-python-reimplemented -i https://pypi.tuna.tsinghua.edu.cn/simple
    数据库: D:\work\天穹谋断\runtime\platform.sqlite3 （表 weapon_models）
    缓存:   D:\work\天穹谋断\破甲\_data\catalog_cache （categorymembers / 页面摘要 / 页面分类 / 中文标题 / 信源索引）

## 2. 命令

    # 采集（分类下钻 + 页面摘要 + 中文标题 + 信源索引），已抓过的直接读缓存
    .venv\Scripts\python.exe 破甲\_scripts\catalog\catalog.py fetch
    # 只采某一类:  --level missile|aircraft|ship|tank （逗号分隔可多选）

    # 入库（按 name 幂等，配额可调）
    .venv\Scripts\python.exe 破甲\_scripts\catalog\catalog.py load
    .venv\Scripts\python.exe 破甲\_scripts\catalog\catalog.py load --quota missile:190,aircraft:185,ship:176,tank:88

    # 用全量解析结果回填自建行（改了解析规则后跑这一步，不必重抓）
    .venv\Scripts\python.exe 破甲\_scripts\catalog\catalog.py refresh

    # 清理自建行里的概念页/部队页/事件页（只删 meta.source=catalog_scraper 的行）
    .venv\Scripts\python.exe 破甲\_scripts\catalog\catalog.py prune

    # 报表（分类条数 / 信源分布 / 字段完整率 / 样例 / 摘要字数）
    .venv\Scripts\python.exe 破甲\_scripts\catalog\report.py

## 3. 数据流

1. fetch 1/4: 分类树递归下钻（Category:Fighter aircraft 这类顶层分类大多只挂 by-country 子分类），
   每个根分类带『下钻深度 + 子分类预算』，控制请求量。
2. fetch 2/4: 信源索引 —— CSIS Missile Threat 走 WP REST（/wp-json/wp/v2/missile，161 条）、
   GlobalSecurity 六个 section 索引页抽（锚文本 -> URL，798 条）。
3. fetch 3/4: 页面摘要（20 条/请求，prop=extracts|langlinks|info，redirects=1）。
4. fetch 3.5: 页面自身分类（50 条/请求，prop=categories）—— 国别判定优先用它，比正文形容词可靠。
5. fetch 4/4: zh.wikipedia converttitles=1&variant=zh-cn 批量转简体；本地再经 OpenCC t2s 兜底。
6. load: 规则解析 -> 细分类目/国别/服役年/特征 -> 自撰 40-70 字中文摘要 -> 选信源等级 -> 配额分配 -> upsert。

## 4. 字段规则

* id = wm_ + md5(name)[:12]
* category_level: missile / aircraft / ship / tank
* category: 中文细分（防空导弹、多用途战斗机、导弹驱逐舰、主战坦克…），源分类 + 导语关键词判定
* country / origin: 中文国名；先看页面分类『... of the United States』，再看导语称谓（US Navy / Royal Navy 等），最后看形容词
* service_year: entered/introduced/commissioned/fielded 等显式表述优先；无则退到首飞/下水年；
  再退到『服役类动词 + 年份』邻近匹配；until / retired / decommission 上下文一律排除；来源记在 meta.year_src
* summary: 模板化自撰（国别+类别+服役年+代际+用途+特征），按词条哈希轮换语序与补充句，长度强制 40-70 字
* source_level: high = CSIS Missile Threat / GlobalSecurity（官方汇编）；medium = Wikipedia；low = 其他
* source_url: 型号名须作为完整词序列命中信源索引才提级，避免子串误配（例如 Burya 误配 SM-62 Snark）

## 5. 幂等与断点

* 所有 HTTP 响应按 key（分类名 / 标题批次 md5）落盘；重跑只补缺失 key，不重复请求
* 入库按 name 唯一：已存在行只补空白字段；meta.source=catalog_scraper 的自建行按解析结果刷新
* 请求间隔 >=1.2s，429 读 Retry-After 退避，最多 4 次尝试；实测一轮全量 0 次 429

## 6. 已知边界

* Category:Guided missile destroyers、Category:Unmanned combat aerial vehicles、
  Category:Amphibious assault ships、Category:Man-portable air-defense systems、
  Category:Airborne early warning and control aircraft 在 en.wikipedia 是空壳分类（无 page 成员），
  已分别用 Category:Destroyers by country 等替代或放弃
* 单舰/单机条目（USS XXX、ROKS XXX）会与舰级条目混入，已对单舰降权，仍会补位
* 摘要为规则生成，句式同构；service_year 为文本抽取，个别需人工复核（meta.year_src 可区分）
