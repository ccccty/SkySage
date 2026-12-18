# -*- coding: utf-8 -*-
"""语音能力编排层：离线转写 + 朗读 + 视频字幕。

架构：重活全部在仓库内的可选 voice 环境里跑（engines/sourcing/voice/，见 scripts/speech_worker.py），
本模块只做四件事——定位 voice python → 音频哈希缓存 → 派子进程 → 解析 JSON → 落库。

约定（沿用 translate.py）：
- 转写结果按音频哈希缓存，同一段音频只转一次；
- 转写/朗读失败不阻断采集：返回 None + 记日志，绝不把 torch/ctranslate2 拖进主进程；
- voice venv 与模型未就绪时，返回 None 并在日志里给出可执行的安装指引。
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from ..core.config import PROJECT_ROOT
from ..storage import db

logger = logging.getLogger("sourcing.speech")

VOICE_PYTHON_ENV = "SOURCING_VOICE_PYTHON"
VOICE_MODEL_ENV = "SOURCING_VOICE_MODEL_DIR"
# 语音能力是可选件：运行环境与模型都放在仓库内 engines/sourcing/voice/，
# 未就绪时统一降级为 None，不引用项目外的任何解释器或模型目录。
VOICE_HOME = PROJECT_ROOT / "voice"
DEFAULT_VOICE_PYTHON = str(VOICE_HOME / ".venv" / "Scripts" / "python.exe")
DEFAULT_MODEL_DIR = str(VOICE_HOME / "models" / "whisper-ort")
WORKER = PROJECT_ROOT / "scripts" / "speech_worker.py"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS transcriptions (
    hash       TEXT PRIMARY KEY,
    source     TEXT NOT NULL,
    text       TEXT NOT NULL,
    language   TEXT,
    provider   TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _voice_python() -> str | None:
    env = os.environ.get(VOICE_PYTHON_ENV)
    if env and Path(env).exists():
        return env
    if Path(DEFAULT_VOICE_PYTHON).exists():
        return DEFAULT_VOICE_PYTHON
    return None


def model_dir() -> str:
    """ONNX Whisper 模型目录；可用 SOURCING_VOICE_MODEL_DIR 覆盖。"""
    return os.environ.get(VOICE_MODEL_ENV) or DEFAULT_MODEL_DIR


def _hash_audio(path: str | Path) -> str:
    """全文件流式 SHA-256：中段任何改动都会得到不同哈希，避免命中旧转写。"""
    hasher = hashlib.sha256()
    with Path(path).open("rb") as fp:
        for chunk in iter(lambda: fp.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def init() -> None:
    with db.session() as conn:
        conn.executescript(_SCHEMA)
        conn.commit()


def _lookup(hashes: list[str]) -> dict[str, str]:
    if not hashes:
        return {}
    placeholders = ",".join("?" for _ in hashes)
    with db.session() as conn:
        rows = conn.execute(
            f"SELECT hash, text FROM transcriptions WHERE hash IN ({placeholders})", hashes
        ).fetchall()
    return {row["hash"]: row["text"] for row in rows}


def _store(hash_value: str, source: str, text: str, language: str | None) -> None:
    from ..core.types import iso_now

    with db.session() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO transcriptions (hash, source, text, language, provider, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (hash_value, source[:600], text, language, "faster-whisper", iso_now()),
        )
        conn.commit()


def _run_worker(args: list[str], *, timeout: int = 600) -> dict[str, Any] | None:
    """派子进程跑 voice worker，返回最后一行 JSON；失败返回 None 并记日志。"""
    python = _voice_python()
    if python is None:
        logger.error("语音 venv 未就绪：先建 %s 并 pip install faster-whisper edge-tts", DEFAULT_VOICE_PYTHON)
        return None
    cmd = [python, str(WORKER), *args]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace"
        )
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        logger.error("语音 worker 执行失败: %s", exc)
        return None
    if proc.returncode != 0:
        logger.error("语音 worker 退出码 %s: %s", proc.returncode, proc.stderr.strip()[-400:])
        return None
    for line in reversed(proc.stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    logger.error("语音 worker 没有输出可解析 JSON: %s", proc.stdout.strip()[-200:])
    return None


def available() -> dict[str, Any]:
    """doctor 用：voice venv、worker 与各后端在本机是否可加载。"""
    python = _voice_python()
    info: dict[str, Any] = {
        "voice_python": python,
        "worker": str(WORKER),
        "worker_exists": WORKER.exists(),
        "ready": False,
        "stt_ready": False,
        "tts_ready": False,
        "backends": None,
    }
    if python and WORKER.exists():
        info["backends"] = _run_worker(["probe"], timeout=30)
        if info["backends"]:
            info["stt_ready"] = bool(info["backends"].get("onnx_whisper"))
            info["tts_ready"] = bool(info["backends"].get("edge_tts"))
            # 转写走 onnxruntime Whisper（faster-whisper 被 WDAC 拦），ready 以「真有能跑的能力」为准
            info["ready"] = info["stt_ready"] or info["tts_ready"]
    return info


def transcribe(path: str | Path, *, model: str = "small", language: str | None = None) -> str | None:
    """离线转写一段音频为文本；命中缓存直接返回。失败返回 None。"""
    init()
    path = Path(path)
    if not path.exists():
        logger.error("音频不存在: %s", path)
        return None
    hash_value = _hash_audio(path)
    cached = _lookup([hash_value])
    if hash_value in cached:
        return cached[hash_value]

    args = ["transcribe", "--audio=" + str(path), "--model-dir=" + model_dir()]
    if language:
        args += ["--language=" + language]
    data = _run_worker(args)
    if data is None:
        return None
    text = (data.get("text") or "").strip()
    if text:
        _store(hash_value, str(path), text, data.get("language"))
    return text or None


def transcribe_segments(path: str | Path, *, model: str = "small", language: str | None = None) -> dict[str, Any] | None:
    """带时间戳的转写（视频字幕用），不走文本缓存。"""
    path = Path(path)
    if not path.exists():
        return None
    args = ["transcribe", "--audio=" + str(path), "--model-dir=" + model_dir()]
    if language:
        args += ["--language=" + language]
    return _run_worker(args)


def speak(text: str, *, voice: str = "zh-CN-XiaoxiaoNeural", out: str | Path | None = None) -> bytes | None:
    """把文本朗读成音频（edge-tts）；out 给定时落盘，未给定时用临时文件后返回字节。"""
    if not text or not text.strip():
        return None
    if out:
        target = Path(out)
        own_tmp = False
    else:
        fd, tmp = tempfile.mkstemp(suffix=".mp3", prefix="sourcing-tts-")
        os.close(fd)
        target = Path(tmp)
        own_tmp = True
    try:
        args = ["speak", "--text=" + text, "--voice=" + voice, "--out=" + str(target)]
        data = _run_worker(args, timeout=120)
        if data is None:
            return None
        return target.read_bytes()
    except OSError:
        return None
    finally:
        if own_tmp and target.exists():
            target.unlink(missing_ok=True)


def _fmt_srt(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def video_subtitle(video: str | Path, *, model: str = "small", language: str | None = None) -> str | None:
    """给视频生成 SRT 字幕：ffmpeg 抽音轨 → 转写带时间戳 → 拼 SRT。失败返回 None。"""
    video = Path(video)
    if not video.exists():
        logger.error("视频不存在: %s", video)
        return None
    with tempfile.TemporaryDirectory(prefix="sourcing-sub-") as tmp:
        wav = Path(tmp) / "audio.wav"
        try:
            ff = subprocess.run(
                ["ffmpeg", "-y", "-i", str(video), "-ac", "1", "-ar", "16000", str(wav)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            logger.error("ffmpeg 抽音轨失败（确认 ffmpeg 在 PATH）: %s", exc)
            return None
        if ff.returncode != 0:
            logger.error("ffmpeg 抽音轨失败: %s", ff.stderr.strip()[-200:])
            return None
        data = transcribe_segments(wav, model=model, language=language)
        if data is None:
            return None
        segments = data.get("segments") or []
        blocks = []
        for idx, seg in enumerate(segments, start=1):
            text = (seg.get("text") or "").strip()
            if not text:
                continue
            blocks.append(f"{idx}\n{_fmt_srt(float(seg.get('start', 0)))} --> {_fmt_srt(float(seg.get('end', 0)))}\n{text}\n")
        return "\n".join(blocks) if blocks else None


__all__ = ["transcribe", "transcribe_segments", "speak", "video_subtitle", "available", "init"]
