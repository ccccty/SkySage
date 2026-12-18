# API 契约（前后端唯一事实来源）

Base: `http://127.0.0.1:8700`　所有返回 `application/json`，时间统一 ISO8601（本地时区 +08:00）。

## 一、平台能力

`GET /api/v1/platforms`

```json
[{"name":"xianyu","label":"闲鱼","item":true,"search":true,"seller":true,"note":"详情免登录；搜索需登录态"},
 {"name":"baidu","label":"百度热搜","item":false,"search":true,"seller":false,"note":"热搜榜"},
 {"name":"douyin","label":"抖音","item":false,"search":false,"seller":false,"note":"未接入"}]
```

## 二、采集（tikhub 形态）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/{platform}/item/{item_id}` | 单条详情；不存在的平台返回 501 |
| GET | `/api/v1/{platform}/search?keyword=&page=1&size=20` | 列表检索 |
| GET | `/api/v1/{platform}/seller/{seller_id}` | 卖家与其在售 |

**Item**
```json
{"item_id":"985946916806","platform":"xianyu","title":"法国娇兰60分钟金兰护理",
 "price":280.0,"original_price":null,"desc":"...","url":"https://www.goofish.com/item?id=985946916806",
 "seller_id":"...","seller_nickname":"HR国专代购","prov":"江苏","city":"南京","browse_cnt":354,"want_cnt":16,
 "gmt_create":"2026-11-10T12:00:00+08:00","first_seen":"...","last_seen":"...",
 "pics":["https://..."],"category_id":"50023914","keywords":["护理","美容院"]}
```

**Seller**
```json
{"seller_id":"...","platform":"xianyu","nickname":"HR国专代购","prov":"江苏","city":"南京",
 "good_rate":0.98,"sold_cnt":1120,"join_years":9,"item_count":12,"avg_price":268.5,
 "url":"https://www.goofish.com/personal?userId=..."}
```

## 三、看板数据（只读）

| 方法 | 路径 | 返回 |
| --- | --- | --- |
| GET | `/api/v1/board/overview?platform=xianyu&days=7` | KPI + 价格带 + 地区分布 + 每日新增 |
| GET | `/api/v1/items` | 商品分页表 |
| GET | `/api/v1/sellers` | 卖家分页表 |
| GET | `/api/v1/opportunities?limit=20` | 机会榜 |

**overview**
```json
{"platform":"xianyu","total_items":128,"new_items_7d":42,"total_sellers":61,
 "median_price":268.0,"avg_price":301.4,
 "price_bands":[{"band":"0-100","count":3},{"band":"100-300","count":41}, {"band":"300-500","count":52}],
 "regions":[{"prov":"江苏","count":31,"avg_price":288.2,"median":270.0,"p25":180.0,"p75":390.0}],
 "daily":[{"date":"2026-11-11","new_items":12}],
 "_note":"daily 按 items.gmt_create（挂出日期）分箱，不是入库日期；窗口由 days 控制",
 "updated_at":"2026-11-12T16:20:00+08:00"}
```

**items 查询参数**

`platform`(默认 xianyu) · `keyword` · `prov` · `city` · `min_price` · `max_price` ·
`sort`(price_asc|price_desc|newest|margin_desc) · `page`(1) · `size`(20，上限 200)

```json
{"total":128,"page":1,"size":20,"items":[Item, ...]}
```

**sellers 查询参数**：`platform` · `prov` · `sort`(item_count_desc|avg_price_desc|good_rate_desc) · `page` · `size`

```json
{"total":61,"page":1,"size":20,"sellers":[Seller, ...]}
```

**opportunities**
```json
[{"item_id":"...","title":"...","price":180.0,"est_resale":280.0,"margin":76.4,
  "margin_rate":0.42,"prov":"江苏","city":"南京","seller_url":"...","item_url":"...",
  "risk_flags":["预约制","限单店"],"score":0.87}]
```

> 不按利润率做硬过滤：按 score 降序返回 limit 条；利润率低于 15% 的条目在 risk_flags 里带 "低利润"。

## 四、采集触发与运行记录

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/crawl/{platform}` | body: `{"keyword":"美容院护理","pages":1}`；返回 `{"run_id":...}` |
| GET | `/api/v1/runs?limit=20` | 采集记录 |

## 五、错误约定

```json
{"detail":{"code":"platform_not_supported","message":"douyin 未接入","request_id":"..."}}
```

状态码：400 参数错 · 404 资源不存在 · 501 平台未接入 · 502 上游抓取失败 · 429 限流。

## 六、采集中转站（主题聚合）

中转站把各采集流收到一个页面：一页看全部主题的实时盘面，点「进入看板」跳对应看板。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/hub` | 服务状态 + 汇总指标 + 主题卡片 + 最近采集记录 |
| GET | `/`（同 `/hub`） | 中转站页面 |
| GET | `/intel` | 防务情报流看板 |
| GET | `/hot` | 热搜舆情看板（百度实时榜） |

**hub**
```json
{"generated_at":"2026-11-12T22:00:00+08:00",
 "services":[{"id":"api","name":"采集服务","url":"http://127.0.0.1:8700","up":true},
             {"id":"ui","name":"货源前端","url":"http://127.0.0.1:5666","up":true}],
 "totals":{"themes":3,"items":335,"sellers":148,"today":335},
 "themes":[{"id":"sourcing","index":"01","name":"货源采集","en":"GOODS SOURCING","accent":"#f0b429",
   "tagline":"闲鱼美容护理类目的在架货源盘面……","points":["商品明细：价格、省份、卖家与关键词"],
   "entry":"http://127.0.0.1:5666/sourcing/board","entry_label":"进入货源看板",
   "entry_hint":"独立前端 :5666","api":"GET /api/v1/items",
   "status":"running","status_label":"运行中","status_note":"看板在线 · 最近采集 37 分钟前",
   "entry_ready":true,
   "kpis":[{"label":"在架商品","value":"157"},{"label":"卖家","value":"148"},{"label":"今日新增","value":"157"}],
   "channels":[{"name":"xianyu","label":"闲鱼","count":157}],
   "latest":{"iso":"2026-11-12T09:23:06+00:00","label":"37 分钟前","minutes":37},
   "actions":[{"label":"运行记录","method":"GET","href":"/api/v1/runs"}]}],
 "recent_runs":[{"platform":"xianyu","platform_label":"闲鱼","mode":"enrich","status":"success",
   "started_at":"2026-11-12T21:21:14+08:00","finished_at":"2026-11-12T21:23:06+08:00",
   "items_upserted":20,"note":"补全 20/20 条，失败 0 条"}]}
```

- `status` 只有 `running` / `partial` / `idle` / `offline` 四档（中文标签在 `status_label`）；单个主题探测异常时该卡片降级为 `offline`，其余主题照常返回。
- `entry` 允许同源路径（`/intel`、`/hot`）或外站绝对地址（货源看板 :5666）；`entry_ready=false` 时前端把入口按钮置灰并显示 `status_note`。
- `actions` 里 `method=POST` 的项由页面当场触发采集，`GET` 项在新标签打开接口 JSON。
- 新增采集主题：在 `sourcing/sourcing/services/hub.py` 的 `THEMES` 里登记（静态元信息 + `live()` 探测器）并提供看板页，前端不改。

