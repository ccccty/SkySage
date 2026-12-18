"""解析测试：用本地保存的真实 detail / recommend JSON 样本，不联网。"""

from __future__ import annotations

import json
from pathlib import Path

from sourcing.adapters.xianyu import (
    _decode_json,
    parse_detail,
    parse_good_rate,
    parse_price,
    parse_price_text,
    parse_recommend,
)
from sourcing.core.errors import ParseFailed

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SEED_ID = "985946916806"
NOW = "2026-11-12T16:00:00+08:00"


def _detail_payload() -> dict:
    return _decode_json((FIXTURES / "xianyu_detail.json").read_bytes())


def _recommend_payload() -> dict:
    return json.loads((FIXTURES / "xianyu_recommend.json").read_text(encoding="utf-8"))


def test_decode_json_bytes() -> None:
    payload = _detail_payload()
    assert isinstance(payload, dict)
    assert payload["ret"][0].startswith("SUCCESS")
    assert "itemDO" in payload["data"]


def test_parse_detail_contract_fields() -> None:
    outcome = parse_detail(_detail_payload(), now=NOW, item_id_hint=SEED_ID)
    assert len(outcome.items) == 1
    item = outcome.items[0]
    assert item.item_id == SEED_ID
    assert item.platform == "xianyu"
    assert item.title == "法国娇兰60分钟金兰护理"
    assert item.price == 280.0
    assert item.original_price is None  # originalPrice 是 "0"，视为无原价
    assert item.browse_cnt and item.browse_cnt > 300
    assert item.want_cnt == 16
    assert item.city == "南京" and item.prov == "江苏"
    assert item.category_id == "50023914"
    assert len(item.pics) == 5 and item.pics[0].startswith("http")
    assert item.gmt_create and item.gmt_create.startswith("2025-10-12")
    assert item.seller_id == "2441886580"
    assert item.first_seen == NOW and item.last_seen == NOW
    assert item.keywords, "关键词不应为空"
    assert set(item.to_dict()) == set(item.CONTRACT_FIELDS)


def test_parse_detail_seller() -> None:
    outcome = parse_detail(_detail_payload(), now=NOW)
    assert len(outcome.sellers) == 1
    seller = outcome.sellers[0]
    assert seller.seller_id == "2441886580"
    assert seller.nickname == "HR国专代购"
    assert seller.prov == "江苏" and seller.city == "南京"
    assert seller.good_rate == 0.98
    assert seller.sold_cnt == 1120
    assert seller.join_years == 9
    assert seller.item_count == 109
    assert seller.avg_price and seller.avg_price > 0
    assert seller.url.endswith("2441886580")
    assert set(seller.to_dict()) == set(seller.CONTRACT_FIELDS)


def test_parse_detail_with_seller_items() -> None:
    outcome = parse_detail(_detail_payload(), now=NOW, include_seller_items=True)
    assert len(outcome.items) > 1, "detail 里应带卖家在售商品"
    for item in outcome.items[1:]:
        assert item.seller_id == "2441886580"
        assert item.item_id.isdigit()
        assert item.url.startswith("https://www.goofish.com/item?id=")


def test_parse_recommend_cards() -> None:
    outcome = parse_recommend(_recommend_payload(), seed_item_id=SEED_ID, now=NOW)
    assert len(outcome.items) == 8
    ids = [item.item_id for item in outcome.items]
    assert len(set(ids)) == len(ids), "推荐卡需要去重"
    # 样本里第 3 张卡：杭州 200 元（杭州 -> 浙江 有映射）
    known = next(item for item in outcome.items if item.item_id == "969849114859")
    assert known.title == "娇兰60分钟经典焕活护理"
    assert known.price == 200.0
    assert known.city == "杭州" and known.prov == "浙江"
    assert known.url.endswith("969849114859")
    assert known.want_cnt and known.want_cnt > 0
    assert all(item.platform == "xianyu" for item in outcome.items)
    assert outcome.note and SEED_ID in outcome.note


def test_price_and_rate_helpers() -> None:
    assert parse_price({"defaultPrice": False, "soldPrice": "280"}) == 280.0
    assert parse_price({"defaultPrice": 99.5}) == 99.5
    assert parse_price({"defaultPrice": False, "soldPrice": "0"}) is None
    assert parse_price({}) is None
    assert parse_price_text("¥1,150") == 1150.0
    assert parse_price_text("190.00") == 190.0
    assert parse_price_text("1.2万") == 12000.0
    assert parse_price_text(None) is None
    assert parse_good_rate("98%") == 0.98
    assert parse_good_rate(0.995) == 0.995
    assert parse_good_rate(None) is None


def test_failed_ret_raises_parse_failed() -> None:
    payload = {"ret": ["FAIL_SYS_SESSION_EXPIRED::Session过期"], "data": {}}
    try:
        parse_detail(payload)
    except ParseFailed:
        pass
    else:  # pragma: no cover
        raise AssertionError("SESSION_EXPIRED 应抛 ParseFailed")
