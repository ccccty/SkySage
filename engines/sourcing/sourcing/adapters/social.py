# -*- coding: utf-8 -*-
"""海外社媒适配器：Telegram / Mastodon / YouTube。

三个平台都走 [platform_profiles] 里的 overseas 出口（本机 127.0.0.1:7897 实测可用），
全部免鉴权、免登录，只读公开内容。
"""

from __future__ import annotations

import html as html_lib
import logging
import re
from typing import Any
from xml.etree import ElementTree as ET

from lxml import html as lxml_html

from ..core.http import fetch_static
from ..core.registry import register
from ..core.types import Item, SearchResult
from .base import BaseAdapter, FetchOutcome, RawPayload

logger = logging.getLogger("sourcing.social")

_ATOM = "{http://www.w3.org/2005/Atom}"
_YT = "{http://www.youtube.com/xml/schemas/2015}"
_MEDIA = "{http://search.yahoo.com/mrss/}"
_YT_CHANNEL_RE = re.compile(r'"channelId":"(UC[\w-]{22})"')


def _clean(text: str | None, limit: int = 800) -> str | None:
    if not text:
        return None
    out = re.sub(r"\s+", " ", html_lib.unescape(text)).strip()
    return out[:limit] or None


def _strip_urls(text: str) -> str:
    """社媒正文里的链接、裸域名、话题标签都不进标题，链接本体已经在 item.url 上。"""
    text = re.sub(r"https?://\S*", " ", text)     # 完整链接，或只剩 https:// 的碎片
    text = re.sub(r"\b[\w.-]+\.[a-z]{2,}/\S*", " ", text)  # 裸域名 + 路径（politico.eu/...）
    text = re.sub(r"#\s*[\w\u4e00-\u9fff]+", " ", text)    # 话题标签（含 # News 这种带空格的）
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)          # 删链接后留下的孤立标点
    text = re.sub(r"(\w) ,", r"\1,", text)
    return text.strip()


def _json(resp: Any) -> Any:
    import json
    return json.loads(bytes(resp.body or b"").decode("utf-8", "ignore"))


# ---------------------------------------------------------------- Telegram
@register("telegram")
class TelegramAdapter(BaseAdapter):
    """Telegram 公开频道预览页（t.me/s/<channel>），无需 bot token。"""

    platform = "telegram"
    label = "Telegram"
    note = "公开频道预览 t.me/s/*，免登录；需 overseas 出口（本机代理 7897）"
    supports_item = True
    supports_search = True
    supports_seller = False

    channels: tuple[str, ...] = (
        "rybar", "milinfolive", "intelslava", "militarylandnet",
        "Osinttechnical", "geoconfirmed", "frontelligence",
    )
    cache_ttl = 300

    def __init__(self) -> None:
        self._cache: dict[str, tuple[float, list[Item]]] = {}

    @staticmethod
    def _parse(body: bytes, channel: str) -> list[Item]:
        doc = lxml_html.fromstring(body)
        out: list[Item] = []
        for node in doc.xpath('//div[@data-post]'):
            post = node.get("data-post") or ""
            if "/" not in post:
                continue
            texts = node.xpath('.//div[contains(@class,"tgme_widget_message_text")]')
            text = texts[0].text_content() if texts else ""
            times = node.xpath(".//time/@datetime")
            styles = node.xpath('.//a[contains(@class,"tgme_widget_message_photo_wrap")]/@style')
            pics = []
            for style in styles:
                found = re.search(r"url\('([^']+)'\)", style or "")
                if found:
                    pics.append(found.group(1))
            if not (text or pics):
                continue
            out.append(Item(
                item_id=post,
                platform="telegram",
                title=_clean(text, 120) or f"{channel} 图片消息",
                desc=_clean(text),
                url=f"https://t.me/{post}",
                seller_id=channel,
                seller_nickname=channel,
                gmt_create=(times[0] if times else None),
                pics=pics[:3],
                keywords=[channel],
            ))
        return out

    def _channel_items(self, channel: str, *, force: bool = False) -> list[Item]:
        import time
        cached = self._cache.get(channel)
        if cached and not force and time.time() - cached[0] < self.cache_ttl:
            return cached[1]
        resp = fetch_static(f"https://t.me/s/{channel}", self.platform)
        items = self._parse(bytes(resp.body or b""), channel)
        self._cache[channel] = (time.time(), items)
        return items

    def search(self, keyword: str | None = None, page: int = 1, size: int = 20) -> SearchResult:
        pool: list[Item] = []
        failed: list[str] = []
        for ch in self.channels:
            try:
                pool.extend(self._channel_items(ch))
            except Exception as exc:
                failed.append(ch)
                logger.warning("telegram %s 失败: %s", ch, exc)
        if keyword:
            needle = keyword.lower()
            pool = [it for it in pool if needle in f"{it.title or ''} {it.desc or ''}".lower()]
        pool.sort(key=lambda it: it.gmt_create or "", reverse=True)
        start = (page - 1) * size
        return SearchResult(
            platform=self.platform, keyword=keyword, page=page, size=size,
            total=len(pool), items=pool[start:start + size],
            note=("失败频道: " + ", ".join(failed)) if failed else None,
        )

    def fetch_item(self, item_id: str) -> FetchOutcome:
        post = (item_id or "").strip()
        if not post:
            raise ValueError("item_id 形如 rybar/12345")
        if "https://t.me/" in post:
            post = post.rstrip("/").split("https://t.me/")[-1]
        channel, _, num = post.partition("/")
        resp = fetch_static(f"https://t.me/{channel}/{num}?embed=1", self.platform)
        body = bytes(resp.body or b"")
        items = self._parse(body, channel)
        if not items:
            raise ValueError(f"Telegram 帖子无内容: {post}")
        item = items[0]
        item.item_id = post
        return FetchOutcome(items=[item], raw=[RawPayload(self.platform, post.replace("/", "_"), "detail", body)])

    def fetch_seller(self, seller_id: str, hint_item_id: str | None = None) -> FetchOutcome:
        self._unsupported("频道主页")


# ---------------------------------------------------------------- Mastodon
@register("mastodon")
class MastodonAdapter(BaseAdapter):
    """Mastodon 公共时间线 API（mastodon.social），免 token。"""

    platform = "mastodon"
    label = "Mastodon"
    note = "公共 API /api/v1/timelines/tag/*，免 token；需 overseas 出口"
    supports_item = True
    supports_search = True
    supports_seller = False

    instance = "https://mastodon.social"
    tags: tuple[str, ...] = ("ukraine", "military", "defense")

    @staticmethod
    def _to_item(row: dict[str, Any]) -> Item:
        account = row.get("account") or {}
        # 先按块级标签断行，再删行内标签（不能插空格，否则 <span>https://</span><span>域名</span> 会被拆开）
        raw = str(row.get("content") or "")
        raw = re.sub(r"</p\s*>|<br\s*/?>", " ", raw, flags=re.I)
        raw = re.sub(r"<[^>]+>", "", raw)
        text = re.sub(r"\s+", " ", _strip_urls(html_lib.unescape(raw))).strip()
        media = [m.get("url") for m in (row.get("media_attachments") or []) if m.get("url")]
        return Item(
            item_id=str(row.get("id") or ""),
            platform="mastodon",
            title=_clean(text, 120) or "(无正文)",
            desc=_clean(text),
            url=row.get("url"),
            seller_id=account.get("acct"),
            seller_nickname=account.get("display_name") or account.get("acct"),
            gmt_create=row.get("created_at"),
            pics=media[:3],
            keywords=list(row.get("tags") or []) and [t.get("name") for t in row.get("tags") or [] if t.get("name")] or [],
        )

    def search(self, keyword: str | None = None, page: int = 1, size: int = 20) -> SearchResult:
        # 不传关键词时拉全部预置标签再合并；#osint 信息安噪太多，默认不打
        raw_tags = [keyword] if keyword else list(self.tags)
        tags = []
        for raw in raw_tags:
            tag = re.sub(r"[^0-9A-Za-z_\-]", "", (raw or "").strip().lstrip("#"))
            if tag and tag not in tags:
                tags.append(tag)
        items: list[Item] = []
        failed: list[str] = []
        for tag in tags:
            try:
                resp = fetch_static(f"{self.instance}/api/v1/timelines/tag/{tag}?limit={min(size, 40)}",
                                    self.platform)
                rows = _json(resp)
                items.extend(self._to_item(row) for row in rows if isinstance(row, dict))
            except Exception as exc:
                failed.append(tag)
                logger.warning("mastodon #%s 失败: %s", tag, exc)

        seen: set[str] = set()
        unique: list[Item] = []
        for item in items:
            if item.item_id in seen:
                continue
            seen.add(item.item_id)
            unique.append(item)
        unique.sort(key=lambda it: it.gmt_create or "", reverse=True)
        note = "tags=" + ",".join("#" + t for t in tags)
        if failed:
            note += " 失败:" + ",".join(failed)
        return SearchResult(platform=self.platform, keyword=keyword, page=page, size=size,
                            total=len(unique), items=unique, note=note)

    def fetch_item(self, item_id: str) -> FetchOutcome:
        sid = (item_id or "").strip().rstrip("/").split("/")[-1]
        resp = fetch_static(f"{self.instance}/api/v1/statuses/{sid}", self.platform)
        row = _json(resp)
        item = self._to_item(row)
        return FetchOutcome(items=[item], raw=[RawPayload(self.platform, sid, "detail", bytes(resp.body or b""))])

    def fetch_seller(self, seller_id: str, hint_item_id: str | None = None) -> FetchOutcome:
        self._unsupported("账号时间线")


# ---------------------------------------------------------------- YouTube
@register("youtube")
class YoutubeAdapter(BaseAdapter):
    """YouTube 频道 RSS（feeds/videos.xml），免 API key。"""

    platform = "youtube"
    label = "YouTube"
    note = "频道 Atom feed，免 API key；需 overseas 出口"
    supports_item = True
    supports_search = True
    supports_seller = False

    handles: tuple[str, ...] = ("TaskandPurpose", "USNavalInstitute", "DefenseUpdates", "BreakingDefense", "NavalNews")
    cache_ttl = 900

    def __init__(self) -> None:
        self._channel_ids: dict[str, str] = {}
        self._cache: dict[str, tuple[float, list[Item]]] = {}

    def _resolve(self, handle: str) -> str | None:
        if handle in self._channel_ids:
            return self._channel_ids[handle]
        try:
            resp = fetch_static(f"https://www.youtube.com/@{handle}", self.platform)
            text = bytes(resp.body or b"").decode("utf-8", "ignore")
            found = _YT_CHANNEL_RE.search(text)
            if found:
                self._channel_ids[handle] = found.group(1)
                return found.group(1)
        except Exception as exc:
            logger.warning("youtube 频道解析失败 %s: %s", handle, exc)
        return None

    def _feed_items(self, handle: str, *, force: bool = False) -> list[Item]:
        import time
        cached = self._cache.get(handle)
        if cached and not force and time.time() - cached[0] < self.cache_ttl:
            return cached[1]
        cid = self._resolve(handle)
        if not cid:
            return []
        resp = fetch_static(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}", self.platform)
        root = ET.fromstring(bytes(resp.body or b""))
        items: list[Item] = []
        for entry in root.findall(f"{_ATOM}entry"):
            vid = entry.findtext(f"{_YT}videoId") or ""
            title = entry.findtext(f"{_ATOM}title") or ""
            published = entry.findtext(f"{_ATOM}published")
            group = entry.find(f"{_MEDIA}group")
            desc = None
            thumb = None
            if group is not None:
                desc = group.findtext(f"{_MEDIA}description")
                th = group.find(f"{_MEDIA}thumbnail")
                thumb = th.get("url") if th is not None else None
            if not vid:
                continue
            items.append(Item(
                item_id=f"{handle}/{vid}",
                platform="youtube",
                title=title[:300] or vid,
                desc=_clean(desc),
                url=f"https://www.youtube.com/watch?v={vid}",
                seller_id=handle,
                seller_nickname=handle,
                gmt_create=published,
                pics=[thumb] if thumb else [],
                keywords=[handle],
            ))
        self._cache[handle] = (time.time(), items)
        return items

    def search(self, keyword: str | None = None, page: int = 1, size: int = 20) -> SearchResult:
        pool: list[Item] = []
        for handle in self.handles:
            try:
                pool.extend(self._feed_items(handle))
            except Exception as exc:
                logger.warning("youtube %s 失败: %s", handle, exc)
        if keyword:
            needle = keyword.lower()
            pool = [it for it in pool if needle in f"{it.title or ''} {it.desc or ''}".lower()]
        pool.sort(key=lambda it: it.gmt_create or "", reverse=True)
        start = (page - 1) * size
        return SearchResult(platform=self.platform, keyword=keyword, page=page, size=size,
                            total=len(pool), items=pool[start:start + size])

    def fetch_item(self, item_id: str) -> FetchOutcome:
        raw = (item_id or "").strip()
        if raw.startswith("http"):
            vid = raw.split("v=")[-1].split("&")[0]
            handle = ""
        else:
            handle, _, vid = raw.partition("/")
        url = f"https://www.youtube.com/watch?v={vid}"
        resp = fetch_static(url, self.platform)
        body = bytes(resp.body or b"")
        text = body.decode("utf-8", "ignore")
        m = re.search(r'<meta name="title" content="([^"]+)"', text)
        d = re.search(r'<meta name="description" content="([^"]*)"', text)
        item = Item(item_id=raw, platform=self.platform, title=(m.group(1) if m else vid)[:300],
                    desc=_clean(d.group(1)) if d else None, url=url,
                    seller_id=handle or None, seller_nickname=handle or None)
        return FetchOutcome(items=[item], raw=[RawPayload(self.platform, vid, "detail", body)])

    def fetch_seller(self, seller_id: str, hint_item_id: str | None = None) -> FetchOutcome:
        self._unsupported("频道主页")
