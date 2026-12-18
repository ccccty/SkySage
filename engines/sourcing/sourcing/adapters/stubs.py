"""未接入平台（douyin / xiaohongshu / news）的占位适配器。

待接入，接口已预留：契约里的端点、能力位、错误码都已通，
后续只需在新文件里实现 BaseAdapter 的四个方法 + 换掉这里的类，
不需要动 api / services / storage。
"""

from __future__ import annotations

from ..core.errors import PlatformNotSupported
from ..core.registry import register
from ..core.types import SearchResult
from .base import BaseAdapter, FetchOutcome

_PENDING = "待接入，接口已预留"


class _StubAdapter(BaseAdapter):
    """桩：任何抓取动作都直接 501，避免前端拿到假数据。"""

    supports_item = False
    supports_search = False
    supports_seller = False

    def _raise(self) -> None:
        raise PlatformNotSupported(f"{self.label} 未接入（{_PENDING}）")

    def fetch_item(self, item_id: str) -> FetchOutcome:
        self._raise()
        raise AssertionError("unreachable")

    def search(self, keyword: str | None = None, page: int = 1, size: int = 20) -> SearchResult:
        self._raise()
        raise AssertionError("unreachable")

    def fetch_seller(self, seller_id: str, hint_item_id: str | None = None) -> FetchOutcome:
        self._raise()
        raise AssertionError("unreachable")

    def seed_from_recommend(self, item_id: str) -> FetchOutcome:
        self._raise()
        raise AssertionError("unreachable")


@register("douyin")
class DouyinAdapter(_StubAdapter):
    platform = "douyin"
    label = "抖音"
    note = _PENDING


@register("xiaohongshu")
class XiaohongshuAdapter(_StubAdapter):
    platform = "xiaohongshu"
    label = "小红书"
    note = _PENDING


@register("news")
class NewsAdapter(_StubAdapter):
    platform = "news"
    label = "新闻聚合"
    note = _PENDING
