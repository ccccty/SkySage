"""采集中转站：主题注册表 + 实时状态聚合。

分三层：
1. THEMES —— 每个采集主题的静态元信息（名称、定位、入口、采集通道）；
2. _*_live() —— 每个主题的实时探测：只读库里已有数据、探一次依赖服务，不触发采集；
3. snapshot() —— 拼成 /api/v1/hub 的响应体。

前端完全按返回渲染，因此「接一个新的采集流」= 起一个看板页 + 在 THEMES 里加一项，
不用改 api/app.py，也不用改 hub.html。
"""

from __future__ import annotations

import os
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

from ..core import registry
from ..storage import db
from . import intel

# 货源看板是独立的 Vben 前端，默认跑在 5666；换端口时用环境变量覆盖。
UI_URL = os.environ.get("SOURCING_UI_URL", "http://127.0.0.1:5666").rstrip("/")
API_URL = os.environ.get("SOURCING_PUBLIC_URL", "http://127.0.0.1:8700").rstrip("/")

XIANYU = "xianyu"
BAIDU = "baidu"

STATUS_LABELS = {
    "running": "运行中",
    "partial": "部分可用",
    "idle": "待启动",
    "offline": "不可用",
}

# 服务探测结果缓存 8 秒：刷新页面时不至于每次请求都去敲一次前端端口。
_PROBE_TTL = 8.0
_probe_cache: dict[str, tuple[float, bool]] = {}


def probe(url: str, timeout: float = 1.5) -> bool:
    """探一个 HTTP 地址是否活着；结果短期缓存，异常一律按「不可用」处理。"""
    now = time.monotonic()
    hit = _probe_cache.get(url)
    if hit is not None and now - hit[0] < _PROBE_TTL:
        return hit[1]
    ok = False
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 本机端口不走代理
        with opener.open(url, timeout=timeout) as resp:
            ok = 200 <= int(getattr(resp, "status", 200)) < 400
    except Exception:
        ok = False
    _probe_cache[url] = (now, ok)
    return ok


# ---------------------------------------------------------------- 时间小工具
def _parse_ts(value: str | None) -> datetime | None:
    """兼容 '2026-11-12T21:23:06+08:00'、'...Z'、以及 datetime() 产出的裸 UTC。"""
    if not value:
        return None
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp


def _ago(value: str | None) -> dict[str, Any]:
    stamp = _parse_ts(value)
    if stamp is None:
        return {"iso": None, "label": "暂无记录", "minutes": None}
    minutes = int((datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds() // 60)
    minutes = max(0, minutes)
    if minutes < 1:
        label = "刚刚"
    elif minutes < 60:
        label = f"{minutes} 分钟前"
    elif minutes < 1440:
        label = f"{minutes // 60} 小时前"
    else:
        label = f"{minutes // 1440} 天前"
    return {"iso": stamp.isoformat(timespec="seconds"), "label": label, "minutes": minutes}


def _newest(*values: str | None) -> str | None:
    """在若干个时间字符串里取最新的一条（时区不同也能比，统一按 UTC）。"""
    best: str | None = None
    best_stamp: datetime | None = None
    for value in values:
        stamp = _parse_ts(value)
        if stamp is None:
            continue
        if best_stamp is None or stamp > best_stamp:
            best, best_stamp = value, stamp
    return best


def _day_start() -> str:
    """今天 0 点（本机时区）的 ISO 字符串，SQLite 侧会归一化到 UTC 再比较。"""
    midnight = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.isoformat(timespec="seconds")


def _hours_ago(hours: int) -> str:
    """多少小时之前的 ISO 时间戳，配合 db.count_items_since 用。"""
    return (datetime.now().astimezone() - timedelta(hours=hours)).isoformat(timespec="seconds")


def _platform_label(name: str) -> str:
    try:
        for meta in registry.platforms_meta():
            if meta.get("name") == name:
                return str(meta.get("label") or name)
    except Exception:
        pass
    return name


def _channels(pairs: list[tuple[str, int]]) -> list[dict[str, Any]]:
    return [{"name": name, "label": _platform_label(name), "count": count} for name, count in pairs]


# ---------------------------------------------------------------- 主题实时探测
def _sourcing_live() -> dict[str, Any]:
    """闲鱼货源：看板在独立前端，所以除了数据指标还要探一次前端端口。"""
    items = db.count_items(XIANYU)
    sellers = db.count_sellers(XIANYU)
    today = db.count_items_since(_day_start(), (XIANYU,))
    runs = db.list_runs(1, platform=XIANYU)
    last = runs[0] if runs else None
    last_done = _ago((last or {}).get("finished_at") or (last or {}).get("started_at")) if last else None
    latest = _ago(
        _newest(
            db.latest_item_time((XIANYU,)),
            (last or {}).get("finished_at"),
            (last or {}).get("started_at"),
        )
    )
    ui_up = probe(f"{UI_URL}/")

    if ui_up:
        status = "running"
        note = f"看板在线 · 最近采集 {last_done['label']}" if last_done else "看板在线 · 尚无采集记录"
    elif items:
        status = "partial"
        note = "前端未启动，看板打不开；先跑 启动工作台.cmd"
    else:
        status = "idle"
        note = "还没有入库数据，先跑一次 crawl"

    return {
        "status": status,
        "status_note": note,
        "entry_ready": ui_up,
        "latest": latest,
        "kpis": [
            {"label": "在架商品", "value": f"{items:,}"},
            {"label": "卖家", "value": f"{sellers:,}"},
            {"label": "今日新增", "value": f"{today:,}"},
        ],
        "channels": _channels([(XIANYU, items)]),
        "actions": [
            {"label": "运行记录", "method": "GET", "href": "/api/v1/runs"},
        ],
    }


def _intel_live() -> dict[str, Any]:
    """防务情报：数据在同一个服务里，状态只看最近 24 小时的入库量与活跃信源数。"""
    sources = intel.sources()
    active = sum(1 for row in sources if row.get("items"))
    latest = _ago(db.latest_item_time(intel.INTEL_PLATFORMS, field="last_seen"))
    # 只做计数，不调 intel.stats：那里面会跑聚类和标题汉化，
    # 中转站每秒都要能刷新，不能把整条情报流程拖进来。
    items24 = db.count_items_since(_hours_ago(24), intel.INTEL_PLATFORMS)
    total = sum(int(row.get("items") or 0) for row in sources)

    if items24:
        status = "running"
        note = f"{active}/{len(sources)} 个信源有数据 · 24h 入库 {items24} 条"
    elif any(row.get("items") for row in sources):
        status = "idle"
        note = "近 24 小时没有新条目，点「采集一轮」补一次"
    else:
        status = "idle"
        note = "还没有入库数据，点「采集一轮」拉一批"

    return {
        "status": status,
        "status_note": note,
        "entry_ready": True,
        "latest": latest,
        "kpis": [
            {"label": "24h 条目", "value": f"{items24:,}"},
            {"label": "累计条目", "value": f"{total:,}"},
            {"label": "活跃信源", "value": f"{active}/{len(sources)}"},
        ],
        "channels": _channels([(row["platform"], int(row.get("items") or 0)) for row in sources]),
        "actions": [
            {"label": "采集一轮", "method": "POST", "href": "/api/v1/intel/collect?per=15"},
        ],
    }


def _hot_live() -> dict[str, Any]:
    """百度热搜：实时榜按日留档，指标看总量与今日新增。"""
    total = db.count_items(BAIDU)
    today = db.count_items_since(_day_start(), (BAIDU,))
    latest = _ago(db.latest_item_time((BAIDU,), field="last_seen"))
    fresh = latest["minutes"] is not None and latest["minutes"] < 1440
    status = "running" if total and fresh else "idle"
    if not total:
        note = "还没有入库数据，点「采集一轮」拉榜单"
    elif fresh:
        note = f"榜单在线 · {total} 条词条按日留档"
    else:
        note = f"最近一期是 {latest['label']}，已过一天，建议补采"
    return {
        "status": status,
        "status_note": note,
        "entry_ready": True,
        "latest": latest,
        "kpis": [
            {"label": "累计词条", "value": f"{total:,}"},
            {"label": "今日新增", "value": f"{today:,}"},
            {"label": "榜单规模", "value": "50"},
        ],
        "channels": _channels([(BAIDU, total)]),
        "actions": [
            {"label": "采集一轮", "method": "POST", "href": "/api/v1/crawl/baidu"},
        ],
    }


THEMES: tuple[dict[str, Any], ...] = (
    {
        "id": "sourcing",
        "index": "01",
        "name": "货源采集",
        "en": "GOODS SOURCING",
        "accent": "#f0b429",
        "tagline": "闲鱼美容护理类目的在架货源盘面，按关键词与省份切片，量化商品、卖家与价差机会。",
        "points": [
            "商品明细：价格、省份、卖家与关键词",
            "卖家画像：成交口碑与在售规模",
            "机会榜：低价高需的在架商品",
        ],
        "entry": f"{UI_URL}/sourcing/board",
        "entry_label": "进入货源看板",
        "entry_hint": "独立前端 :5666",
        "api": "GET /api/v1/items",
        "live": _sourcing_live,
    },
    {
        "id": "intel",
        "index": "02",
        "name": "防务情报流",
        "en": "DEFENSE INTEL",
        "accent": "#d94b3a",
        "tagline": "八个免鉴权信源的军事动态流，标题与链接入库，同事件跨源归并后按分类、机型与国别打标。",
        "points": [
            "信源：防务新闻 RSS / Telegram / Mastodon / YouTube / GDELT 等",
            "归并：同事件多源合并并计数",
            "标签：分类、机型、国别三维过滤",
        ],
        "entry": "/intel",
        "entry_label": "进入情报看板",
        "entry_hint": "同源 · 标题与链接",
        "api": "GET /api/v1/intel/feed",
        "live": _intel_live,
    },
    {
        "id": "hot",
        "index": "03",
        "name": "热搜舆情",
        "en": "HOT SEARCH",
        "accent": "#4a8fd4",
        "tagline": "百度实时热搜榜按日留档，热度指数排序，用于选题与舆情触发。",
        "points": [
            "榜单：实时榜前 50 条",
            "留档：每期按日期入库，可回溯",
            "热度：热度指数与首次入库时间",
        ],
        "entry": "/hot",
        "entry_label": "进入热搜榜",
        "entry_hint": "同源 · 按日留档",
        "api": "GET /api/v1/items?platform=baidu",
        "live": _hot_live,
    },
)


def _safe_live(theme: dict[str, Any]) -> dict[str, Any]:
    """单个主题探测失败不能拖垮整个中转站：降级为「不可用」并带上原因。"""
    try:
        return dict(theme["live"]())
    except Exception as exc:  # noqa: BLE001 - 中转站必须能显示其他主题
        return {
            "status": "offline",
            "status_note": f"状态探测失败：{type(exc).__name__}: {exc}",
            "entry_ready": False,
            "latest": _ago(None),
            "kpis": [],
            "channels": [],
            "actions": [],
        }


def snapshot() -> dict[str, Any]:
    """中转站全量数据：服务状态 + 汇总指标 + 各主题卡片 + 最近采集记录。"""
    themes: list[dict[str, Any]] = []
    for theme in THEMES:
        live = _safe_live(theme)
        card = {key: value for key, value in theme.items() if key != "live"}
        card.update(live)
        card["status_label"] = STATUS_LABELS.get(live["status"], live["status"])
        themes.append(card)

    runs = [
        {
            "platform": row.get("platform"),
            "platform_label": _platform_label(row.get("platform") or ""),
            "mode": row.get("mode"),
            "status": row.get("status"),
            "started_at": row.get("started_at"),
            "finished_at": row.get("finished_at"),
            "items_upserted": row.get("items_upserted"),
            "note": row.get("note"),
        }
        for row in db.list_runs(6)
    ]

    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "services": [
            {"id": "api", "name": "采集服务", "url": API_URL, "up": True},
            {"id": "ui", "name": "货源前端", "url": UI_URL, "up": probe(f"{UI_URL}/")},
        ],
        "totals": {
            "themes": len(THEMES),
            "items": db.count_items(),
            "sellers": db.count_sellers(),
            "today": db.count_items_since(_day_start()),
        },
        "themes": themes,
        "recent_runs": runs,
    }


__all__ = ["snapshot", "probe", "THEMES", "UI_URL", "API_URL"]
