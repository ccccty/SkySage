"""状态字段 / 调度器 / 登录态守卫的测试（全部离线，用临时库 + 注入替身）。"""

from __future__ import annotations

import os
import sqlite3
import tempfile
from pathlib import Path

from sourcing.core.types import Item


def _fresh_db(prefix: str) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix=prefix))
    os.environ["SOURCING_DB"] = str(tmp / "t.db")
    os.environ["SOURCING_RAW_DIR"] = str(tmp / "raw")
    from sourcing.storage import db

    db.init_db()
    return tmp / "t.db"


def _old_item(item_id: str, price: float) -> Item:
    """last_seen 很久以前，保证被 scheduler 判定为 stale。"""
    return Item(
        item_id=item_id,
        platform="xianyu",
        title=f"护理商品 {item_id}",
        price=price,
        desc="预约制，不可退",
        last_seen="2026-01-01T00:00:00+08:00",
        first_seen="2026-01-01T00:00:00+08:00",
        keywords=["护理"],
    )


def test_schema_has_status_and_price_flag() -> None:
    path = _fresh_db("sourcing-schema-")
    from sourcing.storage import db

    with db.session(path) as conn:
        item_cols = {row[1] for row in conn.execute("PRAGMA table_info(items)")}
        price_cols = {row[1] for row in conn.execute("PRAGMA table_info(price_history)")}
    assert "status" in item_cols
    assert "flag" in price_cols


def test_migration_upgrades_old_db() -> None:
    """老库（没有 status / flag 列）连上后应自动补齐。"""
    tmp = Path(tempfile.mkdtemp(prefix="sourcing-migrate-"))
    path = tmp / "old.db"
    conn = sqlite3.connect(str(path))
    conn.execute(
        'CREATE TABLE items (item_id TEXT, platform TEXT, title TEXT, price REAL, original_price REAL, '
        '"desc" TEXT, url TEXT, seller_id TEXT, prov TEXT, city TEXT, browse_cnt INTEGER, want_cnt INTEGER, '
        "gmt_create TEXT, first_seen TEXT, last_seen TEXT, pics TEXT, category_id TEXT, keywords TEXT, "
        "PRIMARY KEY (platform, item_id))"
    )
    conn.execute(
        "CREATE TABLE price_history (id INTEGER PRIMARY KEY AUTOINCREMENT, platform TEXT, item_id TEXT, "
        "price REAL, ts TEXT)"
    )
    conn.commit()
    conn.close()

    from sourcing.storage import db

    db.init_db(path)
    with db.session(path) as upgraded:
        item_cols = {row[1] for row in upgraded.execute("PRAGMA table_info(items)")}
        price_cols = {row[1] for row in upgraded.execute("PRAGMA table_info(price_history)")}
    assert "status" in item_cols
    assert "flag" in price_cols


def test_status_filter_and_toggle() -> None:
    _fresh_db("sourcing-status-")
    from sourcing.storage import db

    db.write_batch([_old_item("on-1", 100.0), _old_item("off-1", 200.0)])
    assert db.get_item_status("xianyu", "off-1") == "on"
    assert db.set_item_status("xianyu", "off-1", "off") is True

    on_total, on_items = db.list_items(platform="xianyu", status="on", size=10)
    off_total, off_items = db.list_items(platform="xianyu", status="off", size=10)
    all_total, _ = db.list_items(platform="xianyu", status="all", size=10)
    assert on_total == 1 and [item.item_id for item in on_items] == ["on-1"]
    assert off_total == 1 and [item.item_id for item in off_items] == ["off-1"]
    assert all_total == 2


def test_scheduler_round_price_drop_and_offline() -> None:
    _fresh_db("sourcing-watch-")
    from sourcing.services.scheduler import WatchScheduler
    from sourcing.storage import db

    db.write_batch([_old_item("drop-1", 100.0), _old_item("gone-1", 200.0)])

    def fake_refresh(item_id: str, platform: str) -> dict:
        if item_id == "drop-1":
            db.record_price(platform, item_id, 80.0, force=True, flag="price_drop")
            return {
                "item_id": item_id,
                "status": "ok",
                "price": 80.0,
                "old_price": 100.0,
                "flag": "price_drop",
                "changed": True,
            }
        db.set_item_status(platform, item_id, "off")
        return {"item_id": item_id, "status": "offline", "error": "已下架"}

    scheduler = WatchScheduler(interval=60, limit=10, refresh_fn=fake_refresh)
    result = scheduler.run_round()

    assert result.candidates == 2
    assert result.refreshed == 1
    assert result.offlined == 1
    assert result.failed == 0
    assert result.price_changed == 1 and result.price_dropped == 1
    assert result.snapshots >= 1
    assert db.get_item_status("xianyu", "gone-1") == "off"
    # 默认只看在售：下架商品不再出现
    on_total, on_items = db.list_items(platform="xianyu", status="on", size=10)
    assert on_total == 1 and on_items[0].item_id == "drop-1"


def test_scheduler_circuit_breaker() -> None:
    _fresh_db("sourcing-breaker-")
    from sourcing.services.scheduler import WatchScheduler
    from sourcing.storage import db

    db.write_batch([_old_item(f"bad-{index}", 100.0) for index in range(5)])
    calls: list[str] = []

    def always_fail(item_id: str, platform: str) -> dict:
        calls.append(item_id)
        return {"item_id": item_id, "status": "failed", "error": "FAIL_SYS_SESSION_EXPIRED"}

    scheduler = WatchScheduler(interval=60, limit=10, refresh_fn=always_fail)
    result = scheduler.run_round()
    assert result.aborted is True
    assert result.failed == 3, "连续 3 条失败后应熔断，不再继续烧请求"
    assert len(calls) == 3


def test_refresh_item_marks_offline_on_not_exist() -> None:
    _fresh_db("sourcing-offline-")
    from sourcing.services import pipeline
    from sourcing.storage import db

    db.write_batch([_old_item("dead-1", 100.0)])

    class DeadAdapter:
        def fetch_item(self, item_id: str):
            from sourcing.core.errors import FetchFailed

            raise FetchFailed("FAIL_BIZ_ITEM_NOT_EXIST::宝贝不存在或已下架")

    original_get = pipeline.registry.get
    pipeline.registry.get = lambda name: DeadAdapter()
    try:
        result = pipeline.refresh_item("dead-1", "xianyu")
    finally:
        pipeline.registry.get = original_get

    assert result["status"] == "offline"
    assert db.get_item_status("xianyu", "dead-1") == "off"


def test_search_requires_login() -> None:
    from sourcing.adapters.xianyu import XianyuAdapter
    from sourcing.core.errors import LoginRequired

    adapter = XianyuAdapter()
    original = XianyuAdapter.account_ready
    XianyuAdapter.account_ready = staticmethod(lambda: False)
    try:
        adapter.search("护理")
    except LoginRequired as exc:
        assert "login" in str(exc)
        assert exc.status_code == 400 and exc.code == "login_required"
    else:  # pragma: no cover
        raise AssertionError("未登录时必须抛 LoginRequired")
    finally:
        XianyuAdapter.account_ready = original


def test_mtop_client_from_state_without_file() -> None:
    from sourcing.core.errors import FetchFailed
    from sourcing.core.mtop import MTopClient

    missing = Path(tempfile.mkdtemp(prefix="sourcing-nocookie-")) / "nope.json"
    try:
        MTopClient.from_state(missing)
    except FetchFailed as exc:
        assert "login" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("没有 cookie 文件时必须提示先 login")
