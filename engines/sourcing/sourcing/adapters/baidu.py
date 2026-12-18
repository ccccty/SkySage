"""百度热搜榜适配器：静态 HTTP 直连 + CSS 选择器解析。

定位是「新闻/热点」平台的样例实现：验证 Fetcher 直连通道与解析/分页契约，
item_id 用「榜单序号-日期」，例如 3-20261112。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..core.config import extract_keywords
from ..core.errors import FetchFailed, ParseFailed, PlatformNotSupported
from ..core.http import fetch_static
from ..core.registry import register
from ..core.types import Item, SearchResult, as_int, iso_now
from .base import BaseAdapter, FetchOutcome

BOARD_URL = "https://top.baidu.com/board?tab=realtime"
ROW_SELECTOR = ".category-wrap_iQLoo"
TITLE_SELECTOR = ".c-single-text-ellipsis"
HOT_SELECTOR = ".hot-index_1Bl1a"


def _clean(text: Any) -> str:
    return " ".join(str(text or "").split())


def _as_page(source: Any) -> Any:
    """允许直接传 HTML 文本（测试用本地样本），也接受 scrapling Response。"""
    if isinstance(source, (bytes, bytearray, str)):
        from scrapling.parser import Selector

        from ..core.http import silence_scrapling

        silence_scrapling()
        text = bytes(source).decode("utf-8", errors="replace") if isinstance(source, (bytes, bytearray)) else source
        return Selector(text)
    return source


def parse_board(source: Any, *, day: str | None = None, now: str | None = None) -> list[Item]:
    """解析百度热搜榜页面 -> Item 列表（榜单序号 + 日期 作为 item_id）。"""
    page = _as_page(source)
    stamp = now or iso_now()
    day = day or datetime.now().strftime("%Y%m%d")
    try:
        rows = page.css(ROW_SELECTOR)
    except Exception as exc:
        raise ParseFailed(f"百度热搜页面结构异常: {exc}") from exc
    if not rows:
        raise ParseFailed(f"百度热搜未匹配到条目（选择器 {ROW_SELECTOR}）")

    items: list[Item] = []
    for rank, row in enumerate(rows, start=1):
        title_nodes = row.css(TITLE_SELECTOR)
        title = _clean(title_nodes[0].text) if title_nodes else ""
        if not title:
            continue
        hot_nodes = row.css(HOT_SELECTOR)
        hot = as_int(_clean(hot_nodes[0].text).replace(",", "")) if hot_nodes else None
        link_nodes = row.css("a")
        url = None
        for node in link_nodes:
            href = (getattr(node, "attrib", {}) or {}).get("href")
            if href:
                url = href
                break
        items.append(
            Item(
                item_id=f"{rank}-{day}",
                platform="baidu",
                title=title,
                desc=f"百度热搜第 {rank} 位" + (f"，热度 {hot}" if hot else ""),
                url=url,
                browse_cnt=hot,
                first_seen=stamp,
                last_seen=stamp,
                keywords=["热搜", *extract_keywords(title, limit=4)],
            )
        )
    if not items:
        raise ParseFailed("百度热搜条目全部为空")
    return items


@register("baidu")
class BaiduAdapter(BaseAdapter):
    """百度热搜：只做榜单检索，没有单品详情与卖家概念。"""

    platform = "baidu"
    label = "百度热搜"
    note = "热搜实时榜（top.baidu.com/board?tab=realtime）"
    supports_item = False
    supports_search = True
    supports_seller = False

    def fetch_item(self, item_id: str) -> FetchOutcome:
        raise PlatformNotSupported("百度热搜不支持单条详情，请用 /search 或直接看 /items")

    def fetch_seller(self, seller_id: str, hint_item_id: str | None = None) -> FetchOutcome:
        raise PlatformNotSupported("百度热搜没有卖家概念")

    def seed_from_recommend(self, item_id: str) -> FetchOutcome:
        raise PlatformNotSupported("百度热搜没有推荐流种子")

    def search(self, keyword: str | None = None, page: int = 1, size: int = 20) -> SearchResult:
        """抓实时榜，按 keyword 过滤后分页（榜单本身不提供检索）。"""
        response = fetch_static(BOARD_URL, self.platform)
        items = parse_board(response)
        if keyword:
            needle = keyword.strip().lower()
            items = [item for item in items if needle in (item.title or "").lower()]
        total = len(items)
        start = max(page - 1, 0) * size
        return SearchResult(
            platform=self.platform,
            keyword=keyword,
            page=page,
            size=size,
            total=total,
            items=items[start : start + size],
            note="百度热搜实时榜；keyword 为榜单内过滤，不是搜索引擎检索",
        )
