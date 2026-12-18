# -*- coding: utf-8 -*-
"""防务情报 RSS/Atom 源适配器。

一个平台聚合多个 feed：search 拉全源后本地过滤分页；fetch_item 支持两种入参——
URL（现场抓文章页 og: 元数据）或 feed 内 uid（走内存/磁盘索引定位原文）。

全部 2026-11-12 在本机实测可达（http 直连 / browser 过 Cloudflare）。
"""

from __future__ import annotations

import hashlib
import html as html_lib
import json
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from ..core.config import PROJECT_ROOT
from ..core.http import fetch_static, open_browser
from ..core.registry import register
from ..core.news_text import body_text
from ..core.types import Item, SearchResult
from .base import BaseAdapter, FetchOutcome, RawPayload

logger = logging.getLogger("sourcing.feeds")

_ATOM = "{http://www.w3.org/2005/Atom}"
_RDF = "{http://purl.org/rss/1.0/}"
_ENC = "{http://purl.org/rss/1.0/modules/content/}"
_MEDIA = "{http://search.yahoo.com/mrss/}"


@dataclass(frozen=True)
class Feed:
    id: str
    name: str
    url: str
    mode: str = "http"  # http = curl_cffi 直连；browser = StealthySession 过盾
    ttl: int = 600
    section: str = "实时态势"  # 板块：实时态势/武器动态/军机/舰船/航天/地区局势/专题/社媒


_FEEDS_JSON = PROJECT_ROOT / "config" / "intel_feeds.json"

# 兜底：JSON 缺失/损坏时退回这 20 个内置源（与 intel_feeds.json 保持一致）
_FALLBACK: tuple[Feed, ...] = (
    Feed("defensenews", "Defense News", "https://www.defensenews.com/arc/outboundfeeds/rss/"),
    Feed("defenseone", "Defense One", "https://www.defenseone.com/rss/all/"),
    Feed("militarytimes", "Military Times", "https://www.militarytimes.com/arc/outboundfeeds/rss/"),
    Feed("twz", "The War Zone", "https://www.twz.com/feed"),
    Feed("aviationist", "The Aviationist", "https://theaviationist.com/feed/", section="军机动态"),
    Feed("oryx", "Oryx 装备损失统计", "https://www.oryxspioenkop.com/feeds/posts/default", section="地区局势"),
    Feed("unnews", "UN News", "https://news.un.org/feed/subscribe/en/news/all/rss.xml", section="地区局势"),
    Feed("russianforces", "Russian Forces", "https://russianforces.org/rss.xml", section="地区局势"),
    Feed("vpk", "VPK 俄罗斯军工", "https://vpk.name/rss", section="陆军与军工"),
    Feed("defenceblog", "Defence Blog", "https://defence-blog.com/feed"),
    Feed("armytech", "Army Technology", "https://army-technology.com/feed", section="陆军与军工"),
    Feed("airspaceforces", "Air & Space Forces", "https://airandspaceforces.com/feed", section="军机动态"),
    Feed("insidedefense", "Inside Defense", "https://insidedefense.com/rss.xml", section="智库与评论"),
    Feed("c4isrnet", "C4ISRNET", "https://c4isrnet.com/feed/", section="社媒与网络"),
    Feed("defensescoop", "DefenseScoop", "https://defensescoop.com/feed", section="智库与评论"),
    Feed("aviationweek", "Aviation Week", "https://aviationweek.com/rss.xml", section="军机动态"),
    Feed("mitchell", "Mitchell 航空航天研究所", "https://mitchellaerospacepower.org/feed", section="智库与评论"),
    Feed("mda", "Missile Defense Advocacy", "https://missiledefenseadvocacy.org/feed", section="导弹与航天"),
    Feed("breakingdefense", "Breaking Defense", "https://breakingdefense.com/feed/", mode="browser"),
    Feed("usni", "USNI News", "https://news.usni.org/feed", mode="browser", section="舰船动态"),
)


def _load_feeds() -> tuple[Feed, ...]:
    """从 config/intel_feeds.json 加载信源；新增信源只需往 JSON 里追加。"""
    try:
        data = json.loads(_FEEDS_JSON.read_text("utf-8"))
        feeds = [
            Feed(
                id=str(f["id"]),
                name=str(f["name"]),
                url=str(f["url"]),
                mode=str(f.get("mode", "http")),
                section=str(f.get("section", "实时态势")),
            )
            for f in data.get("feeds", [])
        ]
        if feeds:
            return tuple(feeds)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning("intel_feeds.json 加载失败，退回内置源: %s", exc)
    return _FALLBACK


FEEDS: tuple[Feed, ...] = _load_feeds()


def feed_section(feed_id: str | None) -> str:
    """feed id -> 板块；未知源归「实时态势」。"""
    for feed in FEEDS:
        if feed.id == feed_id:
            return feed.section
    return "实时态势"

_INDEX_PATH = PROJECT_ROOT / "data" / "cache" / "feed_index.json"
_TAG_RE = re.compile(r"<[^>]+>")


def _clean(text: str | None) -> str | None:
    if not text:
        return None
    out = _TAG_RE.sub(" ", html_lib.unescape(text))
    out = re.sub(r"\s+", " ", out).strip()
    return out or None


def _text(el: ET.Element | None) -> str | None:
    if el is None:
        return None
    return (el.text or "").strip() or None


def _first_text(node: ET.Element, names: tuple[str, ...]) -> str | None:
    for name in names:
        found = node.find(name)
        if found is not None and (found.text or "").strip():
            return found.text.strip()
    return None


def _iso(value: str | None) -> str | None:
    if not value:
        return None
    raw = value.strip()
    try:
        return parsedate_to_datetime(raw).astimezone().isoformat(timespec="seconds")
    except (TypeError, ValueError):
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(raw, fmt)
            return dt.astimezone().isoformat(timespec="seconds")
        except ValueError:
            continue
    return None


def _uid(link: str) -> str:
    return hashlib.sha256(link.encode("utf-8")).hexdigest()[:16]


def _feed_body(node: ET.Element, name: str) -> str:
    entry = node.find(name)
    if entry is None:
        return ""
    if len(entry):
        return "\n".join("".join(child.itertext()) for child in entry)
    return entry.text or ""


def parse_feed(body: bytes) -> list[dict[str, Any]]:
    """RSS2.0 / Atom / RDF 统一解析成候选字典。"""
    root = ET.fromstring(body)
    tag = root.tag.split("}")[-1]
    rows: list[dict[str, Any]] = []

    if tag == "feed":  # Atom
        for entry in root.findall(f"{_ATOM}entry"):
            links = entry.findall(f"{_ATOM}link")
            link_el = next((link for link in links if link.get("rel", "alternate") == "alternate"), None)
            link = (link_el.get("href") if link_el is not None else None) or ""
            title = _clean(_first_text(entry, (f"{_ATOM}title",)))
            content = _feed_body(entry, f"{_ATOM}content")
            summary = _feed_body(entry, f"{_ATOM}summary")
            cleaned = body_text(content, titles=(title,)) or body_text(summary, titles=(title,))
            rows.append({
                "title": title,
                "link": link,
                "summary": cleaned,
                "published": _iso(_first_text(entry, (f"{_ATOM}published", f"{_ATOM}updated"))),
            })
        return rows

    channel = root.find("channel") if tag == "rss" else root
    if channel is None:
        return rows
    items = channel.findall("item") if tag == "rss" else channel.findall(f"{_RDF}item")
    for node in items:
        link = _first_text(node, ("link", f"{_RDF}link"))
        title = _clean(_first_text(node, ("title", f"{_RDF}title")))
        candidates = (_feed_body(node, tag) for tag in (f"{_ENC}encoded", "description", "summary"))
        summary = next((text for value in candidates if (text := body_text(value, titles=(title,)))), "")
        pub = _first_text(node, ("pubDate", f"{_ATOM}updated", f"{_RDF}date", "published"))
        rows.append({
            "title": title,
            "link": link,
            "summary": summary,
            "published": _iso(pub),
        })
    return rows


@register("defense_news")
class DefenseNewsAdapter(BaseAdapter):
    """防务新闻聚合：10 个源，全部免鉴权。"""

    platform = "defense_news"
    label = "防务新闻源"
    note = "RSS/Atom 聚合 20 源：Defense News / Defense One / The War Zone / Oryx / CSIS 系 / Air & Space Forces 等"
    supports_item = True
    supports_search = True
    supports_seller = False

    def __init__(self) -> None:
        self._cache: dict[str, tuple[float, list[Item]]] = {}
        self._index: dict[str, str] = self._load_index()
        # 后台预热：浏览器源首拉要过 Cloudflare（约 15s/个），不预热的话首个查询要等 30s
        threading.Thread(target=self._warm, name="feed-warm", daemon=True).start()

    _ROTATE_SIZE = 200
    _rotate_offset = 0

    def _rotation_window(self, keyword: str | None):
        """650 源全量拉一轮太慢：采集路径每轮只取 200 源轮转，约 4 轮覆盖全部；
        用户关键词搜索仍全量（数据量大但只读缓存）。"""
        if keyword or len(FEEDS) <= self._ROTATE_SIZE:
            return FEEDS
        n = len(FEEDS)
        start = type(self)._rotate_offset % n
        window = FEEDS[start:start + self._ROTATE_SIZE]
        if len(window) < self._ROTATE_SIZE:
            window = window + FEEDS[:self._ROTATE_SIZE - len(window)]
        type(self)._rotate_offset = (start + self._ROTATE_SIZE) % n
        return window

    def _warm(self) -> None:
        for feed in FEEDS:
            try:
                self._feed_items(feed)
            except Exception as exc:  # 预热失败不影响后续按需拉取
                logger.info("预热 %s 失败: %s", feed.id, exc)

    # ------------------------------------------------------------ 索引
    @staticmethod
    def _load_index() -> dict[str, str]:
        try:
            return json.loads(_INDEX_PATH.read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_index(self) -> None:
        try:
            _INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
            _INDEX_PATH.write_text(json.dumps(self._index, ensure_ascii=False), "utf-8")
        except OSError as exc:
            logger.warning("feed 索引落盘失败: %s", exc)

    # ------------------------------------------------------------ 抓取
    def _fetch_body(self, feed: Feed) -> bytes:
        if feed.mode == "browser":
            with open_browser(self.platform) as session:
                page = session.fetch(feed.url, wait=1500)
                return bytes(page.body or b"")
        resp = fetch_static(feed.url, self.platform, headers={"Accept": "application/rss+xml, application/xml, text/xml, */*"})
        return bytes(resp.body or b"")

    def _feed_items(self, feed: Feed, *, force: bool = False) -> list[Item]:
        cached = self._cache.get(feed.id)
        if cached and not force and time.time() - cached[0] < feed.ttl:
            return cached[1]

        body = self._fetch_body(feed)
        rows = parse_feed(body)
        items: list[Item] = []
        for row in rows:
            link = (row.get("link") or "").strip()
            title = (row.get("title") or "").strip()
            if not link or not title:
                continue
            uid = _uid(link)
            self._index[uid] = link
            items.append(
                Item(
                    item_id=uid,
                    platform=self.platform,
                    title=title[:300],
                    desc=row.get("summary") or None,
                    url=link,
                    seller_id=feed.id,
                    seller_nickname=feed.name,
                    gmt_create=row.get("published"),
                    keywords=[feed.id, feed.name],
                )
            )
        self._cache[feed.id] = (time.time(), items)
        self._save_index()
        logger.info("feed %s -> %d 条", feed.id, len(items))
        return items

    # ------------------------------------------------------------ 契约
    def search(self, keyword: str | None = None, page: int = 1, size: int = 20) -> SearchResult:
        pool: list[Item] = []
        failed: list[str] = []
        # 并发拉源：http 源受令牌桶约束自然排队，browser 源由 _browser_lock 串行
        feed_list = self._rotation_window(keyword)
        with ThreadPoolExecutor(max_workers=12) as pool_exec:
            futures = {pool_exec.submit(self._feed_items, feed): feed for feed in feed_list}
            for future in as_completed(futures):
                feed = futures[future]
                try:
                    pool.extend(future.result())
                except Exception as exc:  # 单源失败不拖垮整体
                    failed.append(feed.id)
                    logger.warning("feed %s 失败: %s: %s", feed.id, type(exc).__name__, exc)

        if keyword:
            needle = keyword.strip().lower()
            pool = [
                it for it in pool
                if needle in f"{it.title or ''} {it.desc or ''}".lower()
            ]
            pool.sort(key=lambda it: it.gmt_create or "", reverse=True)
        else:
            # 无关键词 = 采集/整版拉取：按源均衡取样（每源取最新，轮询合并），
            # 避免高发帖量的信源挤掉低频政府/智库源
            by_feed: dict[str, list[Item]] = {}
            for it in pool:
                by_feed.setdefault(it.seller_id or "", []).append(it)
            for items in by_feed.values():
                items.sort(key=lambda it: it.gmt_create or "", reverse=True)
            balanced: list[Item] = []
            while by_feed:
                progressed = False
                for feed_id in list(by_feed):
                    bucket = by_feed[feed_id]
                    if bucket:
                        balanced.append(bucket.pop(0))
                        progressed = True
                    else:
                        del by_feed[feed_id]
                if not progressed:
                    break
            pool = balanced
        total = len(pool)
        start = (page - 1) * size
        return SearchResult(
            platform=self.platform,
            keyword=keyword,
            page=page,
            size=size,
            total=total,
            items=pool[start:start + size],
            note=("失败源: " + ", ".join(failed)) if failed else None,
        )

    def fetch_item(self, item_id: str) -> FetchOutcome:
        item_id = (item_id or "").strip()
        url = item_id if item_id.startswith("http") else self._index.get(item_id)
        if not url:
            raise ValueError(f"未知条目 {item_id}（先 search 一次建立索引，或直接传 URL）")

        if item_id.startswith("http"):
            uid = _uid(url)
            self._index[uid] = url
        else:
            uid = item_id

        body = b""
        title = desc = None
        image = None
        published = None
        try:
            resp = fetch_static(url, self.platform)
            body = bytes(resp.body or b"")
            text = body.decode("utf-8", "ignore")
            title = self._meta(text, "og:title") or self._tag(text, "title")
            desc = self._meta(text, "og:description") or self._meta(text, "description")
            image = self._meta(text, "og:image")
            published = _iso(self._meta(text, "article:published_time"))
        except Exception as exc:
            logger.warning("文章页抓取失败 %s: %s", url, exc)

        item = Item(
            item_id=uid,
            platform=self.platform,
            title=(title or url)[:300],
            desc=(desc or "")[:800] or None,
            url=url,
            gmt_create=published,
            pics=[image] if image else [],
        )
        return FetchOutcome(
            items=[item],
            raw=[RawPayload(self.platform, uid, "detail", body)] if body else [],
        )

    def fetch_seller(self, seller_id: str, hint_item_id: str | None = None) -> FetchOutcome:
        self._unsupported("来源列表")

    # ------------------------------------------------------------ 解析辅助
    @staticmethod
    def _meta(text: str, prop: str) -> str | None:
        for pattern in (
            rf'<meta[^>]+property=["\']{re.escape(prop)}["\'][^>]+content=["\']([^"\']+)',
            rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']{re.escape(prop)}["\']',
            rf'<meta[^>]+name=["\']{re.escape(prop)}["\'][^>]+content=["\']([^"\']+)',
        ):
            found = re.search(pattern, text, re.I)
            if found:
                return found.group(1).strip()
        return None

    @staticmethod
    def _tag(text: str, name: str) -> str | None:
        found = re.search(rf"<{name}[^>]*>(.*?)</{name}>", text, re.I | re.S)
        return _clean(found.group(1)) if found else None

    def sources(self) -> list[dict[str, str]]:
        """给前端/文档用的源清单。"""
        return [{"id": f.id, "name": f.name, "url": f.url, "mode": f.mode} for f in FEEDS]
