"""闲鱼 mtop 客户端：本地签名 + POST + 令牌自动刷新。

签名公式（Lead 逆向并实测匹配，勿改）：
    sign = md5(token + "&" + t + "&" + appKey + "&" + data)
      token  = cookie _m_h5_tk 里第一个下划线之前的部分
      t      = 毫秒时间戳（字符串，与 query 里的 t 完全一致）
      appKey = "34839810"
      data   = 请求体 JSON 原文（紧凑、无空格、ensure_ascii=False）

请求形态：
    POST https://h5api.m.goofish.com/h5/{api}/{version}/
      ?jsv=2.7.2&appKey=34839810&t={ms}&sign={sign}&v={version}&type=originaljson
      &accountSite=xianyu&dataType=json&timeout=20000&api={api}&sessionOption=AutoLoginOnly
    body: data=<urlencode(JSON)>

失败重试：ret 里出现 TOKEN 类错误（令牌为空/过期）时，响应会 Set-Cookie 下发新的
_m_h5_tk，用新 token 重签再发（最多 2 次）。
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlencode

from .config import PROJECT_ROOT, profile_config
from .errors import FetchFailed
from .types import iso_now

logger = logging.getLogger("sourcing.mtop")

DEFAULT_APP_KEY = "34839810"
JSV = "2.7.2"
TOKEN_COOKIE = "_m_h5_tk"
API_BASE = "https://h5api.m.goofish.com/h5/{api}/{version}/"
STATE_DIR = PROJECT_ROOT / "data" / "state"
COOKIES_PATH = STATE_DIR / "xianyu_cookies.json"

# 默认 UA 与 settings.toml 的 domestic profile 一致
_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
)


def dump_data(data: Mapping[str, Any]) -> str:
    """请求体 JSON 原文；签名与发送必须用同一个字符串。"""
    return json.dumps(dict(data), ensure_ascii=False, separators=(",", ":"))


def make_sign(token: str, t: str | int, app_key: str, data: str) -> str:
    """sign = md5(token & t & appKey & data)，UTF-8 编码后取小写 hex。"""
    raw = f"{token}&{t}&{app_key}&{data}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def token_from_cookies(cookies: Mapping[str, str]) -> str | None:
    """从 _m_h5_tk 里取签名 token（第一个下划线前的部分）。"""
    value = (cookies or {}).get(TOKEN_COOKIE)
    if not value:
        return None
    token = str(value).split("_")[0].strip()
    return token or None


def _load_cookie_file(path: Path) -> dict[str, str]:
    """兼容三种落盘形态：{name: value}、{"cookies": {...}}、playwright 的 [{name,value}]。"""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return {str(item["name"]): str(item["value"]) for item in raw if item.get("name")}
    if isinstance(raw, dict) and isinstance(raw.get("cookies"), (dict, list)):
        nested = raw["cookies"]
        if isinstance(nested, dict):
            return {str(key): str(value) for key, value in nested.items()}
        return {str(item["name"]): str(item["value"]) for item in nested if item.get("name")}
    if isinstance(raw, dict):
        return {str(key): str(value) for key, value in raw.items() if isinstance(value, (str, int, float))}
    raise FetchFailed(f"cookie 文件格式不认识: {path}")


class MTopClient:
    """最小的 mtop 调用器：签名、发请求、刷新令牌、解析 ret。"""

    def __init__(
        self,
        cookies: Mapping[str, str] | None = None,
        *,
        app_key: str = DEFAULT_APP_KEY,
        timeout: float = 20.0,
        proxy: str | None = None,
        persist_path: str | Path | None = None,
    ) -> None:
        self.cookies: dict[str, str] = dict(cookies or {})
        self.app_key = app_key
        self.timeout = float(timeout)
        self.proxy = proxy or None
        # 服务端每次响应都会轮换 _m_h5_tk；必须回写，否则下次用旧 token 会 SESSION 过期
        self.persist_path: Path | None = Path(persist_path) if persist_path else None
        self._client: Any = None

    # ---------------------------------------------------------------- 状态读写
    @classmethod
    def from_state(cls, path: str | Path | None = None, **kwargs: Any) -> "MTopClient":
        """从 data/state/xianyu_cookies.json 里恢复 cookies。"""
        target = Path(path) if path else COOKIES_PATH
        if not target.exists():
            raise FetchFailed(
                f"没有登录态 cookie（{target}），请先运行: python -m sourcing.cli login --platform xianyu"
            )
        cookies = _load_cookie_file(target)
        platform_profile = profile_config("xianyu")
        kwargs.setdefault("timeout", platform_profile.get("timeout", 20))
        kwargs.setdefault("proxy", platform_profile.get("proxy") or None)
        client = cls(cookies, persist_path=target, **kwargs)
        if not client.token:
            raise FetchFailed(
                f"cookie 文件里没有 {TOKEN_COOKIE}，登录态不完整；请重新运行 login --platform xianyu"
            )
        return client

    def load_cookies(self, path: str | Path | None = None) -> dict[str, str]:
        target = Path(path) if path else COOKIES_PATH
        self.cookies = _load_cookie_file(target)
        return self.cookies

    def save_cookies(self, path: str | Path | None = None) -> Path:
        target = Path(path) if path else COOKIES_PATH
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "cookies": dict(self.cookies),
            "saved_at": iso_now(),
            "source": "MTopClient.save_cookies",
        }
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        try:  # 尽量收紧权限（Windows 上可能无效，忽略）
            target.chmod(0o600)
        except OSError:
            pass
        return target

    @property
    def token(self) -> str | None:
        return token_from_cookies(self.cookies)

    # ---------------------------------------------------------------- HTTP
    def _http(self) -> Any:
        """用 curl_cffi 发请求：淘宝风控会校验 TLS/HTTP2 指纹，
        普通 httpx 会被判成 RGV587_ERROR（被挤爆）；impersonate=chrome 才像浏览器。"""
        if self._client is None:
            from curl_cffi import requests as curl_requests

            self._client = curl_requests.Session(
                impersonate="chrome",
                timeout=self.timeout,
                proxy=self.proxy,
                trust_env=False,
                headers={
                    "user-agent": _UA,
                    "origin": "https://www.goofish.com",
                    "referer": "https://www.goofish.com/",
                    "accept": "application/json, text/plain, */*",
                    "accept-language": "zh-CN,zh;q=0.9",
                    "mtop-partitioned-detect": "1",
                },
            )
        return self._client

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            finally:
                self._client = None

    def __enter__(self) -> "MTopClient":
        return self

    def __exit__(self, *_exc: Any) -> None:
        self.close()

    def _absorb_cookies(self, response: Any) -> bool:
        """吸收响应里的 Set-Cookie（令牌刷新就靠这个）。返回是否有新 cookie。"""
        jar = getattr(response, "cookies", None)
        pairs: list[tuple[str, str]] = []
        if jar is None:
            return False
        if hasattr(jar, "get_dict"):  # curl_cffi.Cookies
            pairs = list(jar.get_dict().items())
        elif hasattr(jar, "jar"):  # httpx.Cookies
            pairs = [(cookie.name, cookie.value) for cookie in jar.jar]
        elif hasattr(jar, "items"):
            pairs = [(str(k), str(v)) for k, v in jar.items()]
        changed = False
        for name, value in pairs:
            if name and self.cookies.get(name) != value:
                self.cookies[name] = value
                changed = True
        return changed

    def call(
        self,
        api: str,
        version: str = "1.0",
        data: Mapping[str, Any] | None = None,
        *,
        session_option: str = "AutoLoginOnly",
        retries: int = 2,
        extra_params: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        """调用一个 mtop 接口，返回解析后的完整响应 dict。

        extra_params：额外 query 参数（不参与签名）。实测 detail 接口必须带
        spm_cnt=a21ybx.item.0.0，否则风控返回 RGV587_ERROR::SM（登录跳转）。
        """
        payload = dump_data(data or {})
        url = API_BASE.format(api=api, version=version)
        last_ret = ""
        for attempt in range(retries + 1):
            token = self.token
            if not token:
                raise FetchFailed(
                    f"缺少 {TOKEN_COOKIE}（令牌为空），请先运行 login --platform xianyu"
                )
            import time as _time

            t = str(int(_time.time() * 1000))
            params = {
                "jsv": JSV,
                "appKey": self.app_key,
                "t": t,
                "sign": make_sign(token, t, self.app_key, payload),
                "v": version,
                "type": "originaljson",
                "accountSite": "xianyu",
                "dataType": "json",
                "timeout": "20000",
                "api": api,
                "sessionOption": session_option,
            }
            if extra_params:
                params.update({str(key): str(value) for key, value in extra_params.items()})
            headers = {
                "content-type": "application/x-www-form-urlencoded",
                "accept": "application/json",
            }
            try:
                response = self._http().post(
                    url,
                    params=params,
                    data={"data": payload},
                    headers=headers,
                    cookies=self.cookies,
                )
            except Exception as exc:
                last_ret = f"{type(exc).__name__}: {exc}"
                logger.warning("mtop %s 请求异常(%s/%s): %s", api, attempt + 1, retries + 1, last_ret)
                continue

            if self._absorb_cookies(response) and self.persist_path is not None:
                try:  # 令牌轮换后立刻回写，避免下一次用旧 token
                    self.save_cookies(self.persist_path)
                except OSError as exc:
                    logger.warning("cookie 回写失败 %s: %s", self.persist_path, exc)
            body = response.text or ""
            try:
                parsed = json.loads(body)
            except json.JSONDecodeError:
                raise FetchFailed(f"mtop {api} 返回非 JSON（HTTP {response.status_code}）: {body[:200]}")
            if not isinstance(parsed, dict):
                raise FetchFailed(f"mtop {api} 返回结构异常: {body[:200]}")

            ret_list = parsed.get("ret") or []
            ret_text = str(ret_list[0]) if ret_list else ""
            if ret_text.upper().startswith("SUCCESS"):
                return parsed
            last_ret = ret_text or body[:200]
            token_error = "TOKEN" in ret_text.upper()
            logger.warning("mtop %s ret=%s（attempt %s）", api, last_ret, attempt + 1)
            if token_error and attempt < retries:
                continue  # 已吸收新 token，重签重试
            break

        raise FetchFailed(f"mtop {api} 调用失败: {last_ret}")


def load_state_cookies(path: str | Path | None = None) -> dict[str, str]:
    """只读 cookie（不建客户端），用于判断是否已登录。"""
    target = Path(path) if path else COOKIES_PATH
    if not target.exists():
        return {}
    try:
        return _load_cookie_file(target)
    except (FetchFailed, json.JSONDecodeError, KeyError, TypeError):
        return {}


def has_login(path: str | Path | None = None) -> bool:
    return token_from_cookies(load_state_cookies(path)) is not None
