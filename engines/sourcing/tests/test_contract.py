"""契约形状测试：临时 SQLite + Starlette TestClient，全程不联网。

对应 docs/API_CONTRACT.md：字段名、分页信封、错误体、CORS、request_id。
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from sourcing.core.types import Item, Seller, iso_now

ITEM_KEYS = {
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
}

SELLER_KEYS = {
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
}

_state: dict[str, object] = {}


def _setup() -> dict[str, object]:
    """建临时库 + 灌 4 条商品 + 1 个卖家，返回 {"client": TestClient}。"""
    if _state:
        return _state
    tmp = Path(tempfile.mkdtemp(prefix="sourcing-contract-"))
    os.environ["SOURCING_DB"] = str(tmp / "test.db")
    os.environ["SOURCING_RAW_DIR"] = str(tmp / "raw")

    from sourcing.api.app import create_app
    from sourcing.storage import db
    from starlette.testclient import TestClient

    db.init_db()
    stamp = iso_now()
    items = [
        Item(
            item_id="1001",
            platform="xianyu",
            title="美容院护理次卡 5 次",
            price=180.0,
            original_price=300.0,
            desc="预约制，限单店使用，不可退",
            url="https://www.goofish.com/item?id=1001",
            seller_id="s1",
            prov="江苏",
            city="南京",
            browse_cnt=120,
            want_cnt=40,
            gmt_create=stamp,
            first_seen=stamp,
            last_seen=stamp,
            pics=["https://img.example.com/1.jpg"],
            category_id="50023914",
            keywords=["护理", "美容院"],
        ),
        Item(
            item_id="1002",
            platform="xianyu",
            title="院线护理年卡",
            price=990.0,
            desc="可预约，不限店",
            url="https://www.goofish.com/item?id=1002",
            seller_id="s1",
            prov="上海",
            city="上海",
            want_cnt=5,
            first_seen=stamp,
            last_seen=stamp,
            keywords=["护理"],
        ),
        Item(
            item_id="1003",
            platform="xianyu",
            title="小气泡单次体验",
            price=80.0,
            desc="到店即做",
            url="https://www.goofish.com/item?id=1003",
            seller_id="s2",
            prov="江苏",
            city="苏州",
            want_cnt=12,
            first_seen=stamp,
            last_seen=stamp,
            keywords=["护理"],
        ),
        Item(
            item_id="1004",
            platform="xianyu",
            title="热玛吉 900 发",
            price=3200.0,
            desc="临期特价",
            url="https://www.goofish.com/item?id=1004",
            seller_id="s2",
            prov="北京",
            city="北京",
            first_seen=stamp,
            last_seen=stamp,
            keywords=["医美"],
        ),
    ]
    sellers = [
        Seller(
            seller_id="s1",
            platform="xianyu",
            nickname="测试卖家",
            prov="江苏",
            city="南京",
            good_rate=0.98,
            sold_cnt=1120,
            join_years=9,
            item_count=2,
            avg_price=585.0,
            url="https://www.goofish.com/personal?userId=s1",
        )
    ]
    db.write_batch(items, sellers)
    _state["client"] = TestClient(create_app())
    _state["tmp"] = str(tmp)
    return _state


def _client():
    return _setup()["client"]


# ---------------------------------------------------------------- 平台能力
def test_items_status_filter() -> None:
    resp = _client().get("/api/v1/items", params={"status": "all", "size": 10})
    assert resp.status_code == 200 and resp.json()["total"] == 4
    assert _client().get("/api/v1/items", params={"status": "bogus"}).status_code == 400


def test_platforms_contract() -> None:
    resp = _client().get("/api/v1/platforms")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list) and len(data) >= 5
    names = {row["name"] for row in data}
    assert {"xianyu", "baidu", "douyin", "xiaohongshu", "news"} <= names
    for row in data:
        assert set(row) == {"name", "label", "item", "search", "seller", "note"}
    xianyu = next(row for row in data if row["name"] == "xianyu")
    assert xianyu["label"] == "闲鱼"
    assert xianyu["item"] is True and xianyu["seller"] is True
    douyin = next(row for row in data if row["name"] == "douyin")
    assert douyin["item"] is False and douyin["search"] is False and douyin["seller"] is False


# ---------------------------------------------------------------- items 分页
def test_items_pagination_envelope() -> None:
    resp = _client().get("/api/v1/items", params={"platform": "xianyu", "page": 1, "size": 2})
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"total", "page", "size", "items"}
    assert body["total"] == 4 and body["page"] == 1 and body["size"] == 2
    assert len(body["items"]) == 2
    for item in body["items"]:
        assert set(item) == ITEM_KEYS


def test_items_sort_and_filter() -> None:
    client = _client()
    asc = client.get("/api/v1/items", params={"sort": "price_asc", "size": 10}).json()["items"]
    prices = [item["price"] for item in asc if item["price"] is not None]
    assert prices == sorted(prices)
    desc = client.get("/api/v1/items", params={"sort": "price_desc", "size": 10}).json()["items"]
    assert desc[0]["price"] == 3200.0
    margin = client.get("/api/v1/items", params={"sort": "margin_desc", "size": 10})
    assert margin.status_code == 200 and margin.json()["total"] == 4
    filtered = client.get("/api/v1/items", params={"prov": "江苏", "max_price": 500}).json()
    assert filtered["total"] == 2
    by_keyword = client.get("/api/v1/items", params={"keyword": "热玛吉"}).json()
    assert by_keyword["total"] == 1


def test_items_bad_params_400() -> None:
    resp = _client().get("/api/v1/items", params={"sort": "unknown"})
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert detail["code"] == "bad_request" and detail["request_id"]


# ---------------------------------------------------------------- 看板
def test_overview_shape() -> None:
    resp = _client().get("/api/v1/board/overview", params={"platform": "xianyu", "days": 7})
    assert resp.status_code == 200
    body = resp.json()
    for key in (
        "platform",
        "total_items",
        "new_items_7d",
        "total_sellers",
        "median_price",
        "avg_price",
        "price_bands",
        "regions",
        "daily",
        "updated_at",
    ):
        assert key in body
    assert body["platform"] == "xianyu"
    assert body["total_items"] == 4
    assert body["total_sellers"] == 1
    assert isinstance(body["price_bands"], list) and body["price_bands"]
    for band in body["price_bands"]:
        assert set(band) == {"band", "count"}
    assert body["regions"], "地区分布不应为空"
    region = body["regions"][0]
    assert set(region) == {"prov", "count", "avg_price", "median", "p25", "p75"}
    assert region["p25"] is not None and region["median"] is not None and region["p75"] is not None
    assert len(body["daily"]) == 7
    assert set(body["daily"][0]) == {"date", "new_items"}


def test_opportunities_shape() -> None:
    resp = _client().get("/api/v1/opportunities", params={"platform": "xianyu", "limit": 10})
    assert resp.status_code == 200
    rows = resp.json()
    assert isinstance(rows, list) and rows
    # 不再按 margin_rate 过滤：4 件有价商品全部返回，低毛利的用「低利润」旗标提示
    assert len(rows) == 4
    scores = [row["score"] for row in rows]
    assert scores == sorted(scores, reverse=True)
    assert any("低利润" in row["risk_flags"] for row in rows)
    row = rows[0]
    assert set(row) == {
        "item_id",
        "title",
        "price",
        "est_resale",
        "margin",
        "margin_rate",
        "prov",
        "city",
        "seller_url",
        "item_url",
        "risk_flags",
        "score",
    }
    assert row["margin_rate"] >= 0.15
    assert isinstance(row["risk_flags"], list)


def test_sellers_endpoint() -> None:
    resp = _client().get("/api/v1/sellers", params={"platform": "xianyu"})
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"total", "page", "size", "sellers"}
    assert body["total"] == 1
    seller = body["sellers"][0]
    for key in SELLER_KEYS:
        assert key in seller


def test_seller_detail_has_items() -> None:
    resp = _client().get("/api/v1/xianyu/seller/s1")
    assert resp.status_code == 200
    body = resp.json()
    for key in SELLER_KEYS:
        assert key in body
    assert isinstance(body["items"], list) and body["items"]


def test_runs_endpoint() -> None:
    resp = _client().get("/api/v1/runs", params={"limit": 5})
    assert resp.status_code == 200 and isinstance(resp.json(), list)


# ---------------------------------------------------------------- item / search / 错误
def test_items_join_seller_nickname() -> None:
    """列表接口要左连 sellers 给出卖家昵称，前端才能显示人名而不是 seller_id。"""
    body = _client().get("/api/v1/items", params={"size": 10}).json()
    by_id = {item["item_id"]: item for item in body["items"]}
    assert by_id["1001"]["seller_nickname"] == "测试卖家"
    assert by_id["1001"]["seller_url"].endswith("s1")
    # s2 没有登记卖家行，只能是 null
    assert by_id["1003"]["seller_nickname"] is None
    assert by_id["1003"]["seller_url"] is None


def test_item_detail_and_search() -> None:
    client = _client()
    item = client.get("/api/v1/xianyu/item/1001")
    assert item.status_code == 200 and set(item.json()) == ITEM_KEYS
    assert item.json()["title"] == "美容院护理次卡 5 次"

    # 未登录时搜索必须给可读的 400（login_required），不能 500 也不能假装成功。
    # 开发机上可能留着真实登录态（data/state/xianyu_cookies.json），这里显式压成未登录，
    # 否则这条用例的结果会随本机是否扫过码而变。
    from sourcing.adapters.xianyu import XianyuAdapter

    # 取类字典里的 staticmethod 描述符本身，恢复时才能保持「静态方法」语义
    origin_account = XianyuAdapter.__dict__["account_ready"]
    XianyuAdapter.account_ready = staticmethod(lambda: False)
    try:
        search = client.get("/api/v1/xianyu/search", params={"keyword": "护理"})
    finally:
        XianyuAdapter.account_ready = origin_account
    assert search.status_code == 400
    detail = search.json()["detail"]
    assert detail["code"] == "login_required"
    assert "login" in detail["message"]


def test_search_after_login_with_stubbed_mtop() -> None:
    """登录后走 mtop：用替身返回真实结构的搜索响应，校验映射成 Item。"""
    from sourcing.adapters.xianyu import XianyuAdapter

    payload = {
        "api": "mtop.taobao.idlemtopsearch.pc.search",
        "ret": ["SUCCESS::调用成功"],
        "data": {
            "resultList": [
                {
                    "dataItem": {
                        "item": {
                            "main": {
                                "itemId": "777000111222",
                                "title": "美容院护理次卡",
                                "price": "188",
                                "area": "南京",
                                "userNickName": "测试卖家A",
                            }
                        }
                    }
                }
            ],
            "totalCount": 1,
        },
    }
    origin_account = XianyuAdapter.__dict__["account_ready"]
    origin_call = XianyuAdapter._call_mtop
    XianyuAdapter.account_ready = staticmethod(lambda: True)
    XianyuAdapter._call_mtop = lambda self, api, version, data, **kwargs: payload
    try:
        resp = _client().get("/api/v1/xianyu/search", params={"keyword": "护理", "page": 1, "size": 5})
    finally:
        XianyuAdapter.account_ready = origin_account
        XianyuAdapter._call_mtop = origin_call

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 1 and len(body["items"]) == 1
    assert body["platform"] == "xianyu" and body["keyword"] == "护理"
    item = body["items"][0]
    assert item["item_id"] == "777000111222"
    assert item["title"] == "美容院护理次卡"
    assert item["price"] == 188.0
    assert item["city"] == "南京" and item["prov"] == "江苏"
    assert set(item) == ITEM_KEYS


def test_unsupported_platform_501() -> None:
    resp = _client().get("/api/v1/douyin/item/123")
    assert resp.status_code == 501
    detail = resp.json()["detail"]
    assert detail["code"] == "platform_not_supported"
    assert "request_id" in detail and detail["request_id"]

    crawl = _client().post("/api/v1/crawl/douyin", json={"keyword": "x"})
    assert crawl.status_code == 501


def test_item_not_found_404() -> None:
    resp = _client().get("/api/v1/xianyu/item/does-not-exist", params={"live": 0})
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "not_found"


def test_cors_and_request_id_headers() -> None:
    resp = _client().get("/api/v1/platforms", headers={"Origin": "http://127.0.0.1:5173"})
    assert resp.headers.get("access-control-allow-origin") == "*"
    assert resp.headers.get("x-request-id")

    preflight = _client().options(
        "/api/v1/items",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == "*"
