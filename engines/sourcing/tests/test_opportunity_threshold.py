"""机会榜口径：不按 margin_rate 过滤，低利润只打旗标（用临时库端到端验证）。"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


def test_opportunities_no_filter_and_low_margin_flag() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="sourcing-opp-"))
    os.environ["SOURCING_DB"] = str(tmp / "opp.db")
    os.environ["SOURCING_RAW_DIR"] = str(tmp / "raw")

    from sourcing.core.types import Item
    from sourcing.services import analytics
    from sourcing.storage import db

    db.init_db()
    items = [
        # 四件同关键词商品，价格 [190, 200, 330, 60] 中位价 195 -> est_resale 175.5
        Item(item_id="a", platform="xianyu", price=60.0, title="低价捡漏", desc="预约制，不可退", keywords=["护理"]),
        Item(item_id="b", platform="xianyu", price=200.0, title="正常价", keywords=["护理"]),
        Item(item_id="c", platform="xianyu", price=330.0, title="高价", keywords=["护理"]),
        Item(item_id="d", platform="xianyu", price=190.0, title="放弃价", keywords=["护理"]),
    ]
    db.write_batch(items)

    rows = {row.item_id: row for row in analytics.opportunities("xianyu", limit=20)}

    # 全部保留，不再因 margin_rate 不足而剔除
    assert set(rows) == {"a", "b", "c", "d"}
    # 60 元：resale 175.5, margin = 175.5-60-0.6-3 = 111.9, rate 1.865 -> 不是低利润
    assert rows["a"].est_resale == 175.5
    assert rows["a"].risk_flags == ["预约制", "不可退"]
    assert rows["a"].margin_rate > 0.15
    # 190 元：margin = 175.5-190-1.9-9.5 = -25.9 -> 低利润旗标
    assert rows["d"].margin_rate < 0.15
    assert "低利润" in rows["d"].risk_flags
    # 200 / 330 元同样低利润
    assert "低利润" in rows["b"].risk_flags
    assert "低利润" in rows["c"].risk_flags
    # 按 score 降序
    ordered = analytics.opportunities("xianyu", limit=20)
    assert [row.score for row in ordered] == sorted((row.score for row in ordered), reverse=True)
    assert ordered[0].item_id == "a"


def test_opportunities_respects_limit() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="sourcing-opp2-"))
    os.environ["SOURCING_DB"] = str(tmp / "opp2.db")
    os.environ["SOURCING_RAW_DIR"] = str(tmp / "raw")

    from sourcing.core.types import Item
    from sourcing.services import analytics
    from sourcing.storage import db

    db.init_db()
    db.write_batch(
        [Item(item_id=f"i{index}", platform="xianyu", price=100.0 + index, keywords=["护理"]) for index in range(30)]
    )
    rows = analytics.opportunities("xianyu", limit=20)
    assert len(rows) == 20
    assert len(analytics.opportunities("xianyu", limit=200)) == 30
