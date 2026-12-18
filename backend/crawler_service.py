"""本机 8700 爬虫服务：探测、启动、停止与状态。

用途：情报流页面在 8700 离线时给出「启动爬虫服务」按钮，后端据此拉起
仓库内 `engines/sourcing` 的爬虫（`python -m sourcing.cli serve --port 8700`）。

边界：
- 只启动本仓固定的模块与端口，不接受任何来自请求的命令、路径或参数。
- 只探测本机基址（默认 http://127.0.0.1:8700，可用 TQ_INTEL_HUB 覆盖）。
- 启动后的进程与平台解耦（Windows 下 DETACHED_PROCESS），平台重启不会杀掉它；
  日志写入 runtime/crawler.{out,err}.log，PID 写入 runtime/crawler.pid。
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import httpx

from . import core, crawler_storage

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = core.RUNTIME
SOURCING_DIR = ROOT / "engines" / "sourcing"
OUT_LOG = RUNTIME / "crawler.out.log"
ERR_LOG = RUNTIME / "crawler.err.log"
PID_FILE = RUNTIME / "crawler.pid"
TOOLS_PYTHON = ROOT / "tools" / "python" / "python.exe"
VENDOR_DIR = SOURCING_DIR / "vendor"
BROWSERS_DIR = SOURCING_DIR / "browsers"

DEFAULT_BASE = "http://127.0.0.1:8700"
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1"}
PROBE_PATH = "/api/v1/platforms"
PROBE_TIMEOUT = 2.5
START_TIMEOUT = float(os.environ.get("TQ_CRAWLER_START_TIMEOUT") or 30)
STOP_TIMEOUT = 6.0
POLL_INTERVAL = 0.5  # 启动/停止轮询间隔；测试可覆写为 0

_LOCK = threading.Lock()
_STATE: dict = {"starting": False, "error": "", "started_at": "", "pid": None, "python": ""}


def base_url() -> str:
    """8700 基址；只允许本机 http，与 intel_hub.base_url 同口径。"""
    raw = (os.environ.get("TQ_INTEL_HUB") or DEFAULT_BASE).strip().rstrip("/")
    parsed = urlparse(raw)
    if parsed.scheme != "http" or parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError("情报流地址仅允许本机服务（http://127.0.0.1 或 http://localhost）")
    return raw


def _port() -> int:
    return urlparse(base_url()).port or 8700


def probe(timeout: float = PROBE_TIMEOUT) -> tuple[bool, str]:
    """探活：GET /api/v1/platforms，任何异常都收敛成「离线 + 原因」。"""
    try:
        with httpx.Client(timeout=timeout, trust_env=False,
                          headers={"User-Agent": "TianqiongCrawler/0.1"}) as client:
            response = client.get(base_url() + PROBE_PATH)
            response.raise_for_status()
            return True, ""
    except Exception as exc:  # noqa: BLE001 - 上游异常一律转成离线状态
        message = str(exc) or exc.__class__.__name__
        return False, message[:200]


def _alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    try:
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    except Exception:  # noqa: BLE001
        return False


def _read_pid() -> int | None:
    try:
        value = int(PID_FILE.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None
    return value if _alive(value) else None


def _tail(path: Path, lines: int = 3, width: int = 160) -> list[str]:
    try:
        data = path.read_bytes()[-4000:]
    except OSError:
        return []
    text = data.decode("utf-8", "replace")
    rows = [row.strip() for row in text.splitlines() if row.strip()]
    return [row[:width] for row in rows[-lines:]]


def _candidates() -> list[Path]:
    """解释器候选：全部在仓库内，不引用项目外的任何 Python 环境。"""
    items: list[Path] = []
    env = (os.environ.get("TQ_CRAWLER_PYTHON") or "").strip()
    if env:
        items.append(Path(env))
    items.append(TOOLS_PYTHON)                                        # 仓库内置解释器 + vendor 依赖
    items.append(SOURCING_DIR / ".venv" / "Scripts" / "python.exe")   # 可选：自行创建的隔离环境
    return items


def _runtime_env(python: Path) -> dict:
    """爬虫子进程环境：仓库内 vendor 依赖与仓库内浏览器内核，两处都不出项目目录。"""
    environment = os.environ.copy()
    paths = [str(VENDOR_DIR)] if VENDOR_DIR.is_dir() else []
    existing = (environment.get("PYTHONPATH") or "").strip()
    if existing:
        paths.append(existing)
    if paths:
        environment["PYTHONPATH"] = os.pathsep.join(paths)
    environment.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(BROWSERS_DIR))
    environment["PYTHONIOENCODING"] = "utf-8"
    # 采集服务的后台情报循环：默认 15 分钟一轮，配合平台 10 分钟增量入库即 24 小时不间断。
    # TQ_CRAWLER_INTERVAL 可覆盖（秒），设为 0 关闭爬虫自身的定时采集。
    environment["SOURCING_INTEL_INTERVAL"] = str(int(os.environ.get("TQ_CRAWLER_INTERVAL") or 900))
    return environment


def _pick_python() -> Path | None:
    """挑第一个能 import sourcing 与 scrapling 的解释器；只看固定候选，不接受外部输入。"""
    for candidate in _candidates():
        try:
            if not candidate.exists():
                continue
        except OSError:
            continue
        try:
            result = subprocess.run(
                [str(candidate), "-c", "import sourcing, scrapling"],
                cwd=str(SOURCING_DIR), capture_output=True, timeout=30,
                env=_runtime_env(candidate),
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if result.returncode == 0:
            return candidate
    return None


def _ascii_dir() -> Path | None:
    """挑一个纯 ASCII 的临时目录；中文路径会让 libcurl 读不到 CA 文件（curl 77）。"""
    for candidate in (tempfile.gettempdir(), os.environ.get("PUBLIC"), r"C:\Windows\Temp"):
        if not candidate:
            continue
        try:
            candidate.encode("ascii")
        except UnicodeEncodeError:
            continue
        path = Path(candidate)
        if path.is_dir():
            return path
    return None


def _certifi_candidates(python: Path) -> list[Path]:
    """证书来源：当前解释器的 certifi，其次爬虫环境里的 certifi 副本。"""
    items: list[Path] = []
    try:
        import certifi

        items.append(Path(certifi.where()))
    except Exception:  # noqa: BLE001 - 缺失 certifi 时退回到路径探测
        pass
    try:
        base = Path(python).resolve().parent.parent
        items.append(base / "Lib" / "site-packages" / "certifi" / "cacert.pem")
    except OSError:
        pass
    items.append(VENDOR_DIR / "certifi" / "cacert.pem")
    return items


def _ca_bundle(python: Path) -> Path | None:
    """把 certifi 证书复制到 ASCII 路径，规避中文 venv 路径导致的 curl 77。"""
    target_dir = _ascii_dir()
    if target_dir is None:
        return None
    target = target_dir / "tq-ca-bundle.pem"
    try:
        if target.exists() and target.stat().st_size > 10_000:
            return target
    except OSError:
        pass
    for source in _certifi_candidates(python):
        try:
            if not source.is_file():
                continue
            shutil.copyfile(source, target)
            return target
        except OSError:
            continue
    return None


def status() -> dict:
    """当前状态：reachable 决定 UI 是否还显示离线提示。"""
    ok, error = probe()
    pid = _read_pid()
    return {
        "base": base_url(),
        "reachable": ok,
        "state": "running" if ok else ("starting" if _STATE["starting"] else "stopped"),
        "pid": pid if ok else None,
        "started_at": _STATE["started_at"] if ok else "",
        "python": _STATE["python"] if ok else "",
        "error": "" if ok else error,
        "last_error": _STATE["error"],
        "log_tail": [] if ok else _tail(ERR_LOG),
    }


def start() -> dict:
    """拉起爬虫并等待就绪；返回 started/message 供前端判断。"""
    with _LOCK:
        ok, _ = probe()
        if ok:
            return {**status(), "started": True, "message": "爬虫服务已在运行"}
        if _STATE["starting"]:
            return {**status(), "started": False, "message": "正在启动，请稍候"}
        _STATE["starting"] = True
        _STATE["error"] = ""
        try:
            python = _pick_python()
            if python is None:
                message = ("未找到能导入 sourcing/scrapling 的解释器。"
                           "先运行 scripts\\setup-crawler.ps1 重建仓库内依赖，"
                           "或用环境变量 TQ_CRAWLER_PYTHON 指定解释器。")
                _STATE["error"] = message
                return {**status(), "started": False, "message": message}
            _STATE["python"] = str(python)
            RUNTIME.mkdir(parents=True, exist_ok=True)
            port = str(_port())
            flags = 0
            if os.name == "nt":
                flags = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS)
            database = core.DB if RUNTIME == core.RUNTIME else RUNTIME / "platform.sqlite3"
            crawler_storage.migrate(database, SOURCING_DIR / "data" / "sourcing.db")
            environment = _runtime_env(python)
            environment["SOURCING_DB"] = str(database)
            environment["SOURCING_RAW_DIR"] = str(RUNTIME / "files" / "crawler-raw")
            ca_bundle = _ca_bundle(python)
            if ca_bundle is not None:
                # 爬虫环境装在中文目录下，libcurl 会因此在读默认 CA 时失败（curl 77）
                environment["CURL_CA_BUNDLE"] = str(ca_bundle)
                environment["SSL_CERT_FILE"] = str(ca_bundle)
            with open(OUT_LOG, "ab") as out, open(ERR_LOG, "ab") as err:
                process = subprocess.Popen(
                    [str(python), "-X", "utf8", "-m", "sourcing.cli", "serve", "--port", port],
                    cwd=str(SOURCING_DIR), stdin=subprocess.DEVNULL, env=environment,
                    stdout=out, stderr=err, creationflags=flags, close_fds=True,
                )
            PID_FILE.write_text(str(process.pid), encoding="ascii")
            _STATE["pid"] = process.pid
            deadline = time.time() + START_TIMEOUT
            while time.time() < deadline:
                time.sleep(POLL_INTERVAL)
                if probe()[0]:
                    _STATE["started_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    return {**status(), "started": True,
                            "message": f"爬虫服务已启动（PID {process.pid}）"}
                if process.poll() is not None:
                    break
            tail = " / ".join(_tail(ERR_LOG, 2))
            if process.poll() is None:
                reason = f"启动超过 {int(START_TIMEOUT)} 秒仍未就绪"
            else:
                reason = f"爬虫进程退出（code {process.returncode}）"
            if tail:
                reason += f"：{tail}"
            _STATE["error"] = reason
            return {**status(), "started": False, "message": reason}
        except (OSError, sqlite3.Error) as exc:
            _STATE["error"] = f"启动失败：{exc}"
            return {**status(), "started": False, "message": _STATE["error"]}
        finally:
            _STATE["starting"] = False


def stop() -> dict:
    """停止本服务启动的爬虫（只按 runtime/crawler.pid 记录操作）。"""
    pid = _read_pid()
    if pid is None:
        _STATE["pid"] = None
        return {"stopped": False, "message": "没有记录到正在运行的爬虫进程", **status()}
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           capture_output=True, timeout=15)
        else:
            os.kill(pid, 15)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"stopped": False, "message": f"停止失败：{exc}", **status()}
    deadline = time.time() + STOP_TIMEOUT
    while time.time() < deadline:
        time.sleep(POLL_INTERVAL)
        if not probe()[0]:
            try:
                PID_FILE.unlink(missing_ok=True)
            except OSError:
                pass
            _STATE["pid"] = None
            return {"stopped": True, "message": "爬虫服务已停止", **status()}
    return {"stopped": False, "message": "已发送停止命令，但服务端口仍可访问", **status()}
