"""适配器基类：所有平台实现同一套方法，接口形态对前端统一。

适配器之间互不 import；core 也不 import 适配器。
抓取 -> 解析 -> 返回契约对象，落库交给 services/pipeline 与 storage。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from ..core.errors import PlatformNotSupported
from ..core.types import Item, SearchResult, Seller


@dataclass
class RawPayload:
    """一次抓取拿到的原始响应；由上层落盘到 data/raw/{platform}/{item_id}.json。"""

    platform: str
    item_id: str | None
    kind: str  # detail / recommend / board
    body: bytes


@dataclass
class FetchOutcome:
    """一次抓取的统一结果包。"""

    items: list[Item] = field(default_factory=list)
    sellers: list[Seller] = field(default_factory=list)
    raw: list[RawPayload] = field(default_factory=list)
    note: str | None = None


class BaseAdapter(ABC):
    """平台适配器抽象。能力位决定 API 是返回数据还是 501。"""

    platform: str = ""
    label: str = ""
    note: str = ""
    supports_item: bool = False
    supports_search: bool = False
    supports_seller: bool = False

    def capabilities(self) -> dict[str, bool]:
        return {
            "item": self.supports_item,
            "search": self.supports_search,
            "seller": self.supports_seller,
        }

    def meta(self) -> dict[str, Any]:
        """GET /api/v1/platforms 的单行。"""
        return {
            "name": self.platform,
            "label": self.label or self.platform,
            **self.capabilities(),
            "note": self.note,
        }

    def _unsupported(self, what: str) -> None:
        raise PlatformNotSupported(f"{self.label or self.platform} 不支持 {what}")

    @abstractmethod
    def fetch_item(self, item_id: str) -> FetchOutcome:
        """单条详情。"""

    @abstractmethod
    def search(self, keyword: str | None = None, page: int = 1, size: int = 20) -> SearchResult:
        """列表检索。"""

    @abstractmethod
    def fetch_seller(self, seller_id: str, hint_item_id: str | None = None) -> FetchOutcome:
        """卖家信息与其在售。hint_item_id 给不了详情入口的平台可用。"""

    def seed_from_recommend(self, item_id: str) -> FetchOutcome:
        """从推荐流批量拿货（当前闲鱼的主要数据来源）。默认不支持。"""
        self._unsupported("推荐流种子采集")

    def enrich_many(self, item_ids: list[str]) -> list[tuple[str, FetchOutcome | None, str | None]]:
        """批量补全详情（默认逐条 fetch_item，单条失败不影响后面）。"""
        results: list[tuple[str, FetchOutcome | None, str | None]] = []
        for item_id in item_ids:
            try:
                results.append((item_id, self.fetch_item(item_id), None))
            except Exception as exc:  # 单条失败继续
                results.append((item_id, None, f"{type(exc).__name__}: {exc}"))
        return results
