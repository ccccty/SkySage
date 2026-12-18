"""解析测试：百度热搜榜单（本地保存的真实片段）。"""

from __future__ import annotations

from pathlib import Path

from sourcing.adapters.baidu import parse_board
from sourcing.core.errors import ParseFailed

FIXTURES = Path(__file__).resolve().parent / "fixtures"
NOW = "2026-11-12T16:00:00+08:00"


def test_parse_board_rows() -> None:
    html = (FIXTURES / "baidu_board.html").read_text(encoding="utf-8")
    items = parse_board(html, day="20261112", now=NOW)
    assert len(items) == 5
    assert [item.item_id for item in items] == [f"{rank}-20261112" for rank in range(1, 6)]
    first = items[0]
    assert first.platform == "baidu"
    assert first.title and len(first.title) > 2
    assert first.browse_cnt and first.browse_cnt > 1000
    assert first.browse_cnt < 100_000_000
    assert first.url and first.url.startswith("https://www.baidu.com/s?wd=")
    assert first.city is None and first.price is None
    assert "热搜" in first.keywords
    assert first.first_seen == NOW
    assert set(first.to_dict()) == set(first.CONTRACT_FIELDS)


def test_parse_board_empty_raises() -> None:
    try:
        parse_board("<html><body></body></html>")
    except ParseFailed:
        pass
    else:  # pragma: no cover
        raise AssertionError("空榜单应抛 ParseFailed")
