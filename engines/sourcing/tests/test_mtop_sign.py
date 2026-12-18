"""mtop 签名单测：用 Lead 实测的固定向量，公式不许漂移。"""

from __future__ import annotations

from sourcing.core.mtop import (
    MTopClient,
    dump_data,
    has_login,
    make_sign,
    token_from_cookies,
)

# Lead 逆向验证过的向量（浏览器实际请求与本地签名一致）
TOKEN = "3b7b731d956768914867e22cf78473b4"
T = "1794473045243"
APP_KEY = "34839810"
DATA = '{"itemId":"985946916806"}'
EXPECTED_SIGN = "d8278d68124bf61076a818532d852aa1"


def test_sign_fixed_vector() -> None:
    assert make_sign(TOKEN, T, APP_KEY, DATA) == EXPECTED_SIGN


def test_sign_formula_invariant() -> None:
    # 公式不变式守卫（不是独立真值）：防止实现手滑改坏拼接顺序/分隔符。
    # 真正的「公开实现交叉核对」真值在 test_sign_fixed_vector（Lead 逆向实测向量）。
    import hashlib

    raw = TOKEN + "&" + T + "&" + APP_KEY + "&" + DATA
    assert make_sign(TOKEN, T, APP_KEY, DATA) == hashlib.md5(raw.encode("utf-8")).hexdigest()


def test_sign_uses_exact_data_string() -> None:
    # data 序列化必须紧凑、无空格、不转义中文；换个写法 sign 就不一样
    assert dump_data({"itemId": "985946916806"}) == DATA
    assert dump_data({"keyword": "护理", "page": 1}) == '{"keyword":"护理","page":1}'
    assert make_sign(TOKEN, T, APP_KEY, dump_data({"itemId": "985946916806"})) == EXPECTED_SIGN
    spaced = '{"itemId": "985946916806"}'
    assert make_sign(TOKEN, T, APP_KEY, spaced) != EXPECTED_SIGN


def test_token_from_cookies() -> None:
    cookies = {"_m_h5_tk": TOKEN + "_1794473045243", "_m_h5_tk_enc": "abc"}
    assert token_from_cookies(cookies) == TOKEN
    assert token_from_cookies({}) is None
    assert token_from_cookies({"_m_h5_tk": ""}) is None


def test_client_requires_token() -> None:
    client = MTopClient({})
    assert client.token is None
    try:
        client.call("mtop.taobao.idle.pc.detail", "1.0", {"itemId": "1"})
    except Exception as exc:  # FetchFailed
        assert "login" in str(exc) or "令牌" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("没有 token 时必须直接失败，不能发请求")


def test_cookie_roundtrip(tmpdir=None) -> None:
    import json
    import tempfile
    from pathlib import Path

    tmp = Path(tempfile.mkdtemp(prefix="sourcing-cookie-"))
    path = tmp / "cookies.json"
    client = MTopClient({"_m_h5_tk": TOKEN + "_1794473045243"})
    client.save_cookies(path)
    assert path.exists()
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["cookies"]["_m_h5_tk"].startswith(TOKEN)
    restored = MTopClient()
    restored.load_cookies(path)
    assert restored.token == TOKEN
    assert has_login(path) is True
    assert has_login(tmp / "missing.json") is False
