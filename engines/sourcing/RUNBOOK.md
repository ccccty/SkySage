# Sourcing 运行手册

最后更新：2026-11-20

## 一、启动

采集服务已内置到项目：解释器是 `tools/python/python.exe`（3.12.14），依赖在 `engines/sourcing/vendor`，浏览器内核在 `engines/sourcing/browsers`。平台的情报流页点「启动爬虫服务」即按这套环境拉起 8700；不再需要项目外的 venv 或浏览器安装。

| 入口 | 地址 |
| --- | --- |
| 中转站 | http://127.0.0.1:8700/ |
| 防务情报流 | http://127.0.0.1:8700/intel |
| 热搜舆情 | http://127.0.0.1:8700/hot |
| API | http://127.0.0.1:8700/api/v1/platforms |

货源看板（`/sourcing/board`，Vben 副本）已不在平台运行链路内，需要时按 `ui/README.md` 单独构建。

手动启动：

    启动平台.cmd                           :: 平台本体；情报流页「启动爬虫服务」按钮拉起下面这个服务
    tools\python\python.exe -X utf8 -m sourcing.cli serve --port 8700    :: 采集服务（仓库内解释器 + vendor 依赖 + browsers 内核）

- 中转站：http://127.0.0.1:8700/
- 防务情报流：http://127.0.0.1:8700/intel
- 热搜舆情：http://127.0.0.1:8700/hot
- API：http://127.0.0.1:8700/api/v1/platforms
- 货源看板：http://127.0.0.1:5666/sourcing/board

## 二、命令

    set PY=<项目根>\tools\python\python.exe
    set PYTHONPATH=<项目根>\engines\sourcing\vendor
    set PLAYWRIGHT_BROWSERS_PATH=<项目根>\engines\sourcing\browsers
    cd /d <项目根>\engines\sourcing

    %PY% -m sourcing.cli doctor                :: 环境自检（网络/浏览器/DB/平台能力）
    %PY% -m sourcing.cli fetch 985946916806    :: 抓单条详情并入库
    %PY% -m sourcing.cli seed 985946916806     :: 从该商品的推荐流批量种子入库
    %PY% -m sourcing.cli enrich --limit 40     :: 为缺卖家的商品补卖家信息（0.3 rps，慢）
    %PY% -m sourcing.cli crawl baidu           :: 抓百度热搜
    %PY% -m sourcing.cli serve --port 8700     :: 起 API
    %PY% -m tests.run_tests                    :: 跑测试（53 项）

## 三、目录

    sourcing/core/        类型、注册表、HTTP profile、限速、错误、城市→省份
    sourcing/adapters/    xianyu(实装) baidu(实装) stubs(抖音/小红书/新闻 留接口)
    sourcing/storage/     SQLite schema 与查询（items/sellers/price_history/runs/raw_payloads）
    sourcing/services/    pipeline（采集）、analytics（聚合与机会评分）、intel（情报）、hub（中转站主题表）
    sourcing/api/         Starlette 应用，全部 /api/v1 端点
    sourcing/cli.py       doctor/fetch/seed/enrich/crawl/serve
    static/               intel.html / hot.html / hub.html（同源看板与中转站）
    tests/                53 个用例 + 样本 fixtures
    data/                 sourcing.db、raw/ 原始 JSON、verify.json 快照
    docs/API_CONTRACT.md  前后端契约；docs/shots/ 四屏截图
    ui/                   vben-admin 5.8 裁剪（apps/web-antd 下四个页面）

## 四、当前数据

| 项 | 值 |
| --- | --- |
| 闲鱼商品 | 157 条（详情 + 推荐流种子） |
| 闲鱼卖家 | 148 个（enrich 补全） |
| 防务情报 | 127 条（7 个信源，GDELT 暂空） |
| 百度热搜 | 51 条（按日留档） |
| 覆盖省份 | 26 |
| 价格带 | 100–300 元为主力带 |

## 五、已知限制

1. 闲鱼搜索接口未接入：capabilities.search=false。搜索需要登录态，当前数据来自详情页 + 推荐流。
2. 卖家维度依赖 enrich：推荐流卡片没有 seller_id，必须跑 enrich 才有卖家与地区。
3. API 用 Starlette 而非 FastAPI：首版环境缺 fastapi，端点函数可迁移；现已装 fastapi 0.162.5，可平滑切到 /docs。
4. daily 窗口锚定在数据里最新挂出日，不是今天；本批商品挂出日止于 11-02，按今天锚定会全为 0。
5. 机会榜 est_resale 是粗估：同关键词在售中位价 × 0.9；护理品类价格带集中，多数毛利为负属数据口径。低利润条目带旗标而非剔除。
6. baidu 的 item_id = 排名-日期，榜单每天变，同一条新闻每天算新条目。
7. 前端在 bootstrap.ts 注入本地只读身份（vben 动态路由要求 token），接真实鉴权时删掉即可。

## 六、防务情报平台（2026-11-12 接入）

八个平台已注册，GET /api/v1/platforms 可见，全部免鉴权、无登录态：

| 平台 | 用途 | 出口 |
|---|---|---|
| defense_news | 20 个防务 RSS/Atom 源聚合 | 直连 + 浏览器（2 源过 Cloudflare） |
| telegram | 7 个公开防务频道 | overseas 代理 |
| mastodon | 标签时间线（osint/ukraine/military/defense） | overseas 代理 |
| youtube | 5 个防务频道 Atom feed | overseas 代理 |
| flights | adsb.lol 军机实时（约 200 架） | 直连 |
| launches | Launch Library 2 发射计划 | 直连 |
| fchan | 4chan /k/ /pol/ | 直连 |
| gdelt | 全球新闻检索（5 秒/次） | overseas 代理 |

调用示例：

    curl -s "http://127.0.0.1:8700/api/v1/defense_news/search?keyword=missile&size=5"
    curl -s "http://127.0.0.1:8700/api/v1/telegram/search?size=5"
    curl -s "http://127.0.0.1:8700/api/v1/flights/search?size=5"
    curl -s "http://127.0.0.1:8700/api/v1/launches/search?size=5"

接口细节、每个源的实测状态、被墙名单见 docs/防务情报接口清单.md。

注意：defense_news 首次查询要等后台预热（约 25 秒），之后 0.03 秒命中缓存；改了 feeds.py 的源列表需重启 API。

### 6.1 防务情报流看板

浏览器打开 http://127.0.0.1:8700/intel 。

- 采集：页面右上「采集一轮」= POST /api/v1/intel/collect?per=15；服务进程另起后台线程每 30 分钟自动采一轮（环境变量 SOURCING_INTEL_INTERVAL，设 0 关闭）。
- 展示：分类 / 关键词 / 时间窗过滤；同一事件跨源合并成一条并标「合并 N 条」；右侧是重点事件与信源健康。
- 打标：core/taxonomy.py 两级分类（军事领域 / 航天领域 / 情报与安全 / 冲突与作战）+ 国家 + 装备型号白名单，纯规则可解释。
- 接口：

    GET  /api/v1/intel/feed?hours=24&category=航天领域&keyword=导弹&limit=60
    GET  /api/v1/intel/stats?hours=24
    GET  /api/v1/intel/sources
    POST /api/v1/intel/collect?per=15

- 数据落在同一张 items 表（platform = defense_news / telegram / mastodon / youtube / launches / fchan / gdelt），不新增表。
- 重来一遍：先 DELETE FROM items WHERE platform IN (...) 再点采集。

### 6.2 汉化

采集时同步翻成中文，页面上中文在上、原文小字在下；feed 接口额外返回 title_zh / desc_zh。

- 服务：services/translate.py。provider 链 = Google gtx（走 overseas 代理）→ MyMemory（英文兜底）。
- 缓存：translations 表按原文哈希存，同一句只翻一次；库里已有 200+ 条缓存，重复采集基本不再发请求。
- 不翻的情况：原文中文占比 > 25%；翻译失败只记日志，原文字段照常展示。
- 单条上限 450 字符（摘要截断后再翻），避免超出上游限制。
- 关掉：intel.collect 里去掉 translate.warm 调用即可；只想看原文就删这一行。
- 补翻历史：跑一次 backfill（把库里 items 传给 translate.warm），见下条命令。

    python -c "from sourcing.services import translate; ..."    :: 见 _tmp/backfill_zh.py 写法

耗时：一轮采集（90 条）新增翻译约 40–60 秒，命中缓存后为 0。

## 九、下一步（P2）

1. 闲鱼登录态：StealthySession(user_data_dir=...) 扫码一次持久化，再搜搜索接口。
2. 用 REA（morluto/rea）逆向 mtop sign，走纯 HTTP 提速（毫秒级 vs 3 秒）。
3. 定时巡检（APScheduler）+ 价格历史曲线。
4. 补任务管理屏与 /docs 联调。
## 七、风控实测与对策（2026-11-12）

| 现象 | 触发条件 | 对策 |
| --- | --- | --- |
| FAIL_SYS_USER_VALIDATE | 30 关键词 × 3 页（约 1200 次）连续调用 | 每页 3.3s（令牌桶），单轮不超过 20 次；被标记后需在浏览器过一次滑块 |
| FAIL_SYS_SESSION_EXPIRED | 详情接口已收紧到账号维度，匿名浏览器也拿不到 | 详情类会话都必须带 profile：open_browser(user_data_dir=data/state/profile_xianyu) |
| 搜索 page/rows 无效 | 该接口不认 page/rows | 用上一页响应的 rn（data.resultInfo.searchResControlFields.rn）+ page 递增翻页 |
| 搜索结果返回 fleamarket 深链 | mtop 返回 App 深链 | 归一成网页地址 www.goofish.com/item?id= |

## 八、新增命令

    python -m sourcing.cli login --platform xianyu          :: 扫码（唯一人工步骤）
    python scripts\verify_session.py --seconds 150          :: 过风控滑块并刷新 cookie
    python -m sourcing.cli crawl xianyu --keywords a,b,c --pages 2 --size 30
    python -m sourcing.cli enrich --limit 20                :: 补卖家（需详情可用）
    python -m sourcing.cli watch --interval 600 --rounds 2  :: 低频巡检

## 九、当前数据（2026-11-12 17:15）

- 闲鱼 159 条（26 个省份），百度热搜 51 条，库存合计 210
- 卖家 30 个；新入库的搜索商品还没补 seller_id，等详情解封后跑 enrich
- 中位价 120 元；0-100 区间 74 条、100-300 区间 61 条
