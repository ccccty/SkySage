"""契约数据模型（字段名严格对齐 docs/API_CONTRACT.md，统一 snake_case）。

只做数据承载与序列化，不 import storage / adapters。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Iterable


def iso_now() -> str:
    """本地时区 ISO8601，秒精度，例如 2026-11-12T16:20:00+08:00。"""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def iso_from_ms(value: Any) -> str | None:
    """毫秒时间戳 -> 本地时区 ISO8601；非法或非正值返回 None。"""
    try:
        ms = float(value)
    except (TypeError, ValueError):
        return None
    if ms <= 0:
        return None
    try:
        return datetime.fromtimestamp(ms / 1000.0).astimezone().isoformat(timespec="seconds")
    except (OverflowError, OSError, ValueError):
        return None


def iso_from_text(value: Any) -> str | None:
    """解析 "2025-10-12 18:25:32" 这类本地时间文本 -> ISO8601。"""
    if not isinstance(value, str) or not value.strip():
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(value.strip(), fmt).astimezone()
            return dt.isoformat(timespec="seconds")
        except ValueError:
            continue
    return None


def as_float(value: Any) -> float | None:
    """宽松转 float：None / "" / False / 非法值 -> None。"""
    if value is None or value is False or value == "":
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out


def as_int(value: Any) -> int | None:
    """宽松转 int。"""
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _json_list(value: Any) -> list:
    """SQLite 里存的是 JSON 字符串，读出来转 list。"""
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value:
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return []
        return parsed if isinstance(parsed, list) else []
    return []


@dataclass
class Item:
    """商品/条目，对应契约里的 Item 对象。"""

    item_id: str
    platform: str
    title: str | None = None
    price: float | None = None
    original_price: float | None = None
    desc: str | None = None
    url: str | None = None
    seller_id: str | None = None
    prov: str | None = None
    city: str | None = None
    browse_cnt: int | None = None
    want_cnt: int | None = None
    gmt_create: str | None = None
    first_seen: str | None = None
    last_seen: str | None = None
    pics: list[str] = field(default_factory=list)
    category_id: str | None = None
    keywords: list[str] = field(default_factory=list)
    # 列表接口左连 sellers 补出来的展示字段（详情/搜索里可能为 null）
    seller_nickname: str | None = None
    seller_url: str | None = None

    CONTRACT_FIELDS: tuple[str, ...] = (
        "item_id",
        "platform",
        "title",
        "price",
        "original_price",
        "desc",
        "url",
        "seller_id",
        "prov",
        "city",
        "browse_cnt",
        "want_cnt",
        "gmt_create",
        "first_seen",
        "last_seen",
        "pics",
        "category_id",
        "keywords",
        "seller_nickname",
        "seller_url",
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "platform": self.platform,
            "title": self.title,
            "price": self.price,
            "original_price": self.original_price,
            "desc": self.desc,
            "url": self.url,
            "seller_id": self.seller_id,
            "prov": self.prov,
            "city": self.city,
            "browse_cnt": self.browse_cnt,
            "want_cnt": self.want_cnt,
            "gmt_create": self.gmt_create,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "pics": list(self.pics or []),
            "category_id": self.category_id,
            "keywords": list(self.keywords or []),
            "seller_nickname": self.seller_nickname,
            "seller_url": self.seller_url,
        }

    @classmethod
    def from_row(cls, row: Any) -> "Item":
        data = dict(row)
        return cls(
            item_id=str(data.get("item_id")),
            platform=data.get("platform"),
            title=data.get("title"),
            price=data.get("price"),
            original_price=data.get("original_price"),
            desc=data.get("desc"),
            url=data.get("url"),
            seller_id=data.get("seller_id"),
            prov=data.get("prov"),
            city=data.get("city"),
            browse_cnt=data.get("browse_cnt"),
            want_cnt=data.get("want_cnt"),
            gmt_create=data.get("gmt_create"),
            first_seen=data.get("first_seen"),
            last_seen=data.get("last_seen"),
            pics=_json_list(data.get("pics")),
            category_id=None if data.get("category_id") is None else str(data.get("category_id")),
            keywords=_json_list(data.get("keywords")),
            seller_nickname=data.get("seller_nickname"),
            seller_url=data.get("seller_url"),
        )


@dataclass
class Seller:
    """卖家，对应契约里的 Seller 对象。"""

    seller_id: str
    platform: str
    nickname: str | None = None
    prov: str | None = None
    city: str | None = None
    good_rate: float | None = None
    sold_cnt: int | None = None
    join_years: int | None = None
    item_count: int | None = None
    avg_price: float | None = None
    url: str | None = None
    first_seen: str | None = None
    last_seen: str | None = None

    CONTRACT_FIELDS: tuple[str, ...] = (
        "seller_id",
        "platform",
        "nickname",
        "prov",
        "city",
        "good_rate",
        "sold_cnt",
        "join_years",
        "item_count",
        "avg_price",
        "url",
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "seller_id": self.seller_id,
            "platform": self.platform,
            "nickname": self.nickname,
            "prov": self.prov,
            "city": self.city,
            "good_rate": self.good_rate,
            "sold_cnt": self.sold_cnt,
            "join_years": self.join_years,
            "item_count": self.item_count,
            "avg_price": self.avg_price,
            "url": self.url,
        }

    @classmethod
    def from_row(cls, row: Any) -> "Seller":
        data = dict(row)
        return cls(
            seller_id=str(data.get("seller_id")),
            platform=data.get("platform"),
            nickname=data.get("nickname"),
            prov=data.get("prov"),
            city=data.get("city"),
            good_rate=data.get("good_rate"),
            sold_cnt=data.get("sold_cnt"),
            join_years=data.get("join_years"),
            item_count=data.get("item_count"),
            avg_price=data.get("avg_price"),
            url=data.get("url"),
            first_seen=data.get("first_seen"),
            last_seen=data.get("last_seen"),
        )


@dataclass
class SearchResult:
    """检索结果。契约未固定 search 的包装结构，采用与 /items 一致的翻页形态。"""

    platform: str
    keyword: str | None = None
    page: int = 1
    size: int = 20
    total: int = 0
    items: list[Item] = field(default_factory=list)
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "platform": self.platform,
            "keyword": self.keyword,
            "page": self.page,
            "size": self.size,
            "total": self.total,
            "items": [item.to_dict() for item in self.items],
            "note": self.note,
        }


@dataclass
class Region:
    """地区分布的一行。"""

    prov: str
    count: int
    avg_price: float | None = None
    median: float | None = None
    p25: float | None = None
    p75: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "prov": self.prov,
            "count": self.count,
            "avg_price": self.avg_price,
            "median": self.median,
            "p25": self.p25,
            "p75": self.p75,
        }


@dataclass
class Overview:
    """看板 KPI。"""

    platform: str
    total_items: int = 0
    new_items_7d: int = 0
    total_sellers: int = 0
    median_price: float | None = None
    avg_price: float | None = None
    price_bands: list[dict[str, Any]] = field(default_factory=list)
    regions: list[Region] = field(default_factory=list)
    daily: list[dict[str, Any]] = field(default_factory=list)
    updated_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "platform": self.platform,
            "total_items": self.total_items,
            "new_items_7d": self.new_items_7d,
            "total_sellers": self.total_sellers,
            "median_price": self.median_price,
            "avg_price": self.avg_price,
            "price_bands": [dict(band) for band in self.price_bands],
            "regions": [region.to_dict() for region in self.regions],
            "daily": [dict(day) for day in self.daily],
            "updated_at": self.updated_at,
        }


@dataclass
class Opportunity:
    """机会榜一行。"""

    item_id: str
    title: str | None
    price: float | None
    est_resale: float | None
    margin: float | None
    margin_rate: float | None
    prov: str | None = None
    city: str | None = None
    seller_url: str | None = None
    item_url: str | None = None
    risk_flags: list[str] = field(default_factory=list)
    score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "title": self.title,
            "price": self.price,
            "est_resale": self.est_resale,
            "margin": self.margin,
            "margin_rate": self.margin_rate,
            "prov": self.prov,
            "city": self.city,
            "seller_url": self.seller_url,
            "item_url": self.item_url,
            "risk_flags": list(self.risk_flags),
            "score": self.score,
        }


def items_to_dicts(items: Iterable[Item]) -> list[dict[str, Any]]:
    return [item.to_dict() for item in items]
