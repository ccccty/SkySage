"""中转站（/api/v1/hub）的形状测试：临时库 + Starlette TestClient。

覆盖三件事：
1. /api/v1/hub 的字段与主题数量稳定，前端可依赖；
2. /、/hub、/hot、/intel 四个页面都能返回 HTML；
3. 依赖前端（:5666）不可用时，货源主题降级而不是整页报错。
"""

from __future__ import annotations

import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from sourcing.core.types import Item

THEME_KEYS = {
    "id",
    "index",
    "name",
    "en",
    "accent",
    "tagline",
    "points",
    "entry",
    "entry_label",
    "status",
    "status_label",
    "status_note",
    "entry_ready",
    "kpis",
    "channels",
    "latest",
    "actions",
}

_state: dict[str, object] = {}


def _setup() -> dict[str, object]:
    if _state:
        return _state
    tmp = Path(tempfile.mkdtemp(prefix="sourcing-hub-"))
    os.environ["SOURCING_DB"] = str(tmp / "test.db")
    os.environ["SOURCING_RAW_DIR"] = str(tmp / "raw")

    from sourcing.api.app import create_app
    from sourcing.services import hub
    from sourcing.storage import db
    from starlette.testclient import TestClient

    db.init_db()
    db.upsert_items(
        [
            Item(item_id="h1", platform="xianyu", title="洗脸吧年卡", price=199.0),
            Item(item_id="h2", platform="xianyu", title="肩颈护理次卡", price=98.0),
            Item(item_id="b1", platform="baidu", title="热搜样例", browse_cnt=123456),
            Item(item_id="i1", platform="defense_news", title="Defense news sample"),
        ]
    )
    hub._probe_cache.clear()
    _state.update({"client": TestClient(create_app()), "hub": hub, "db": db})
    return _state


def test_hub_endpoint_shape() -> None:
    state = _setup()
    client = state["client"]
    resp = client.get("/api/v1/hub")
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert set(body) >= {"generated_at", "services", "totals", "themes", "recent_runs"}
    assert body["totals"]["themes"] == len(body["themes"]) == 3
    assert isinstance(body["totals"]["items"], int) and body["totals"]["items"] >= 4
    assert [svc["id"] for svc in body["services"]] == ["api", "ui"]

    hub_module = state["hub"]
    for theme in body["themes"]:
        missing = THEME_KEYS - set(theme)
        assert not missing, f"{theme.get('id')} 缺字段: {missing}"
        assert theme["status"] in hub_module.STATUS_LABELS
        assert theme["status_label"] == hub_module.STATUS_LABELS[theme["status"]]
        assert isinstance(theme["entry_ready"], bool)
        assert isinstance(theme["kpis"], list)
        assert isinstance(theme["latest"], dict) and "label" in theme["latest"]

    ids = [theme["id"] for theme in body["themes"]]
    assert ids == ["sourcing", "intel", "hot"]


def test_hub_pages_are_served() -> None:
    client = _setup()["client"]
    markers = {"/": "采集中转站", "/hub": "采集中转站", "/hot": "热搜舆情", "/intel": "防务情报流"}
    for path, marker in markers.items():
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} -> {resp.status_code}"
        assert resp.headers["content-type"].startswith("text/html")
        assert marker in resp.text, f"{path} 页面里没有 {marker}"


def test_counts_and_latest() -> None:
    state = _setup()
    db = state["db"]
    now = datetime.now().astimezone()

    assert db.count_items_since((now - timedelta(hours=1)).isoformat(timespec="seconds")) >= 4
    assert db.count_items_since((now + timedelta(hours=1)).isoformat(timespec="seconds")) == 0
    assert db.count_items_since((now - timedelta(hours=1)).isoformat(timespec="seconds"), ("xianyu",)) == 2

    latest = db.latest_item_time(("xianyu", "baidu"))
    assert latest is not None and len(latest) >= 10
    assert db.latest_item_time(()) is None


def test_hub_degrades_when_ui_down() -> None:
    """不依赖真实 5666：把 UI 指到一个必然连不上的端口，看货源卡片是否降级。"""
    state = _setup()
    hub = state["hub"]
    original = hub.UI_URL
    hub.UI_URL = "http://127.0.0.1:9"
    hub._probe_cache.clear()
    try:
        body = hub.snapshot()
    finally:
        hub.UI_URL = original
        hub._probe_cache.clear()

    sourcing = next(theme for theme in body["themes"] if theme["id"] == "sourcing")
    assert sourcing["entry_ready"] is False
    assert sourcing["status"] in {"partial", "idle", "offline"}
    assert "未启动" in sourcing["status_note"] or "失败" in sourcing["status_note"]
    # 其他主题不受影响
    assert all(theme["status"] != "offline" for theme in body["themes"] if theme["id"] != "sourcing")
