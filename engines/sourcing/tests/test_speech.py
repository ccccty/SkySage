"""speech 编排层测试：哈希缓存、优雅降级、SRT 时间戳、worker 缺位不抛错。

不依赖 voice venv / 模型 / ffmpeg，全部走「未就绪」分支，验证不阻断、可降级。
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_state: dict[str, object] = {}


def _setup() -> dict[str, object]:
    if _state:
        return _state
    tmp = Path(tempfile.mkdtemp(prefix="sourcing-speech-"))
    os.environ["SOURCING_DB"] = str(tmp / "t.db")
    os.environ["SOURCING_RAW_DIR"] = str(tmp / "raw")

    from sourcing.services import speech
    from sourcing.storage import db

    db.init_db()
    speech.init()
    _state.update({"speech": speech, "db": db, "tmp": tmp})
    return _state


def test_hash_deterministic() -> None:
    s = _setup()["speech"]
    tmp = _setup()["tmp"]
    a = tmp / "a.wav"
    b = tmp / "b.wav"
    a.write_bytes(b"hello")
    b.write_bytes(b"world")
    assert s._hash_audio(a) == s._hash_audio(a)
    assert s._hash_audio(a) != s._hash_audio(b)


def test_hash_full_content_not_collision() -> None:
    """回归：同大小、同首尾、中段不同的音频必须得到不同哈希（旧实现只哈希首尾会撞）。"""
    s = _setup()["speech"]
    tmp = _setup()["tmp"]
    head = b"A" * 100
    tail = b"Z" * 100
    a = tmp / "m1.wav"
    b = tmp / "m2.wav"
    a.write_bytes(head + b"MIDDLE_ONE" + tail)
    b.write_bytes(head + b"MIDDLE_TWO" + tail)
    assert a.stat().st_size == b.stat().st_size
    assert s._hash_audio(a) != s._hash_audio(b)


def test_transcribe_missing_file() -> None:
    s = _setup()["speech"]
    assert s.transcribe("D:\\__no_such_audio__.wav") is None


def test_transcribe_no_voice_python() -> None:
    s = _setup()["speech"]
    tmp = _setup()["tmp"]
    f = tmp / "x.wav"
    f.write_bytes(b"x")
    original = s._voice_python
    s._voice_python = lambda: None
    try:
        assert s.transcribe(f) is None
    finally:
        s._voice_python = original


def test_cache_hit_avoids_worker() -> None:
    s = _setup()["speech"]
    tmp = _setup()["tmp"]
    f = tmp / "c.wav"
    f.write_bytes(b"cacheme")
    s._store(s._hash_audio(f), str(f), "预置结果", "en")
    original = s._voice_python
    s._voice_python = lambda: None
    try:
        assert s.transcribe(f) == "预置结果"
    finally:
        s._voice_python = original


def test_srt_timestamp() -> None:
    s = _setup()["speech"]
    assert s._fmt_srt(0) == "00:00:00,000"
    assert s._fmt_srt(3661.5) == "01:01:01,500"
    assert s._fmt_srt(59.999) == "00:00:59,999"


def test_video_subtitle_missing_video() -> None:
    s = _setup()["speech"]
    assert s.video_subtitle("D:\\__no_video__.mp4") is None


def test_available_shape() -> None:
    s = _setup()["speech"]
    info = s.available()
    assert {"voice_python", "worker", "worker_exists", "ready"} <= set(info)
