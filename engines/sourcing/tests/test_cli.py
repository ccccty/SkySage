"""CLI smoke：doctor / --help / 错误码，全部子进程跑，不联网。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _run(args: list[str]) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    tmp = tempfile.mkdtemp(prefix="sourcing-cli-")
    env["SOURCING_DB"] = str(Path(tmp) / "cli.db")
    env["SOURCING_RAW_DIR"] = str(Path(tmp) / "raw")
    return subprocess.run(
        [sys.executable, "-m", "sourcing.cli", *args],
        cwd=str(PROJECT_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )


def test_doctor_smoke() -> None:
    proc = _run(["doctor"])
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout
    for token in ("== 运行时 ==", "== 网络 profile", "== 浏览器内核", "== 存储", "== 平台能力", "xianyu", "baidu"):
        assert token in out, f"doctor 输出缺少 {token}"
    assert "playwright-browsers" in out


def test_help_smoke() -> None:
    proc = _run(["--help"])
    assert proc.returncode == 0
    for token in ("doctor", "fetch", "seed", "crawl", "serve"):
        assert token in proc.stdout


def test_bad_item_id_exit_code() -> None:
    proc = _run(["fetch", "not-a-number"])
    assert proc.returncode == 2
    assert "bad_request" in (proc.stderr + proc.stdout)
