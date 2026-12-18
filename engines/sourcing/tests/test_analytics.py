"""聚合口径测试：分位、价格带、毛利公式、风险旗标、评分。"""

from __future__ import annotations

from sourcing.core.types import Item
from sourcing.services import analytics


def test_quantile_matches_numpy_style() -> None:
    values = [1, 2, 3, 4]
    assert analytics.quantile(values, 0.5) == 2.5
    assert analytics.quantile(values, 0.25) == 1.75
    assert analytics.quantile(values, 0.75) == 3.25
    assert analytics.quantile([], 0.5) is None
    assert analytics.median([10]) == 10.0


def test_price_bands_bins() -> None:
    prices = [50, 100, 299, 300, 999, 1000, 2600, 9000]
    bands = {row["band"]: row["count"] for row in analytics.price_bands(prices)}
    assert bands["0-100"] == 1
    assert bands["100-300"] == 2
    assert bands["300-500"] == 1
    assert bands["500-1000"] == 1
    assert bands["1000-2000"] == 1
    assert bands["2000-5000"] == 1
    assert bands["5000+"] == 1


def test_margin_formula() -> None:
    # margin = est_resale - price - 0 - 0.01*price - 0.05*price
    margin, rate = analytics.margin_fields(180.0, 280.0)
    assert margin == 89.2
    assert rate == 0.4956
    assert analytics.margin_fields(None, 280.0) == (None, None)
    assert analytics.margin_fields(0, 280.0) == (None, None)


def test_risk_flag_rules() -> None:
    flags = analytics.detect_risk_flags("预约成功后不退不换，限单店使用，临期特价")
    assert flags == ["预约制", "限店", "临期", "不可退"]
    assert analytics.detect_risk_flags("全国可约，当天可用") == []
    assert analytics.detect_risk_flags(None) == []
    # 去重：同一旗标只出现一次
    assert analytics.detect_risk_flags("不可退，不退不换") == ["不可退"]


def test_est_resale_uses_keyword_median() -> None:
    items = [
        Item(item_id="1", platform="xianyu", price=100.0, keywords=["护理"]),
        Item(item_id="2", platform="xianyu", price=200.0, keywords=["护理"]),
        Item(item_id="3", platform="xianyu", price=900.0, keywords=["医美"]),
    ]
    index = analytics.keyword_price_index(items)
    assert index["护理"] == [100.0, 200.0]
    target = items[0]
    # 护理中位价 150 × 0.9 = 135
    assert analytics.est_resale(target, index, [100.0, 200.0, 900.0]) == 135.0
    # 没关键词的商品退化为全平台中位价 200 × 0.9 = 180
    orphan = Item(item_id="4", platform="xianyu", price=50.0)
    assert analytics.est_resale(orphan, index, [100.0, 200.0, 900.0]) == 180.0


def test_score_bounds() -> None:
    assert 0.0 <= analytics.score_opportunity(0.42, 30, []) <= 1.0
    assert analytics.score_opportunity(2.0, 1000, []) == 1.0
    risky = analytics.score_opportunity(0.42, 30, ["预约制", "限店"])
    clean = analytics.score_opportunity(0.42, 30, [])
    assert risky < clean
