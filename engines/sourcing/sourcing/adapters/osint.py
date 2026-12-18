# -*- coding: utf-8 -*-
"""开源情报结构化数据：军机动态 / 航天发射 / 4chan / GDELT。

全部免 key：adsb.lol、Launch Library 2、4chan JSON、GDELT DOC 2.0。
"""

from __future__ import annotations

import html as html_lib
import json
import logging
import re
from datetime import datetime
from typing import Any

from ..core.http import fetch_static
from ..core.registry import register
from ..core.news_text import launch_text
from ..core.types import Item, SearchResult, iso_now
from .base import BaseAdapter, FetchOutcome, RawPayload

logger = logging.getLogger("sourcing.osint")

_TAG_RE = re.compile(r"<[^>]+>")


def _clean(text: str | None, limit: int = 800) -> str | None:
    if not text:
        return None
    out = re.sub(r"\s+", " ", _TAG_RE.sub(" ", html_lib.unescape(text))).strip()
    return out[:limit] or None


def _json(resp: Any) -> Any:
    return json.loads(bytes(resp.body or b"").decode("utf-8", "ignore"))


# ---------------------------------------------------------------- 军机动态
@register("flights")
class FlightsAdapter(BaseAdapter):
    """军机实时 ADS-B：adsb.lol /v2/mil（免 key），OpenSky 兜底。"""

    platform = "flights"
    label = "军机动态"
    note = "adsb.lol 军机实时位置 / OpenSky 兜底，免 key"
    supports_item = True
    supports_search = True
    supports_seller = False

    def _mil(self) -> list[dict[str, Any]]:
        resp = fetch_static("https://api.adsb.lol/v2/mil", self.platform)
        return list(_json(resp).get("ac") or [])

    @staticmethod
    def _to_item(row: dict[str, Any]) -> Item:
        hexid = str(row.get("hex") or "")
        callsign = (row.get("flight") or "").strip()
        model = row.get("t") or ""
        lat, lon = row.get("lat"), row.get("lon")
        alt = row.get("alt_baro") or row.get("alt_geom")
        spd = row.get("gs")
        bits = [f"机型 {model}" if model else "", f"高度 {alt}" if alt else "", f"速度 {spd}" if spd else ""]
        if lat is not None and lon is not None:
            bits.insert(0, f"{lat:.3f},{lon:.3f}")
        return Item(
            item_id=hexid or callsign,
            platform="flights",
            title=(callsign or hexid or "未知军机") + (f" · {model}" if model else ""),
            desc=" | ".join([b for b in bits if b]) or None,
            url=f"https://globe.adsbexchange.com/?icao={hexid}",
            seller_id=row.get("ownOp") or row.get("mil") or None,
            seller_nickname=row.get("ownOp") or None,
            gmt_create=iso_now(),
            keywords=[k for k in (model, callsign, row.get("dbFlags")) if k],
        )

    def search(self, keyword: str | None = None, page: int = 1, size: int = 20) -> SearchResult:
        rows = self._mil()
        items = [self._to_item(r) for r in rows]
        if keyword:
            needle = keyword.strip().lower()
            items = [it for it in items if needle in f"{it.title or ''} {it.desc or ''}".lower()]
        items.sort(key=lambda it: it.item_id)
        start = (page - 1) * size
        return SearchResult(platform=self.platform, keyword=keyword, page=page, size=size,
                            total=len(items), items=items[start:start + size],
                            note=f"当前军机 {len(rows)} 架")

    def fetch_item(self, item_id: str) -> FetchOutcome:
        hexid = (item_id or "").strip().lower()
        resp = fetch_static(f"https://api.adsb.lol/v2/hex/{hexid}", self.platform)
        rows = list(_json(resp).get("ac") or [])
        if not rows:
            raise ValueError(f"没有 {hexid} 的实时信号")
        return FetchOutcome(items=[self._to_item(r) for r in rows[:1]],
                            raw=[RawPayload(self.platform, hexid, "detail", bytes(resp.body or b""))])

    def fetch_seller(self, seller_id: str, hint_item_id: str | None = None) -> FetchOutcome:
        self._unsupported("机队")


# ---------------------------------------------------------------- 航天发射
@register("launches")
class LaunchesAdapter(BaseAdapter):
    """Launch Library 2（thespacedevs），免 key。"""

    platform = "launches"
    label = "航天发射"
    note = "Launch Library 2 upcoming，免 key"
    supports_item = True
    supports_search = True
    supports_seller = False

    base = "https://ll.thespacedevs.com/2.2.0/launch"

    @staticmethod
    def _to_item(row: dict[str, Any]) -> Item:
        def _name(value: Any) -> str | None:
            if isinstance(value, dict):
                return value.get("name") or value.get("full_name")
            return value if isinstance(value, str) else None

        rocket = _name(((row.get("rocket") or {}).get("configuration"))) or _name(row.get("launcher"))
        provider = _name(row.get("launch_service_provider")) or _name(row.get("lsp_name"))
        pad = _name(row.get("pad"))
        mission = row.get("mission")
        mission_desc = mission.get("description") if isinstance(mission, dict) else None
        mission_name = mission.get("name") if isinstance(mission, dict) else _name(mission)
        location = _name(row.get("location")) or _name((row.get("pad") or {}).get("location") if isinstance(row.get("pad"), dict) else None)
        image = row.get("image")
        slug = row.get("slug")
        human_url = f"https://spacelaunchnow.me/launch/{slug}/" if slug else (row.get("url") or None)
        mission_label = mission_name or (row.get("name") or "").split("|")[-1].strip()
        narrative = launch_text(mission=mission_label, provider=provider or "", rocket=rocket or "",
                                location=location or "", facility=pad or "", description=mission_desc or "")
        return Item(
            item_id=str(row.get("id") or ""),
            platform="launches",
            title=(row.get("name") or mission_name or "")[:300],
            desc=narrative or None,
            url=human_url,
            seller_id=provider,
            seller_nickname=provider,
            gmt_create=row.get("net"),
            pics=[image] if image else [],
            keywords=[k for k in (rocket, provider, (row.get("status") or {}).get("abbrev")) if k],
        )

    def search(self, keyword: str | None = None, page: int = 1, size: int = 20) -> SearchResult:
        resp = fetch_static(f"{self.base}/upcoming/?limit={min(size, 30)}&mode=list&format=json",
                            self.platform, headers={"Accept": "application/json"})
        rows = list(_json(resp).get("results") or [])
        items = [self._to_item(r) for r in rows]
        if keyword:
            needle = keyword.strip().lower()
            items = [it for it in items if needle in f"{it.title or ''} {it.desc or ''}".lower()]
        return SearchResult(platform=self.platform, keyword=keyword, page=page, size=size,
                            total=len(items), items=items)

    def fetch_item(self, item_id: str) -> FetchOutcome:
        resp = fetch_static(f"{self.base}/{item_id}/?mode=detailed&format=json",
                            self.platform, headers={"Accept": "application/json"})
        row = _json(resp)
        return FetchOutcome(items=[self._to_item(row)],
                            raw=[RawPayload(self.platform, item_id, "detail", bytes(resp.body or b""))])

    def fetch_seller(self, seller_id: str, hint_item_id: str | None = None) -> FetchOutcome:
        self._unsupported("发射服务商")


# ---------------------------------------------------------------- 4chan
@register("fchan")
class FourChanAdapter(BaseAdapter):
    """4chan 公开 JSON：/k/ 武器板、/pol/ 时政板。"""

    platform = "fchan"
    label = "4chan"
    note = "公开 JSON（catalog/thread），免 key；/k/ 与 /pol/"
    supports_item = True
    supports_search = True
    supports_seller = False

    boards: tuple[str, ...] = ("k", "pol")

    @staticmethod
    def _to_item(board: str, thread: dict[str, Any]) -> Item:
        no = thread.get("no")
        subject = html_lib.unescape(thread.get("sub") or "")
        body = _clean(thread.get("com"), 400) or ""
        title = subject or body[:100] or f"/{board}/ #{no}"
        tim, ext = thread.get("tim"), thread.get("ext")
        pics = [f"https://i.4cdn.org/{board}/{tim}{ext}"] if tim and ext else []
        # 用帖子真实时间，不能用抓取时间——否则每次采集都会把它们顶到最前面
        stamp = thread.get("time") or thread.get("last_modified")
        try:
            created = datetime.fromtimestamp(float(stamp)).astimezone().isoformat(timespec="seconds")
        except (TypeError, ValueError, OSError):
            created = iso_now()
        return Item(
            item_id=f"{board}/{no}",
            platform="fchan",
            title=title[:300],
            desc=body or None,
            url=f"https://boards.4chan.org/{board}/thread/{no}",
            seller_id=board,
            seller_nickname=f"/{board}/",
            gmt_create=created,
            pics=pics,
            keywords=[board],
            browse_cnt=int(thread.get("replies") or 0),
            want_cnt=int(thread.get("images") or 0),
        )

    def search(self, keyword: str | None = None, page: int = 1, size: int = 20) -> SearchResult:
        items: list[Item] = []
        for board in self.boards:
            try:
                resp = fetch_static(f"https://a.4cdn.org/{board}/catalog.json", self.platform)
                pages = _json(resp)
                for pg in pages if isinstance(pages, list) else []:
                    for thread in pg.get("threads") or []:
                        if thread.get("sticky"):  # 置顶版规不是情报
                            continue
                        items.append(self._to_item(board, thread))
            except Exception as exc:
                logger.warning("4chan /%s/ 失败: %s", board, exc)
        if keyword:
            needle = keyword.strip().lower()
            items = [it for it in items if needle in f"{it.title or ''} {it.desc or ''}".lower()]
        start = (page - 1) * size
        return SearchResult(platform=self.platform, keyword=keyword, page=page, size=size,
                            total=len(items), items=items[start:start + size])

    def fetch_item(self, item_id: str) -> FetchOutcome:
        board, _, no = (item_id or "").partition("/")
        if not board or not no:
            raise ValueError("item_id 形如 k/12345678")
        resp = fetch_static(f"https://a.4cdn.org/{board}/thread/{no}.json", self.platform)
        posts = list(_json(resp).get("posts") or [])
        if not posts:
            raise ValueError(f"帖子不存在: {item_id}")
        item = self._to_item(board, posts[0])
        item.desc = _clean(" ".join(str(p.get("com") or "") for p in posts[:5]), 1200)
        return FetchOutcome(items=[item], raw=[RawPayload(self.platform, no, "detail", bytes(resp.body or b""))])

    def fetch_seller(self, seller_id: str, hint_item_id: str | None = None) -> FetchOutcome:
        self._unsupported("版面")


# ---------------------------------------------------------------- GDELT
@register("gdelt")
class GdeltAdapter(BaseAdapter):
    """GDELT DOC 2.0 全球新闻检索（免费，5 秒一次限速）。"""

    platform = "gdelt"
    label = "GDELT"
    note = "GDELT DOC 2.0 全球新闻，免 key；上游限制 5 秒/次"
    supports_item = True
    supports_search = True
    supports_seller = False

    base = "https://api.gdeltproject.org/api/v2/doc/doc"

    @staticmethod
    def _to_item(row: dict[str, Any]) -> Item:
        url = row.get("url") or ""
        item_id = re.sub(r"\W+", "", url)[-40:] or url
        return Item(
            item_id=item_id,
            platform="gdelt",
            title=(row.get("title") or url)[:300],
            desc=f"{row.get('domain') or ''} · {row.get('language') or ''} · {row.get('sourcecountry') or ''}".strip(" ·"),
            url=url,
            seller_id=row.get("domain"),
            seller_nickname=row.get("domain"),
            gmt_create=row.get("seendate"),
            pics=[row["socialimage"]] if row.get("socialimage") else [],
            keywords=[k for k in (row.get("domain"), row.get("sourcecountry")) if k],
        )

    def search(self, keyword: str | None = None, page: int = 1, size: int = 20) -> SearchResult:
        query = (keyword or "military").strip()
        url = (f"{self.base}?query={query}&mode=artlist&maxrecords={min(size * page, 75)}"
               f"&timespan=1d&format=json&sort=datedesc")
        try:
            resp = fetch_static(url, self.platform, headers={"Accept": "application/json"})
            rows = list(_json(resp).get("articles") or [])
        except Exception as exc:
            return SearchResult(platform=self.platform, keyword=keyword, page=page, size=size,
                                total=0, items=[], note=f"上游限速或拒绝（5 秒/次）：{type(exc).__name__}")
        items = [self._to_item(r) for r in rows]
        start = (page - 1) * size
        return SearchResult(platform=self.platform, keyword=keyword, page=page, size=size,
                            total=len(items), items=items[start:start + size])

    def fetch_item(self, item_id: str) -> FetchOutcome:
        url = item_id if item_id.startswith("http") else f"https://{item_id}"
        return FetchOutcome(items=[Item(item_id=item_id, platform=self.platform, title=url, url=url)])

    def fetch_seller(self, seller_id: str, hint_item_id: str | None = None) -> FetchOutcome:
        self._unsupported("媒体域名")
