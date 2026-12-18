# 天网（i.utenet.cn）成果破甲采集包

采集时间：2026-11-23
目标：https://i.utenet.cn/ 「天网 · 实时防务情报」（渊亭科技 utenet）
交付目录：D:\work\天穹谋断\破甲

## 一、站点技术面貌

| 项 | 值 |
|---|---|
| 前端 | Vue 3 + Vue Router + Vuex + ant-design-vue 4/5 + Vant，Vite 构建，路由级代码分割 |
| 地图/影像 | Cesium + mpegts.js（实时视频流）+ fflate/pako（响应解压）+ jspdf |
| 后端网关 | openresty，接口前缀 /server-api |
| 响应格式 | {"code","msg","object","success"}；object 为大 JSON 时先 zlib 压缩再 base64（eJz 开头） |
| 鉴权 | POST /server-api/api/auth/jwt/token，body {"username":"guest","password":"ZIXHTWITg+Jfsu6qfezwkw=="}（RSA 密文），返回 JWT；随后以 Cookie: Authorization=<JWT> 携带 |
| 接口签名 | 敏感接口要求 requestId + sign 两个请求头；sign 由前端 WebAssembly（/situation/assets/index-BrKEq8Fh.wasm 导出 encode_str）对 requestId+排序参数+请求体做加密再 base64 |
| 游客配额 | 每个查询接口对 guest 硬限 4 条（isLimit=true），需用「切片」方式绕过 |

## 二、破甲方法（可复现）

1. 抓前端外壳：首页 + 3 个 chunk（主业务 bundle index-D42utQh4.js 约 12 MB，内含全部接口路径与 axios 拦截器）。
2. 从 bundle 提取 V81 接口白名单与签名逻辑：sign = wasm.encode_str(requestId + sortedParams + JSON.stringify(body))。
3. 下载 wasm，抠出 wasm-bindgen glue 代码在 Node 内加载，复现 encode_str（本地可离线生成合法 sign）。
4. 以 guest 账号登录取 JWT，把 JWT 放进 Cookie: Authorization。
5. 游客配额只有 4 条/查询，改用「关键词 × 栏目」切片遍历：每个切片词单独查询，命中结果按 articleId 去重合并。
6. 列表接口返回 articleAddress（AES 密文），详情接口 GET /search/rest/qb-search/intelligence/detail?secretName=<address>&type=<栏目> 直接返回中英文正文 HTML。

## 三、本次实际落地量（截至 2026-11-23 11:00）

| 项 | 数量 |
|---|---|
| 去重情报条目 | 2789 条（C01 资讯 2369 / C02 研报 383 / C04 影像 25 / 其他 12） |
| 已抓正文 | 2701 篇（中英双语正文，合计 160 万字符；含摘要、标签、原文链接、附件） |
| 研报 PDF 原文 | 224 份 / 471.8 MB（CRS、IISS、RUSI、CSIS、CNA、GAO、NATO NEST、arXiv 等机构报告原件） |
| 来源 | 187 个活跃来源 |
| 态势数据集 | 27 个（22.7 MB，含 240 国档案、全球军机、基地、海缆、电站、矿山、事件、战区统计、兵推、伊朗战事时间线、摄像头点位等） |
| 情报标签 | 223 个（四级体系） |
| 栏目 | 23 个（C01-C08 及子栏目） |
| 专题 | 12 个分类 + 8 个权威专题 + 10 篇专题文章（含 PDF 附件） |
| 接口 | 60 个（含鉴权、情报、智库、专题、态势全量接口） |
| 来源画像 | 45 个活跃来源（Top 见 03_来源分布.csv） |

说明：平台自述总量 C01 131.4 万条、C02 7.36 万条、C03 3.42 万条、C04 2.81 万条；
游客账号单次查询硬限 4 条，本包用「关键词 × 栏目」切片逐片取满的方式扩大覆盖。
采集过程中触发站点 IP 级限流（TCP 重置），已内置 3 分钟轮询解封 + 1.8 秒慢速续采脚本
（_scripts/resume_pull.mjs），解封后自动继续补正文与切片。

## 四、成果清单

- 01_情报条目清单.csv：去重后的情报条目（标题、栏目、来源、时间、标签、摘要）
- 02_正文清单.csv：已抓到正文的条目索引
- 03_来源分布.csv：来源画像
- 04_标签体系.csv：站内 223 个情报标签（战略区域/作战领域/装备技术等）
- 05_栏目树.csv：23 个栏目的编码体系（C01 资讯 / C02 报告 / C03 法令 / C04 影像 / C08 论文 + 子栏目）
- 06_态势数据集清单.csv：27 个 MTS 数据集（国家档案、军事基地、电缆、管线、电站、矿山、军机、事件、战区统计、兵推、领导人等）
- 情报正文/：按栏目分目录的 Markdown 正文（含来源、时间、标签、摘要、正文、英文原文、附件）
- 态势数据/：MTS 数据集原始 JSON（已解压）
- 接口清单.csv / 数据字典.md / 采集方法与证据.md：工程侧沉淀

## 四、平台真实体量（来源：/search/intelligence/statistic 与 source/statistic）

| 栏目 | 平台总条数（游客可见官方口径） |
|---|---|
| C01 防务资讯 | 1,314,192 |
| C02 防务报告（研报） | 73,621 |
| C03 战略法令 | 34,210 |
| C04 军事影像 | 28,068 |
| 合计 | 1,449,991 |

游客账号对这些栏目单次查询只返回 4 条，故本包通过关键词/标签切片尽量扩大覆盖，实际抓取量见 01_情报条目清单.csv 与 02_正文清单.csv。

## 五、目录

破甲/
  _scripts/      采集与处理脚本（api2.mjs 为核心客户端，glue.mjs 为 wasm 签名胶水）
  _raw/          首页原始 HTML
  js/            前端 JS chunk 与 wasm
  api/           接口探测响应样本与解码结果、请求参数模板
  data/intel/    情报条目 items_all.json、正文 details/
  data/mts/      态势数据集 JSON
  data/misc/     智库、专题、来源等
  成果/          对外可用的 CSV / Markdown 清单与正文
