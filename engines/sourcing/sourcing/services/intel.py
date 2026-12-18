# -*- coding: utf-8 -*-
"""防务情报流：采集 -> 打标 -> 落库 -> 跨源聚类 -> 供看板。

与货源看板共用 items 表（platform 区分），不新增表、不改契约；
分类结果写进 keywords，主题写进 category_id，前端只读 feed。
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from ..core.news_text import body_text, summary_text
from ..core.taxonomy import countries, entities, tag_item
from . import translate
from ..core.types import Item, iso_now
from ..storage import db

logger = logging.getLogger("sourcing.intel")

# 情报流平台；flights（实时航迹）是状态查询，不进新闻流
INTEL_PLATFORMS: tuple[str, ...] = (
    "defense_news", "telegram", "mastodon", "youtube", "launches", "fchan", "gdelt",
)

MAX_SCAN = 800

# 多信源平台的单轮配额：defense_news 聚合 58 个 RSS，按源数取更多才轮得到低频政府/智库源
_PLATFORM_QUOTA: dict[str, int] = {"defense_news": 240}  # 每轮轮转 200 源 + 余量

# 非 RSS 平台 -> 板块（defense_news 由 feeds.feed_section 按 feed id 定板块）
_PLATFORM_SECTION: dict[str, str] = {
    "flights": "军机",
    "launches": "航天",
    "telegram": "社媒",
    "mastodon": "社媒",
    "youtube": "社媒",
    "fchan": "社媒",
    "gdelt": "实时态势",
}
_STOP = {
    "the", "a", "an", "of", "in", "on", "for", "to", "with", "and", "at", "by", "from",
    "as", "is", "are", "was", "were", "be", "been", "new", "says", "say", "report",
    "reports", "its", "his", "her", "their", "this", "that", "after", "over", "into",
    "us", "uk", "could", "will", "amid", "has", "have", "had", "not", "but", "more",
}


# ------------------------------------------------------------------ 时间
def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    raw = str(value).strip()
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.astimezone()
        return dt
    except ValueError:
        return None


def _iso(dt: datetime | None) -> str | None:
    return dt.astimezone().isoformat(timespec="seconds") if dt else None


# ------------------------------------------------------------------ 聚类
def _tokens(text: str | None) -> frozenset[str]:
    norm = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", " ", (text or "").lower())
    return frozenset(w for w in norm.split() if len(w) > 2 and w not in _STOP)


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / (len(a) + len(b) - inter)


def cluster(items: list[dict[str, Any]], *, threshold: float = 0.42,
            window_hours: int = 48) -> list[dict[str, Any]]:
    """同事件合并：标题词集 Jaccard + 时间窗，并查集分组。"""
    parent = list(range(len(items)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    toks = [_tokens(it.get("title")) for it in items]
    times = [it.get("_dt") for it in items]
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            ti, tj = times[i], times[j]
            if ti and tj and abs((ti - tj).total_seconds()) > window_hours * 3600:
                continue
            if _jaccard(toks[i], toks[j]) >= threshold:
                union(i, j)

    groups: dict[int, list[int]] = defaultdict(list)
    for idx in range(len(items)):
        groups[find(idx)].append(idx)

    for root, members in groups.items():
        cluster_id = items[root].get("item_id") or f"c{root}"
        sources = {items[m].get("source") for m in members if items[m].get("source")}
        for m in members:
            items[m]["cluster_id"] = cluster_id
            items[m]["cluster_size"] = len(members)
            items[m]["cluster_sources"] = sorted(sources)
    return items


# ------------------------------------------------------------------ 采集
def collect(*, per_platform: int = 15, platforms: Iterable[str] | None = None) -> dict[str, Any]:
    """从各情报平台抓一批最新条目，打标后落库。"""
    from ..core import registry  # 延迟导入，绕开 core -> adapters

    names = tuple(platforms or INTEL_PLATFORMS)
    report: dict[str, Any] = {"started": iso_now(), "platforms": [], "items": 0, "translated": 0}
    for name in names:
        row: dict[str, Any] = {"platform": name, "fetched": 0, "created": 0, "updated": 0, "error": None}
        try:
            adapter = registry.get(name)
            quota = _PLATFORM_QUOTA.get(name, per_platform)
            result = adapter.search(None, 1, quota)
            items = result.items[:quota]  # 多标签源会返回更多，统一截断保证各源配额公平
            row["fetched"] = len(items)
            if items:
                for it in items:
                    tag = tag_item(it.title, it.desc)
                    extra = [tag["category"], tag["topic"], *tag["countries"], *tag["models"]]
                    merged: list[str] = []
                    for word in list(it.keywords or []) + extra:
                        if word and word not in merged:
                            merged.append(str(word))
                    it.keywords = merged[:16]
                    it.category_id = str(tag["topic"])
                counters = db.write_batch(items, [], record_prices=False)
                row["created"] = counters.get("created", 0)
                row["updated"] = counters.get("updated", 0)
                report["items"] += len(items)
                try:  # 汉化：失败不阻断采集，原文照常入库
                    row["translated"] = translate.warm(items)
                    report["translated"] += row["translated"]
                except Exception as exc:
                    row["translated"] = 0
                    logger.warning("汉化 %s 失败: %s", name, exc)
        except Exception as exc:  # 单平台失败不影响其他
            row["error"] = f"{type(exc).__name__}: {exc}"
            logger.warning("采集 %s 失败: %s", name, row["error"])
        report["platforms"].append(row)
    report["finished"] = iso_now()
    return report


# ------------------------------------------------------------------ 读取
def _scan(hours: int) -> list[dict[str, Any]]:
    placeholders = ",".join("?" for _ in INTEL_PLATFORMS)
    with db.session() as conn:
        rows = conn.execute(
            f"SELECT * FROM items WHERE platform IN ({placeholders}) "
            "ORDER BY COALESCE(gmt_create, first_seen) DESC LIMIT ?",
            (*INTEL_PLATFORMS, MAX_SCAN),
        ).fetchall()

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=max(hours, 1))
    out: list[dict[str, Any]] = []
    for row in rows:
        item = Item.from_row(row)
        dt = _parse_time(item.gmt_create) or _parse_time(item.first_seen)
        if dt and dt < cutoff:
            continue
        scheduled = bool(dt and dt > now + timedelta(hours=2))
        text = f"{item.title or ''} {item.desc or ''}"
        desc = item.desc
        title = item.title or ""
        # 社媒标题常为正文开头；保留完整段落，避免从半句话开始。
        content = body_text(desc, titles=(title,))
        desc = summary_text(content.split("\n\n", 1)[0]) if content else ""
        tag = tag_item(item.title, desc)
        # 4chan 版聊噪声：既没分类也没装备型号的直接丢掉
        if item.platform == "fchan" and tag["category"] == "综合情报" and not tag["models"]:
            continue
        # Mastodon 标签时间线混着体育/娱乐贴：没有军事词也没有装备型号的丢掉（只看国家不够）
        if item.platform == "mastodon" and not tag["hits"] and not tag["models"]:
            continue
        section = "实时态势"
        if item.platform == "defense_news":
            try:
                from ..adapters.feeds import feed_section
                section = feed_section(item.seller_id)
            except Exception:
                section = "实时态势"
        else:
            section = _PLATFORM_SECTION.get(item.platform, "实时态势")
        out.append({
            "item_id": item.item_id,
            "platform": item.platform,
            "title": item.title,
            "desc": desc,
            "url": item.url,
            "source": item.seller_nickname or item.seller_id or item.platform,
            "time": _iso(dt) or item.first_seen,
            "category": tag["category"],
            "topic": tag["topic"],
            "section": section,
            "countries": countries(text),
            "models": entities(text),
            "pics": item.pics[:2],
            "scheduled": scheduled,
            "content_ready": bool(desc),
            "_dt": dt,
        })
    # 已发生的按时间倒序在前，未来待发生的（发射计划）按时间正序附在后面
    past = [it for it in out if not it["scheduled"]]
    future = [it for it in out if it["scheduled"]]
    past.sort(key=lambda it: it.get("time") or "", reverse=True)
    future.sort(key=lambda it: it.get("time") or "")
    return (past + future)[:MAX_SCAN]


def feed(*, hours: int = 72, category: str | None = None, topic: str | None = None,
         section: str | None = None, keyword: str | None = None, limit: int = 60, grouped: bool = True, include_leads: bool = False) -> dict[str, Any]:
    """情报流。grouped=True 时同一事件只出一条，标 cluster_size。section 按板块过滤。"""
    rows = _scan(hours)
    if not include_leads:
        rows = [row for row in rows if row["content_ready"]]
    if section:
        rows = [r for r in rows if r["section"] == section]
    if category:
        rows = [r for r in rows if r["category"] == category]
    if topic:
        rows = [r for r in rows if r["topic"] == topic]
    if keyword:
        needle = keyword.lower()
        rows = [r for r in rows if needle in f"{r['title']} {r['desc']}".lower()]

    # 汉化：只读缓存，不在请求路径上发翻译请求
    zh = translate.zh_map([r.get("title") for r in rows] + [r.get("desc") for r in rows])
    for row in rows:
        row["title_zh"] = zh.get((row.get("title") or "").strip()[:translate.MAX_CHARS])
        row["desc_zh"] = zh.get((row.get("desc") or "").strip()[:translate.MAX_CHARS])

    rows = cluster(rows)
    if grouped:
        seen: set[str] = set()
        picked: list[dict[str, Any]] = []
        # 同一事件优先展示正文完整的来源，再用时间顺序择优。
        for row in sorted(rows, key=lambda item: not item["content_ready"]):
            cid = row.get("cluster_id") or row["item_id"]
            if cid in seen:
                continue
            seen.add(cid)
            picked.append(row)
        rows = picked

    for row in rows:
        row.pop("_dt", None)
    return {
        "generated_at": iso_now(),
        "hours": hours,
        "total": len(rows),
        "categories": dict(Counter(r["category"] for r in rows)),
        "sections": dict(Counter(r["section"] for r in rows)),
        "items": rows[:limit],
    }


def stats(hours: int = 72) -> dict[str, Any]:
    rows = [row for row in _scan(hours) if row["content_ready"]]
    cluster(rows)
    by_cluster: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_cluster[row.get("cluster_id") or row["item_id"]].append(row)

    zh = translate.zh_map([r["title"] for r in rows])
    top_events = sorted(by_cluster.values(), key=lambda g: (-len(g), -(len(g[0]["title"] or ""))))
    events = []
    for group in top_events[:12]:
        head = group[0]
        events.append({
            "cluster_id": head.get("cluster_id"),
            "title": head["title"],
            "title_zh": zh.get((head.get("title") or "").strip()[:translate.MAX_CHARS]),
            "time": head["time"],
            "category": head["category"],
            "sources": sorted({r["source"] for r in group if r["source"]}),
            "count": len(group),
        })

    return {
        "generated_at": iso_now(),
        "hours": hours,
        "items": len(rows),
        "events": len(by_cluster),
        "by_platform": dict(Counter(r["platform"] for r in rows).most_common()),
        "by_category": dict(Counter(r["category"] for r in rows).most_common()),
        "by_topic": dict(Counter(r["topic"] for r in rows).most_common(10)),
        "models": dict(Counter(m for r in rows for m in r["models"]).most_common(15)),
        "countries": dict(Counter(c for r in rows for c in r["countries"]).most_common(15)),
        "top_events": events,
    }


def sources() -> list[dict[str, Any]]:
    """各平台最近一次入库量与最新时间，给看板做「信源健康」。"""
    placeholders = ",".join("?" for _ in INTEL_PLATFORMS)
    with db.session() as conn:
        rows = conn.execute(
            f"SELECT platform, COUNT(*) AS n, MAX(COALESCE(gmt_create, first_seen)) AS latest "
            f"FROM items WHERE platform IN ({placeholders}) GROUP BY platform",
            INTEL_PLATFORMS,
        ).fetchall()
    got = {row["platform"]: dict(row) for row in rows}
    out = []
    for name in INTEL_PLATFORMS:
        info = got.get(name, {})
        out.append({"platform": name, "items": int(info.get("n") or 0), "latest": info.get("latest")})
    return out


def feeds() -> list[dict[str, Any]]:
    """看板侧栏信源清单：115 个 RSS 源 + 社媒/其他平台，带板块与平台标签。"""
    from ..adapters.feeds import FEEDS

    _label = {
        "telegram": "Telegram", "mastodon": "Mastodon", "youtube": "YouTube",
        "fchan": "4chan", "gdelt": "GDELT", "launches": "航天发射",
    }
    with db.session() as conn:
        rss_rows = conn.execute(
            "SELECT seller_id, COUNT(*) AS n FROM items WHERE platform='defense_news' GROUP BY seller_id"
        ).fetchall()
        plat_rows = conn.execute(
            "SELECT platform, COUNT(*) AS n FROM items GROUP BY platform"
        ).fetchall()
    rss_counts = {row["seller_id"]: int(row["n"] or 0) for row in rss_rows}
    plat_counts = {row["platform"]: int(row["n"] or 0) for row in plat_rows}

    out = [
        {"id": feed.id, "name": feed.name, "section": feed.section, "platform": "RSS",
         "items": rss_counts.get(feed.id, 0)}
        for feed in FEEDS
    ]
    for name in INTEL_PLATFORMS:
        if name == "defense_news":
            continue
        out.append({
            "id": name,
            "name": _label.get(name, name),
            "section": _PLATFORM_SECTION.get(name, "实时态势"),
            "platform": _label.get(name, name),
            "items": plat_counts.get(name, 0),
        })
    out.sort(key=lambda f: (-f["items"], f["name"]))
    return out
