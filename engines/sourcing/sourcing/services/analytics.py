"""聚合分析：看板 KPI 与机会榜。

口径（写死在这里，前后端只认契约字段）：
- 价格带：固定分箱 0-100 / 100-300 / 300-500 / 500-1000 / 1000-2000 / 2000-5000 / 5000+
- 地区：按省份聚合，给 count / avg_price / median / p25 / p75
- est_resale（预计转手价）= 同关键词在售中位价 × 0.9
- margin = est_resale - price - 运费(0) - 佣金(0.01*price) - 退货准备(0.05*price)
- margin_rate = margin / price；< 0.15 不再剔除，而是打上「低利润」旗标
- risk_flags 从描述里规则匹配：预约 / 限店 / 临期 / 不可退
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any, Iterable

from ..core.types import Item, Opportunity, Overview, Region, iso_now
from ..storage import db

RESALE_FACTOR = 0.9
COMMISSION_RATE = 0.01
RETURN_RESERVE_RATE = 0.05
MIN_MARGIN_RATE = 0.15
SHIPPING_COST = 0.0

# 价格带：左闭右开，最后一档无上界
PRICE_BANDS: list[tuple[int, int | None]] = [
    (0, 100),
    (100, 300),
    (300, 500),
    (500, 1000),
    (1000, 2000),
    (2000, 5000),
    (5000, None),
]

# 风险规则：(正则, 旗标)
RISK_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"预约|需预约|预约制"), "预约制"),
    (re.compile(r"限单店|限店|限门店"), "限店"),
    (re.compile(r"临期|快到期|即将到期|近效期"), "临期"),
    (re.compile(r"不可退|不退不换|不退换|不退"), "不可退"),
]

SELLER_URL_TEMPLATES = {
    "xianyu": "https://www.goofish.com/personal?userId={seller_id}",
}


# ---------------------------------------------------------------- 基础统计
def quantile(values: Iterable[float], q: float) -> float | None:
    """线性插值分位数（与 numpy 默认口径一致）。"""
    data = sorted(float(v) for v in values)
    if not data:
        return None
    if len(data) == 1:
        return round(data[0], 2)
    pos = (len(data) - 1) * min(max(q, 0.0), 1.0)
    low = int(pos)
    high = min(low + 1, len(data) - 1)
    frac = pos - low
    return round(data[low] + (data[high] - data[low]) * frac, 2)


def median(values: Iterable[float]) -> float | None:
    return quantile(values, 0.5)


def mean(values: Iterable[float]) -> float | None:
    data = [float(v) for v in values]
    if not data:
        return None
    return round(sum(data) / len(data), 2)


def band_label(low: int, high: int | None) -> str:
    return f"{low}-{high}" if high is not None else f"{low}+"


def price_bands(prices: Iterable[float]) -> list[dict[str, Any]]:
    """价格带分布；只返回有数据的档位，前端画图更干净。"""
    data = [float(p) for p in prices]
    out: list[dict[str, Any]] = []
    for low, high in PRICE_BANDS:
        if high is None:
            count = sum(1 for p in data if p >= low)
        else:
            count = sum(1 for p in data if low <= p < high)
        if count:
            out.append({"band": band_label(low, high), "count": count})
    return out


# ---------------------------------------------------------------- 毛利与评分
def keyword_price_index(items: Iterable[Item]) -> dict[str, list[float]]:
    """关键词 -> 该词下所有在售价格。"""
    index: dict[str, list[float]] = {}
    for item in items:
        if not item.price or item.price <= 0:
            continue
        for keyword in item.keywords or []:
            index.setdefault(keyword, []).append(float(item.price))
    return index


def est_resale(item: Item, index: dict[str, list[float]], platform_prices: list[float]) -> float | None:
    """预计转手价 = 同关键词在售中位价 × 0.9；无关键词时退化到全平台中位价。"""
    prices: list[float] = []
    for keyword in item.keywords or []:
        prices.extend(index.get(keyword, []))
    if not prices:
        prices = platform_prices
    base = median(prices)
    if base is None or base <= 0:
        return None
    return round(base * RESALE_FACTOR, 2)


def margin_fields(price: float | None, resale: float | None) -> tuple[float | None, float | None]:
    """返回 (margin, margin_rate)。"""
    if not price or price <= 0 or not resale:
        return None, None
    margin = resale - price - SHIPPING_COST - COMMISSION_RATE * price - RETURN_RESERVE_RATE * price
    return round(margin, 2), round(margin / price, 4)


def detect_risk_flags(desc: str | None) -> list[str]:
    """描述里的风险规则匹配，去重保序。"""
    text = desc or ""
    flags: list[str] = []
    for pattern, flag in RISK_RULES:
        if pattern.search(text) and flag not in flags:
            flags.append(flag)
    return flags


def score_opportunity(margin_rate: float | None, want_cnt: int | None, flags: list[str]) -> float:
    """0~1 综合分：毛利 60% + 需求热度 25% + 风险扣减 15%。"""
    upside = min(max(margin_rate or 0.0, 0.0), 1.5) / 1.5
    demand = min((want_cnt or 0) / 50.0, 1.0)
    risk = max(0.0, 1.0 - 0.25 * len(flags))
    return round(0.6 * upside + 0.25 * demand + 0.15 * risk, 2)


def _seller_url(platform: str | None, seller_id: str | None) -> str | None:
    if not platform or not seller_id:
        return None
    template = SELLER_URL_TEMPLATES.get(platform)
    return template.format(seller_id=seller_id) if template else None


def rank_items_by_margin(items: list[Item]) -> list[Item]:
    """items 表 margin_desc 排序用：有毛利的按毛利降序，其余保持原序垫后。"""
    priced = [item for item in items if item.price and item.price > 0]
    index = keyword_price_index(items)
    platform_prices = [float(item.price) for item in priced]
    scored: list[tuple[float, Item]] = []
    rest: list[Item] = []
    for item in items:
        if not item.price or item.price <= 0:
            rest.append(item)
            continue
        resale = est_resale(item, index, platform_prices)
        margin, _ = margin_fields(item.price, resale)
        if margin is None:
            rest.append(item)
            continue
        scored.append((margin, item))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored] + rest


# ---------------------------------------------------------------- 契约输出
def overview(platform: str = "xianyu", days: int = 7) -> Overview:
    """GET /api/v1/board/overview 的数据。"""
    days = max(int(days or 7), 1)
    items = db.all_items(platform)
    prices = [float(item.price) for item in items if item.price and item.price > 0]

    # KPI「新增」= 入库时间（first_seen）按日历窗口统计；
    # daily 图 = 挂出时间（gmt_create），否则一次性批量入库会画出假尖峰。
    today = date.today()
    kpi_start = (today - timedelta(days=days - 1)).isoformat()
    new_items = 0
    for item in items:
        seen_day = (item.first_seen or "")[:10]
        if seen_day and seen_day >= kpi_start:
            new_items += 1

    # daily 窗口右端锚定到数据里最新的挂出日（不超过今天）：
    # 采样批次往往集中在某几天挂出，若整窗落在今天之后就全是 0，图会显示为空白。
    listed_days = [(item.gmt_create or "")[:10] for item in items if (item.gmt_create or "").strip()]
    end_day = today
    if listed_days:
        try:
            latest = date.fromisoformat(max(listed_days))
        except ValueError:
            latest = today
        if latest < today:
            end_day = latest
    start_day = end_day - timedelta(days=days - 1)
    daily_counts: dict[str, int] = {(start_day + timedelta(days=i)).isoformat(): 0 for i in range(days)}
    for item in items:
        listed_day = (item.gmt_create or "")[:10]
        if listed_day in daily_counts:
            daily_counts[listed_day] += 1

    # 地区分布
    region_prices: dict[str, list[float]] = {}
    for item in items:
        prov = (item.prov or "").strip()
        if not prov:
            continue
        region_prices.setdefault(prov, [])
        if item.price and item.price > 0:
            region_prices[prov].append(float(item.price))
    regions = [
        Region(
            prov=prov,
            count=sum(1 for item in items if (item.prov or "").strip() == prov),
            avg_price=mean(values),
            median=median(values),
            p25=quantile(values, 0.25),
            p75=quantile(values, 0.75),
        )
        for prov, values in region_prices.items()
    ]
    regions.sort(key=lambda region: (region.count, region.prov), reverse=True)

    return Overview(
        platform=platform,
        total_items=len(items),
        new_items_7d=new_items,
        total_sellers=db.count_sellers(platform),
        median_price=median(prices),
        avg_price=mean(prices),
        price_bands=price_bands(prices),
        regions=regions,
        daily=[{"date": day, "new_items": count} for day, count in sorted(daily_counts.items())],
        updated_at=iso_now(),
    )


def opportunities(platform: str = "xianyu", limit: int = 20) -> list[Opportunity]:
    """机会榜：不剔除任何有价商品，按 score 降序取前 limit 条。

    利润率仍是 score 的主权重；margin_rate < 0.15 的商品不丢弃，
    而是打上「低利润」旗标，让看板始终有内容、把判断权交给人。
    """
    limit = min(max(int(limit or 20), 1), 200)
    items = db.all_items(platform)
    priced = [item for item in items if item.price and item.price > 0]
    index = keyword_price_index(items)
    platform_prices = [float(item.price) for item in priced]

    rows: list[Opportunity] = []
    for item in priced:
        resale = est_resale(item, index, platform_prices)
        margin, margin_rate = margin_fields(item.price, resale)
        flags = detect_risk_flags(item.desc)
        if margin_rate is None or margin_rate < MIN_MARGIN_RATE:
            flags.append("低利润")
        rows.append(
            Opportunity(
                item_id=item.item_id,
                title=item.title,
                price=item.price,
                est_resale=resale,
                margin=margin,
                margin_rate=margin_rate,
                prov=item.prov,
                city=item.city,
                seller_url=_seller_url(item.platform, item.seller_id),
                item_url=item.url,
                risk_flags=flags,
                # 评分只吃「描述风险」，低利润已经由 margin_weight 体现，避免重复扣分
                score=score_opportunity(margin_rate, item.want_cnt, [f for f in flags if f != "低利润"]),
            )
        )
    rows.sort(key=lambda row: (row.score or 0.0, row.margin if row.margin is not None else -1e18), reverse=True)
    return rows[:limit]


def summary_snapshot(platform: str = "xianyu", days: int = 7) -> dict[str, Any]:
    """CLI 打印用的一页摘要。"""
    board = overview(platform, days)
    data = board.to_dict()
    data["opportunities"] = [row.to_dict() for row in opportunities(platform, limit=5)]
    data["generated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    return data
