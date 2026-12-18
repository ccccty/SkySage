# Sourcing：多平台货源采集与决策系统

一个接口服务多平台（仿 tikhub 的形态），主核 Scrapling，落脚点是闲鱼「美容护理」货源看板。

## 目录

```
sourcing/
├─ config/            settings.toml（网络 profile、限速）、keywords.yaml（关键词表）
├─ docs/              API_CONTRACT.md（前后端契约）
├─ sourcing/          Python 包
│   ├─ core/          类型、注册表、抓取 profile、限速、错误
│   ├─ adapters/      平台适配器：xianyu（实装）、baidu（实装）、douyin/xhs/news（留接口）
│   ├─ storage/       SQLite schema 与读写
│   ├─ services/      采集管道、聚合分析、机会评分
│   ├─ api/           FastAPI 统一 API
│   └─ cli.py         doctor / fetch / crawl / serve
├─ tests/
└─ ui/                前端（vben 裁剪）
```

## 分层原则

1. **适配器隔离**：每个平台一个文件，实现同一套 `BaseAdapter` 方法（`fetch_item` / `search` / `fetch_seller` / `capabilities`）。新增平台只加文件 + 注册，不动其他层。
2. **抓取与解析分离**：`core/http.py` 只管"怎么拿到字节"（直连/代理/浏览器），适配器只管"怎么解析成 Item"。
3. **存储与采集分离**：管道只写库，API 只读库。看板永远不触发抓取（除非显式调用 crawl）。
4. **接口形态统一**：`/api/v1/{platform}/...`，前端不感知平台差异。

## 跑起来

```bat
D:\skill合集\爬虫\Scrapling\.venv\Scripts\python.exe -m sourcing.cli doctor
D:\skill合集\爬虫\Scrapling\.venv\Scripts\python.exe -m sourcing.cli serve --port 8700
```

起服务后从 **采集中转站** 进（一页汇总全部采集主题，点卡片跳对应看板）：

- 中转站 / 情报流 / 热搜榜：http://127.0.0.1:8700/ （同源，`/intel`、`/hot`）
- 货源看板：http://127.0.0.1:5666/sourcing/board （Vben 前端，`bin\run-ui.cmd`）
- 主题注册表：`sourcing/services/hub.py` 的 `THEMES`；新增采集流只加一项 + 一个看板页
