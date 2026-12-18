"""fingerprint 身份生成测试：自洽、Windows 归一化、轮换、兜底。"""

from __future__ import annotations

from sourcing.core import fingerprint


def _valid(ident: dict) -> None:
    assert isinstance(ident, dict)
    ua = ident["user_agent"]
    headers = ident["headers"]
    assert "Windows NT 10.0" in ua
    assert headers["User-Agent"] == ua
    assert "sec-ch-ua" in headers
    assert headers["sec-ch-ua-platform"] == '"Windows"'


def test_identity_returns_windows_chrome() -> None:
    _valid(fingerprint.identity())


def test_sec_ch_ua_matches_ua_version() -> None:
    ident = fingerprint.identity()
    version = fingerprint._chrome_version(ident["user_agent"])
    assert f'Chromium";v="{version}"' in ident["headers"]["sec-ch-ua"]


def test_pool_rotation_shape() -> None:
    pool = fingerprint.IdentityPool(size=6)
    for _ in range(10):
        _valid(pool.next())


def test_fallback_when_browserforge_missing(monkeypatch=None) -> None:
    original = fingerprint._browserforge_identity
    fingerprint._browserforge_identity = lambda: None
    try:
        _valid(fingerprint.identity())
    finally:
        fingerprint._browserforge_identity = original
