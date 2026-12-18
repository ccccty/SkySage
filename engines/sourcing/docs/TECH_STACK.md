# 技术栈与原理

更新：2026-11-20 ｜ 对应代码：`engines/sourcing`（已内置化，见 [采集引擎内置化](../../../docs/采集引擎内置化_v0.8.1.md)）

## 一、技术栈清单（实际运行版本）

| 层 | 组件 | 版本 | 作用 |
| --- | --- | --- | --- |
| 语言 | Python | 3.12.14 | 采集、存储、API（仓库自带 `tools/python`） |
| 抓取引擎 | Scrapling | 0.5.1 | 统一 HTTP / 浏览器 / 爬虫三种通道 |
| 浏览器驱动 | patchright | 1.64.4 | 隐身浏览器（CDP 级改造） |
| 浏览器驱动 | playwright | 1.65.1 | 通用自动化与截图 |
| 浏览器内核 | Chromium for Testing | 156.0.8078.4 | 仓库内 `engines/sourcing/browsers/chromium-1248` |
| 依赖安装 | pip --target | — | 仓库内 `engines/sourcing/vendor`，由 `requirements.crawler.lock.txt` 锁定 |
| HTTP 指纹 | curl_cffi | 0.17.0 | 伪装 Chrome 的 TLS/JA3 指纹 |
| 解析 | lxml + cssselect | 6.1.3 / 1.6.0 | CSS/XPath 选择、伪元素 |
| 序列化 | orjson | 3.13.0 | 快 10 倍的 JSON |
| API 框架 | Starlette | 1.10 | 路由、CORS、中间件 |
| ASGI 服务器 | uvicorn | 0.54.0 | 运行 API |
| 数据库 | SQLite | 3.x（内置） | 商品/卖家/价格历史/运行记录 |
| 定时 | 标准库 threading | — | 巡检循环 |
| 前端框架 | Vue 3 + Vite 8 | — | 单页应用 |
| 前端模板 | vben-admin | 5.8.0 | 后台骨架（布局/路由/主题/权限） |
| UI 组件 | ant-design-vue | 4.x | 表格、表单、抽屉 |
| 图表 | ECharts | 5.x | 柱状/条形/折线 |
| 表格 | vxe-table | 4.x | 虚拟滚动大表（当前 31 行，预留十万级） |
| 构建 | Node + pnpm | 24.21.0 / 11.28.5 | monorepo 构建 |

## 二、采集原理：为什么必须过浏览器

闲鱼商品页是单页应用：服务器返回的是 ~10 KB 的空壳 HTML，商品数据由前端 JS 在浏览器里执行后，
再调用 mtop 接口取回、渲染进 DOM。所以 HTTP 直连拿到的是空壳，用 Fetcher 只能看到导航栏。

处理链路：

1. StealthySession 启动 patchright 驱动的 Chromium（headless）。
2. 打开 https://www.goofish.com/item?id=xxx，等 networkidle。
3. 页面 JS 自己计算签名、请求 mtop 接口、拿回 JSON。
4. Scrapling 的 record_requests=True 挂在 context 的 requestfinished 事件上，
   每条完成的响应经 ResponseFactory 读取 body（上限 1 MB，总量 20 MB）后存入 NetworkRecorder。
5. 我们用 s.network.search() 把 mtop.taobao.idle.pc.detail 的 body 捞出来解析，
   完全不解析 DOM 文本——结构化字段直接来自官方 JSON。

这样做的代价是每条约 3 秒（浏览器导航 + JS 执行），收益是不需要逆向签名。

## 三、mtop 协议原理（淘宝系 H5 接口）

mtop 是阿里系统一的 H5 接口层，闲鱼网页用的就是它。一次调用的形状：

    POST https://h5api.m.goofish.com/h5/{api}/{version}/
      ?jsv=2.7.2&appKey=34839810&t={毫秒}&sign={签名}&v={version}
      &type=originaljson&accountSite=xianyu&dataType=json&timeout=20000&api={api}
      &sessionOption=AutoLoginOnly
    body: data=<urlencode(业务参数 JSON)>

签名（已逆向并实测验证）：

    sign = md5(token & t & appKey & data)
    token  = cookie _m_h5_tk 中下划线前的部分
    data   = 与 body 完全一致的 JSON 原文（紧凑无空格）

验证方法：抓一次浏览器真实请求，取 t / appKey / data 与 cookie token，本地算 md5，
比对请求里的 sign——一致即证明公式。实测得到 d8278d68124bf61076a818532d852aa1，完全吻合。

响应是信封结构：

    {"api":"...", "v":"1.0", "ret":["SUCCESS::调用成功"], "data":{...}}

ret 首元素是 状态码::说明。未登录/令牌缺失会返回 FAIL_SYS_TOKEN_EMPTY、FAIL_SYS_SESSION_EXPIRED，
并且失败响应会通过 Set-Cookie 下发新的 _m_h5_tk，用新 token 重签再请求即可。

这一步的意义：从「每条 3 秒的浏览器渲染」变成「每条几十毫秒的 HTTP 调用」，
量级提升来自这里，而不是来自 Scrapling 本身。

## 四、登录态原理

闲鱼把登录态放在 cookie 里（cookie2、_tb_token_、_m_h5_tk 等）。两种拿法：

1. 持久化浏览器 profile：user_data_dir 指向固定目录，第一次扫码登录，之后复用（本项目采用）。
2. 手工粘贴 cookie：从浏览器 F12 复制，写进 state 文件。

为什么登录后才能搜索：搜索接口带用户维度（个性化排序、地区、权限），
不登录只返回推荐占位。这一点在未登录实测中已确认（登录相关接口全部 SESSION_EXPIRED）。

安全约束：cookies 只落本地 data/state/，不进 Git、不进数据库、不进对话。

## 五、解析与存储原理

- 解析：优先用 mtop 返回的 JSON 字段，DOM 解析只作为兜底（百度热搜是 HTML，用 CSS 选择器）。
- 存储：SQLite 五张表 —— items / sellers / price_history / runs / raw_payloads。
  去重键 item_id，原始响应另存 data/raw/{platform}/{id}.json 便于复盘（json 是事实来源，表是投影）。
- 价格历史：每次 upsert 比对新旧价，不同则写 price_history 一行，形成时间序列，
  这是后面做价格曲线与「降价捡漏」的数据基础。

## 六、API 原理

Starlette 应用，四点约定：

1. 统一前缀 /api/v1，平台名进路径：/api/v1/{platform}/item/{id}，前端不感知平台差异。
2. 未接入平台返回 501 + {code,message,request_id}，而不是 404 或 500 —— 让前端能区分「没有」与「不支持」。
3. 中间件注入 X-Request-ID，异常处理统一成同一形状的错误体。
4. 采集与展示隔离：/api/v1/crawl/* 触发抓取，/api/v1/board/* 与 /items /sellers /opportunities 只读库。

## 七、分析原理

| 指标 | 算法 |
| --- | --- |
| 价格带分布 | 按固定区间分箱计数 |
| 地区分布 | 按省份聚合，算 count / avg / median / p25 / p75 |
| 每日新增 | 按挂出日（gmt_create）分箱，不是入库日 |
| 机会评分 | score = 0.6 × 利润率 + 0.25 × 需求热度(want/browse) + 0.15 × 描述风险 |
| 毛利 | est_resale(同关键词在售中位价 × 0.9) − price − 佣金(1% × price) − 退货准备(5% × price) |
| 风险旗标 | 描述文本规则匹配：预约制 / 限单店 / 临期 / 不可退 / 低利润 |

## 八、前端原理

vben-admin 是 monorepo：packages/ 是框架（布局、路由、权限、主题、请求客户端），apps/ 是应用。
本项目只加业务代码，不动框架包，所以以后能跟上游同步。

1. 路由：apps/web-antd/src/router/routes/modules/sourcing.ts 用 meta（title/icon/order）声明四屏，
   框架据此生成菜单与面包屑。
2. 鉴权：vben 动态路由要求先有 accessToken，本地无鉴权服务，故在 bootstrap.ts 注入只读本地身份；
   接真实登录时删掉这段即可。
3. 请求：用框架自带的 RequestClient 新建 sourcingClient，baseURL 取 VITE_GLOB_API_URL，
   失败统一 message.error；不开 Nitro mock（VITE_NITRO_MOCK=false）。
4. 表格：a-table 服务端分页，筛选/排序全部走查询参数，天然支持十万级数据（后端分页）。
5. 图表：@vben/plugins 的 useEcharts，每屏按接口数据重渲染。

## 九、关键取舍

| 决策 | 选择 | 理由 |
| --- | --- | --- |
| 抓取框架 | Scrapling | 浏览器、截获、HTTP 指纹一套 API；Scrapy 要自拼浏览器中间件 |
| 不用 Crawlab | — | 它是 Scrapy 生态编排，且已 9 个月无提交 |
| 数据来源 | 官方 mtop JSON | 比解析 DOM 稳，字段全，改版抗性强 |
| 提速 | 自算 sign 走 HTTP | 省掉浏览器冷启动，量级提升 50 倍以上 |
| 存储 | SQLite | 单机、零运维，百万行内够用；上量再换 Postgres |
| 前端 | vben-admin | 数据密集场景（表格/图表/主题）开箱可用，活跃度最高 |
| 登录态 | 本地 profile | 不碰账号买卖，风控与法律风险最低 |

## 十、边界与风险

1. 平台协议禁止自动化采集，账号封禁风险由使用者承担；频率按 0.3 rps 人类水平压着。
2. 签名会变版本（mtop 接口路径里的 v1.0/2.0 就是），失效后需要重新对拍。
3. 护理类商品多为预约制服务券，核销失败即亏损，毛利模型已扣 5% 退货准备但仍需人工判断。
4. cookies 等同账号凭证，泄露即失号。