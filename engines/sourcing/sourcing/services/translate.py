# -*- coding: utf-8 -*-
"""汉化层：把采集到的外文标题/摘要翻成中文，带落库缓存。

缓存按原文哈希存，同一句话只翻一次；provider 可换，默认 Google gtx + MyMemory 兜底。
翻译失败不阻断采集，原文字段照常展示。
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Iterable

from ..core.http import fetch_static
from ..core.news_text import summary_text
from ..storage import db

logger = logging.getLogger("sourcing.translate")

PLATFORM = "translate"          # settings.toml 里映射到 overseas 出口
MAX_CHARS = 450                 # 单次送翻长度，摘要截断
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS translations (
    hash       TEXT PRIMARY KEY,
    source     TEXT NOT NULL,
    zh         TEXT NOT NULL,
    provider   TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _hash(text: str) -> str:
    return hashlib.sha1(text.strip().encode("utf-8")).hexdigest()[:16]


def _is_chinese(text: str) -> bool:
    """中文占比够高就不翻（俄语/英语里偶尔夹中文的情况不算）。"""
    if not text:
        return True
    return len(CJK_RE.findall(text)) / max(len(text), 1) > 0.25


def init() -> None:
    with db.session() as conn:
        conn.executescript(_SCHEMA)
        conn.commit()


# ------------------------------------------------------------------ provider
def _google(text: str) -> str | None:
    query = urllib.parse.urlencode({"client": "gtx", "sl": "auto", "tl": "zh-CN", "dt": "t", "q": text})
    resp = fetch_static(f"https://translate.googleapis.com/translate_a/single?{query}", PLATFORM)
    data = json.loads(bytes(resp.body or b"").decode("utf-8", "ignore"))
    segments = data[0] or []
    out = "".join(seg[0] for seg in segments if seg and seg[0])
    return out.strip() or None


def _mymemory(text: str) -> str | None:
    query = urllib.parse.urlencode({"q": text, "langpair": "en|zh-CN"})
    resp = fetch_static(f"https://api.mymemory.translated.net/get?{query}", PLATFORM)
    data = json.loads(bytes(resp.body or b"").decode("utf-8", "ignore"))
    out = (data.get("responseData") or {}).get("translatedText") or ""
    return out.strip() or None


PROVIDERS = (("google", _google), ("mymemory", _mymemory))


def _lookup(hashes: Iterable[str]) -> dict[str, str]:
    hashes = [h for h in hashes if h]
    if not hashes:
        return {}
    placeholders = ",".join("?" for _ in hashes)
    with db.session() as conn:
        rows = conn.execute(
            f"SELECT hash, zh FROM translations WHERE hash IN ({placeholders})", hashes
        ).fetchall()
    return {row["hash"]: row["zh"] for row in rows}


def _store(hash_value: str, source: str, zh: str, provider: str) -> None:
    from ..core.types import iso_now

    with db.session() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO translations (hash, source, zh, provider, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (hash_value, source[:600], zh, provider, iso_now()),
        )
        conn.commit()


def translate(text: str | None) -> str | None:
    """单条翻译，命中缓存直接返回。"""
    if not text or _is_chinese(text):
        return None
    origin = text.strip()[:MAX_CHARS]
    hash_value = _hash(origin)
    cached = _lookup([hash_value])
    if hash_value in cached:
        return cached[hash_value]
    for name, fn in PROVIDERS:
        try:
            zh = fn(origin)
        except Exception as exc:  # 换下一个 provider
            logger.info("翻译失败(%s): %s", name, exc)
            continue
        if zh and not _is_chinese(zh):
            continue
        if zh:
            _store(hash_value, origin, zh, name)
            return zh
    return None


def warm(items: list[Any], *, workers: int = 4) -> int:
    """把一批 Item 的标题/摘要送翻并落缓存（不返回值，读路径靠 zh_map 取）。

    并发只用于互相独立的句子；fetch_static 自带令牌桶，速率仍受 settings 约束。
    """
    if not items:
        return 0
    init()
    texts: list[str] = []
    for item in items:
        for raw in (item.title, summary_text((item.desc or "").split("\n\n", 1)[0])):
            text = (raw or "").strip()[:MAX_CHARS]
            if text and not _is_chinese(text):
                texts.append(text)
    if not texts:
        return 0

    unique = list(dict.fromkeys(texts))
    cached = _lookup([_hash(t) for t in unique])
    todo = [t for t in unique if _hash(t) not in cached]
    if not todo:
        return 0

    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for zh in pool.map(translate, todo):
            if zh:
                done += 1
    logger.info("汉化 %s 条（本批待翻 %s）", done, len(todo))
    return done


def zh_map(texts: Iterable[str | None]) -> dict[str, str]:
    """读路径用：给一批原文批量取译文（不触发翻译）。"""
    pairs = [(t.strip()[:MAX_CHARS], _hash(t.strip()[:MAX_CHARS])) for t in texts if t and t.strip()]
    cached = _lookup([h for _, h in pairs])
    return {zh_text: cached[h] for zh_text, h in pairs if h in cached}
