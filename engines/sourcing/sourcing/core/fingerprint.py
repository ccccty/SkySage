"""浏览器身份生成与轮换（仿制 browserforge，Apache-2.0 / daijro/browserforge）。

browserforge 的价值是「一套自洽的身份」：User-Agent、Sec-CH-UA、Sec-CH-UA-Platform
三者互相对得上，比写死一个静态 UA 更难被风控识破。本模块在它的基础上做两件事：
1. 归一化到 Windows + Chrome（本项目真实目标），保证 UA 平台与 Sec-CH-UA-Platform 一致；
2. 提供轮换池，同一进程内每次取一套新身份，避免「固定身份反复请求」这种机械特征。

browserforge 缺装时退回内置兜底表，绝不抛错。

注意分层：请求级通道 fetch_static 已走 Scrapling 的 curl_cffi impersonate=chrome（自带
TLS/JA3 + 头部），本模块主要服务浏览器通道与需要轮换身份的调用方，不与之打架。
"""

from __future__ import annotations

import random
import re
import threading
from typing import Any

# 兜底表：browserforge 缺装时用（Chrome/Windows，版本随日期更新）
_FALLBACK_UAS = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36",
)

_WIN_HINT = "(Windows NT 10.0; Win64; x64)"


def _chrome_version(ua: str) -> str:
    """从 UA 里抠 Chrome 主版本号，用于拼 Sec-CH-UA；抠不到给 156。"""
    for part in ua.split(" "):
        if part.startswith("Chrome/"):
            return part.split("/")[1].split(".")[0]
    return "156"


def _sec_ch_ua(version: str) -> str:
    return f'"Not:A-Brand";v="8", "Chromium";v="{version}", "Google Chrome";v="{version}"'


_OS_RE = re.compile(r"Mozilla/5\.0 \([^)]*\)")


def _normalize_windows(ua: str, headers: dict[str, str]) -> tuple[str, dict[str, str]]:
    """安全网：无论上游产出什么，都归一到 Windows + 桌面 + Chrome 的自洽身份。

    正常路径已在构造时用 os=("windows",)、device=("desktop",) 约束，这里兜底处理
    漏网的移动/非 Windows 样本，把 UA 平台段、sec-ch-ua-platform、-mobile、
    -platform-version 一次性对齐，杜绝「Windows 平台 + 移动 UA」这类矛盾体。
    """
    ua = _OS_RE.sub("Mozilla/5.0 " + _WIN_HINT, ua, count=1)
    ua = ua.replace(" Mobile", "")
    out = dict(headers)
    out["sec-ch-ua-platform"] = '"Windows"'
    out["sec-ch-ua-mobile"] = "?0"
    if "sec-ch-ua-platform-version" in out:
        out["sec-ch-ua-platform-version"] = '"10.0.0"'
    out["User-Agent"] = ua
    return ua, out


def _browserforge_identity() -> dict[str, Any] | None:
    """用 browserforge 生成一套 Chrome 身份；缺装或异常返回 None。"""
    try:
        from browserforge.fingerprints import FingerprintGenerator, Screen
        from browserforge.headers import Browser
    except Exception:
        return None
    try:
        generator = FingerprintGenerator(
            browser=Browser("chrome"),
            screen=Screen(min_width=1280, max_width=2560, min_height=720, max_height=1440),
            os=("windows",),
            device=("desktop",),
            locale=("zh-CN", "zh"),
        )
        fp = generator.generate()
        ua = str(getattr(fp.navigator, "userAgent", "") or "")
        headers = {str(k): str(v) for k, v in (fp.headers or {}).items()}
        if not ua:
            return None
        ua, headers = _normalize_windows(ua, headers)
        headers.setdefault("Accept-Language", "zh-CN,zh;q=0.9,en;q=0.8")
        return {"user_agent": ua, "headers": headers}
    except Exception:
        return None


def _fallback_identity() -> dict[str, Any]:
    ua = random.choice(_FALLBACK_UAS)
    version = _chrome_version(ua)
    return {
        "user_agent": ua,
        "headers": {
            "User-Agent": ua,
            "sec-ch-ua": _sec_ch_ua(version),
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        },
    }


def identity() -> dict[str, Any]:
    """生成一套自洽的 Windows+Chrome 身份：{user_agent, headers}。"""
    return _browserforge_identity() or _fallback_identity()


class IdentityPool:
    """身份轮换池：轮转取出、一轮内不重复；线程安全。"""

    def __init__(self, size: int = 4) -> None:
        self._pool: list[dict[str, Any]] = [identity() for _ in range(max(1, size))]
        self._idx = 0
        self._lock = threading.Lock()

    def next(self) -> dict[str, Any]:
        with self._lock:
            item = self._pool[self._idx]
            self._idx = (self._idx + 1) % len(self._pool)
            return item


__all__ = ["identity", "IdentityPool"]
