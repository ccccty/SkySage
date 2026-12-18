# Sourcing 架构说明

建立时间：2026-11-12 ｜ 目标：多平台货源采集 + 闲鱼「美容护理」货源量化看板
形态：仿 tikhub——对外一个统一 API，对内每个平台一个适配器；主核 Scrapling。

## 一、一句话架构

```
        前端（vben，4 屏）               后端（FastAPI :8700）
   board / items / sellers / opp   ←→   /api/v1/{platform}/*  +  /api/v1/board/*
                                              │
                                    ┌─────────┴──────────┐
                                    │   services（管道/分析）│
                                    ├────────────────────┤
                                    │  storage（SQLite）   │
                                    ├────────────────────┤
                                    │ adapters（平台适配器）│
                                    │  xianyu  baidu  ...  │
                                    ├────────────────────┤
                                    │ core（类型/注册/HTTP）│
                                    │   Scrapling 引擎     │
                                    └────────────────────┘
```

采集与展示彻底分离：采集只写库（`crawl`），看板只读库（`board/*`）。看板永远不触发抓取。

## 二、模块边界

| 目录 | 职责 | 不允许做什么 |
| --- | --- | --- |
| `core/` | 类型、注册表、抓取 profile、令牌桶限速、错误 | 不 import adapters |
| `adapters/` | 每平台一个文件，把页面/接口变成 Item/Seller | 不 import 其它适配器、不直接写库 |
| `storage/` | SQLite schema 与读写、聚合查询 | 不发网络请求 |
| `services/` | 采集管道、统计分析、机会评分 | 不做 HTTP 细节 |
| `api/` | FastAPI 路由，只读 storage | 不直接抓取 |
| `config/` | settings.toml（网络/限速）、keywords.yaml（关键词） | — |
| `ui/` | vben 裁剪，只调 API | 不爬取、不改框架包 |

## 三、适配器接口（新增平台的唯一入口）

```python
class BaseAdapter(ABC):
    platform: str
    def capabilities(self) -> dict        # {"item": bool, "search": bool, "seller": bool, "note": str}
    def fetch_item(self, item_id: str) -> Item
    def search(self, keyword: str, page: int = 1, size: int = 20) -> list[Item]
    def fetch_seller(self, seller_id: str) -> Seller
```

**新增一个平台只要五步**：写 `adapters/<name>.py` 继承 BaseAdapter → `@register("name")` → 在 `config/settings.toml` 的 `[platform_profiles]` 里指定网络 profile → 加一个关键词组（可选）→ 重启服务。API 层、存储层、前端都不用改。

## 四、平台接入状态

| 平台 | 状态 | 说明 |
| --- | --- | --- |
| 闲鱼 xianyu | **实装** | 详情走浏览器截获 mtop JSON，免登录；搜索需登录态（P2 做） |
| 百度热搜 baidu | **实装** | 榜单页直连解析，作为"新闻/热点"样例 |
| 抖音 douyin | 留接口 | capabilities 全 False，调用返回 501 |
| 小红书 xiaohongshu | 留接口 | 同上 |
| 新闻 news | 留接口 | 同上，等信源表确定 |

## 五、前端为什么是 vben

1. **数据密集**：货源表是十万行级，vben 自带 vxe-table（虚拟滚动、服务端分页），这是自建或轻模板要自己补的。
2. **量化感**：自带 echarts 插件、卡片化 KPI、深色主题，改配色即可出「看板」质感。
3. **维护性**：198 位贡献者、90 天 100+ 提交、v5 有正式发版——比我上次评估的 shadcn-admin（90 天 0 提交）长期看更稳。
4. **不锁死**：业务代码只加在 `apps/web-antd/src/{views,api,router}`，不改 `packages/**`，以后跟上游同步成本低。

代价：monorepo 体量大（首次 install 上千个包）、要读它的 preferences/stores 体系。所以策略是**最小侵入**——先加路由和页面，不删演示应用。

## 六、编排方式（关于 /ruflo 与 /REA）

- **并行分工用 DSH 原生 Agent Teams**：Lead 定契约与骨架，`backend-dev` 写 `sourcing/sourcing/**`，`frontend-dev` 写 `sourcing/ui/**`，写域不重叠。
- **没有安装 ruflo**：它是给 Claude Code 的 MCP 编排层（npm `ruflo@3.76.0`，2026-11-11 发布）。本项目跑在 DSH 上，MCP 服务不会被加载，装了只是多一层 Node 依赖。借鉴它的**方法**：分层角色（architect/coder/reviewer）、SPARC 阶段化、写域隔离。
- **REA（morluto/rea，MIT，453k★）留给 P2**：它是"用 agent 逆向任何东西"的工具包，正好用于闲鱼搜索接口的 sign 逆向与抖音/小红书的参数生成。当前 P1 用浏览器截获，不需要逆向。

## 七、数据流

```
crawl → adapter (Scrapling) → parse → Item/Seller  → storage.upsert
                                    └→ data/raw/{platform}/{id}.json（原样留档，便于复盘）
board → storage 聚合查询 → overview / opportunities → 前端
```

表：`items`、`sellers`、`price_history`、`runs`、`raw_payloads`。去重键 `item_id`。

## 八、红线

只采公开在售信息；不碰买家隐私与私信；不做自动下单/抢拍；闲鱼限速 0.3 rps（人类水平）；登录态文件只存本地，不进 Git、不进对话、不进数据库。

## 九、当前进度

- [x] 契约 `docs/API_CONTRACT.md`
- [x] 骨架与配置 `config/settings.toml`、`config/keywords.yaml`
- [x] 后端实装：适配器 + 存储 + 聚合 + Starlette API + CLI（31 商品 / 30 卖家 / 百度 51 条）
- [x] 前端四屏：数据展板、商品明细、卖家排行、机会榜单（vben-admin 5.8）
- [x] 端到端验收：四屏 0 console error，截图见 docs/shots
- [ ] P2：闲鱼登录态 + 关键词搜索
- [ ] P2：REA 逆向 mtop sign，走纯 HTTP 提速
