"""网络出口层：网络 profile、令牌桶限速、静态抓取、浏览器会话。

分层约定（见 README）：本模块只管「怎么拿到字节」，不解析任何业务字段。
所有网络调用都带超时与重试；闲鱼 0.3 rps，同一时刻只允许一个浏览器会话。
"""

from __future__ import annotations

import logging
import random
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Iterator

from .config import browser_config, browsers_path, profile_config, rps_for
from .errors import FetchFailed

logger = logging.getLogger("sourcing.http")


def silence_scrapling() -> None:
    """scrapling 导入时会把自己的 logger 设成 INFO，导入后必须再压一次。"""
    logging.getLogger("scrapling").setLevel(logging.WARNING)

# 浏览器会话串行化：宁可慢，也不要并发轰炸上游
_browser_lock = threading.Lock()


@dataclass(frozen=True)
class Profile:
    """一个平台的出网参数。"""

    name: str
    proxy: str
    timeout: int
    retries: int
    user_agent: str

    @property
    def proxy_arg(self) -> str | None:
        return self.proxy or None


def fetch_profile(platform: str) -> Profile:
    """读取 settings.toml 里该平台的 network profile。"""
    cfg = profile_config(platform)
    return Profile(
        name=str(cfg.get("name", "domestic")),
        proxy=str(cfg.get("proxy", "") or ""),
        timeout=int(cfg.get("timeout", 20) or 20),
        retries=int(cfg.get("retries", 2) or 0),
        user_agent=str(cfg.get("user_agent", "") or ""),
    )


class TokenBucket:
    """令牌桶：容量 1，按 rps 匀速补充。0.3 rps ≈ 每 3.3 秒放行一次。"""

    def __init__(self, rps: float) -> None:
        self.rps = max(float(rps), 0.01)
        self.capacity = 1.0
        self._tokens = 1.0
        self._updated = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self) -> float:
        """阻塞直到拿到 1 个令牌，返回实际等待的秒数。"""
        with self._lock:
            now = time.monotonic()
            self._tokens = min(self.capacity, self._tokens + (now - self._updated) * self.rps)
            self._updated = now
            if self._tokens >= 1.0:
                self._tokens -= 1.0
                return 0.0
            # 预占未来的令牌，先记到账上再出锁睡觉
            wait = (1.0 - self._tokens) / self.rps
            self._tokens = 0.0
            self._updated = now + wait
        time.sleep(wait)
        return wait


_buckets: dict[str, TokenBucket] = {}
_buckets_lock = threading.Lock()


def bucket_for(platform: str) -> TokenBucket:
    with _buckets_lock:
        if platform not in _buckets:
            _buckets[platform] = TokenBucket(rps_for(platform))
        return _buckets[platform]


def throttle(platform: str, *, jitter: float = 0.4) -> float:
    """取令牌 + 轻微随机抖动，避免请求节奏过于机械。"""
    waited = bucket_for(platform).acquire()
    if jitter > 0:
        time.sleep(random.uniform(0, jitter))
    return waited


def reset_limits() -> None:
    """测试用：清空限速桶。"""
    with _buckets_lock:
        _buckets.clear()


def fetch_static(
    url: str,
    platform: str,
    *,
    timeout: float | None = None,
    retries: int | None = None,
    headers: dict[str, str] | None = None,
) -> Any:
    """静态 HTTP 抓取（curl_cffi 通道），带限速、超时与重试。

    返回 scrapling 的 Response（可用 .status / .body / .css()）。
    """
    from scrapling.fetchers import Fetcher  # 延迟导入：doctor 不应拉起网络栈

    silence_scrapling()
    profile = fetch_profile(platform)
    attempts = (profile.retries if retries is None else retries) + 1
    kwargs: dict[str, Any] = {
        "timeout": int(timeout or profile.timeout),
        "retries": 0,  # 重试由本函数控制，便于统一限速与日志
        "impersonate": "chrome",
        "stealthy_headers": True,
    }
    if profile.user_agent:
        kwargs["headers"] = {"User-Agent": profile.user_agent, **(headers or {})}
    elif headers:
        kwargs["headers"] = headers
    if profile.proxy_arg:
        kwargs["proxy"] = profile.proxy_arg
        # 走本地代理时 curl 的连接目标是 127.0.0.1，Scrapling 默认的
        # follow_redirects="safe" 会把「重定向到内网 IP」判成 SSRF 并直接拒绝
        # （curl: (7) Redirect to internal IP 127.0.0.1 rejected (SSRF protection)），
        # 海外源因此 100% 抓不到。抓取目标是配置内的公网信源，这里放开重定向限制。
        kwargs["follow_redirects"] = True

    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        throttle(platform)
        try:
            response = Fetcher.get(url, **kwargs)
        except Exception as exc:  # curl_cffi 的异常类型很杂，统一兜住
            last_error = exc
            logger.warning("静态抓取失败(%s/%s) %s: %s", attempt, attempts, url, exc)
            if attempt < attempts:
                time.sleep(1.5 * attempt)
            continue
        status = int(getattr(response, "status", 0) or 0)
        if status >= 500 or status == 0:
            last_error = FetchFailed(f"上游返回 {status}: {url}")
            logger.warning("静态抓取上游异常(%s/%s) status=%s", attempt, attempts, status)
            if attempt < attempts:
                time.sleep(1.5 * attempt)
            continue
        if status >= 400:
            raise FetchFailed(f"上游返回 {status}: {url}")
        return response

    raise FetchFailed(f"静态抓取失败: {url}（{last_error}）")


@contextmanager
def open_browser(
    platform: str, *, headless: bool | None = None, user_data_dir: str | None = None
) -> Iterator[Any]:
    """打开一个 StealthySession 浏览器会话（闲鱼必须先渲染）。

    退出时自动关闭；同一进程内串行执行，避免并发轰炸。
    """
    from scrapling.fetchers import StealthySession

    silence_scrapling()
    cfg = browser_config()
    profile = fetch_profile(platform)
    kwargs: dict[str, Any] = {
        "headless": cfg["headless"] if headless is None else headless,
        "record_requests": cfg["record_requests"],
        "max_recorded_requests": cfg["max_recorded_requests"],
        "network_idle": cfg["network_idle"],
        "timeout": cfg["page_timeout"],
    }
    if profile.proxy_arg:
        kwargs["proxy"] = profile.proxy_arg
    if user_data_dir:
        kwargs["user_data_dir"] = str(user_data_dir)

    if not _browser_lock.acquire(timeout=max(profile.timeout * 3, 60)):
        raise FetchFailed("浏览器通道忙（已有会话在运行），请稍后重试")
    try:
        throttle(platform)
        with StealthySession(**kwargs) as session:
            yield session
    except FetchFailed:
        raise
    except Exception as exc:
        raise FetchFailed(f"浏览器会话失败: {type(exc).__name__}: {exc}") from exc
    finally:
        _browser_lock.release()


def browser_kernel_info() -> dict[str, Any]:
    """doctor 用：浏览器内核目录是否存在、装了哪些内核。"""
    path = browsers_path()
    info: dict[str, Any] = {"path": str(path), "exists": path.exists(), "kernels": []}
    if path.exists():
        try:
            info["kernels"] = sorted(p.name for p in path.iterdir() if p.is_dir())
        except OSError:
            info["kernels"] = []
    return info


def network_summary(platforms: list[str]) -> list[dict[str, Any]]:
    """doctor 用：各平台网络出口与限速一览。"""
    rows: list[dict[str, Any]] = []
    for name in platforms:
        profile = fetch_profile(name)
        rows.append(
            {
                "platform": name,
                "profile": profile.name,
                "proxy": profile.proxy or "直连",
                "timeout": profile.timeout,
                "retries": profile.retries,
                "rps": rps_for(name),
            }
        )
    return rows
