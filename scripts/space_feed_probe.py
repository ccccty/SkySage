#!/usr/bin/env python
"""太空域信源可用性探测（只读，不写库、不改配置）。

读 engines/sourcing/config/intel_feeds.json 中 section=航天 或 id 以 space 开头的源，
并发 GET 拉取并解析 RSS 2.0 / Atom / RDF，把每条源的结果写到
audit/space-sources/feed-probe-YYYYMMDD.json。

字段：
  id, url, section, status, http_code, items, recent_items_30d,
  space_relevance, error
status 取值：ok / empty / http_error / network_error / parse_error
space_relevance = 命中太空词表的标题数 / 该源标题总数（0.0-1.0）

用法：
  python scripts/space_feed_probe.py
  python scripts/space_feed_probe.py --proxy http://127.0.0.1:7897 --limit 15
  python scripts/space_feed_probe.py --only-new --concurrency 8 --timeout 20
  python scripts/space_feed_probe.py --out audit/space-sources/feed-probe-20261208-proxy.json

--only-new 的口径：只探测此前所有 feed-probe-*.json 里都没出现过的 id（首次运行等于全量）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FEEDS_JSON = ROOT / "engines" / "sourcing" / "config" / "intel_feeds.json"
AUDIT_DIR = ROOT / "audit" / "space-sources"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
MAX_BYTES = 4 * 1024 * 1024

# 太空相关词表：英文按词边界，中文按子串。命中即计入 space_relevance 分子。
SPACE_WORDS_EN = (
    "satellite", "orbit", "orbital", "space", "spacecraft", "launch", "debris",
    "constellation", "ssa", "spacecraft", "rocket", "payload", "cubesat",
    "smallsat", "geo", "leo", "meo", "apsis", "maneuver", "conjunction",
    "anti-satellite", "asat", "spacecraft", "telemetry", "gnss", "gps",
    "space force", "space command", "space domain", "lunar", "iss",
)
SPACE_WORDS_ZH = (
    "卫星", "轨道", "航天", "太空", "空间站", "运载", "火箭", "发射", "碎片",
    "星座", "太空态势", "编目", "反卫", "飞船", "探月", "载荷", "航天器",
    "空间目标", "深空", "近地", "同步轨道", "导航",
)
_ASCII_RE = re.compile(r"^[a-z0-9][a-z0-9 .\-/&]*$")
_EN_PATTERNS = tuple(
    re.compile(r"(?<![a-z0-9])" + re.escape(w) + r"(?:es|s)?(?![a-z0-9])") for w in SPACE_WORDS_EN
)


def space_hit(text: str) -> bool:
    low = str(text or "").casefold()
    if any(w in low for w in SPACE_WORDS_ZH):
        return True
    return any(p.search(low) for p in _EN_PATTERNS)


def load_feeds() -> list[dict]:
    data = json.loads(FEEDS_JSON.read_text("utf-8"))
    rows = []
    for feed in data.get("feeds", []):
        fid = str(feed.get("id", ""))
        section = str(feed.get("section", ""))
        if section == "航天" or fid.startswith("space"):
            rows.append(
                {
                    "id": fid,
                    "name": str(feed.get("name", "")),
                    "url": str(feed.get("url", "")),
                    "section": section,
                }
            )
    return rows


def seen_ids() -> set[str]:
    """此前所有 audit 记录里出现过的 id。"""
    seen: set[str] = set()
    if not AUDIT_DIR.exists():
        return seen
    for path in sorted(AUDIT_DIR.glob("feed-probe-*.json")):
        try:
            payload = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        for row in payload.get("feeds", []):
            fid = str(row.get("id", ""))
            if fid:
                seen.add(fid)
    return seen


def fetch(url: str, proxy: str | None, timeout: float) -> tuple[int, str, bytes]:
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    else:
        handlers.append(urllib.request.ProxyHandler({}))
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
            "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
        },
    )
    with opener.open(req, timeout=timeout) as resp:
        body = resp.read(MAX_BYTES)
        return int(resp.getcode() or 0), str(resp.headers.get("Content-Type", "")), body


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def parse_feed(body: bytes) -> tuple[int, list[str], list[datetime]]:
    """返回 (条目数, 标题列表, 发布日期列表)。解析失败抛 ValueError。"""
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        raise ValueError(f"xml: {exc}") from exc
    items = [el for el in root.iter() if _local(el.tag) in ("item", "entry")]
    titles: list[str] = []
    dates: list[datetime] = []
    for item in items:
        title = ""
        stamp = ""
        for child in item:
            tag = _local(child.tag)
            if tag == "title" and not title:
                title = (child.text or "").strip()
            elif tag in ("pubDate", "published", "updated", "date", "created") and not stamp:
                stamp = (child.text or "").strip()
        titles.append(title)
        if stamp:
            parsed = to_datetime(stamp)
            if parsed is not None:
                dates.append(parsed)
    return len(items), titles, dates


def to_datetime(value: str) -> datetime | None:
    raw = value.strip()
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw)
        if dt is not None:
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        pass
    candidate = raw.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(candidate)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def probe(feed: dict, proxy: str | None, timeout: float) -> dict:
    row = {
        "id": feed["id"],
        "url": feed["url"],
        "section": feed["section"],
        "status": "network_error",
        "http_code": 0,
        "items": 0,
        "recent_items_30d": 0,
        "space_relevance": 0.0,
        "error": "",
    }
    started = time.time()
    try:
        code, _ctype, body = fetch(feed["url"], proxy, timeout)
        row["http_code"] = code
        if code != 200:
            row["status"] = "http_error"
            row["error"] = f"HTTP {code}"
            return row
    except urllib.error.HTTPError as exc:
        row["http_code"] = int(exc.code)
        row["status"] = "http_error"
        row["error"] = f"HTTP {exc.code}"
        return row
    except Exception as exc:  # noqa: BLE001 网络异常一律记原文
        row["status"] = "network_error"
        row["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
        return row
    try:
        items, titles, dates = parse_feed(body)
    except ValueError as exc:
        row["status"] = "parse_error"
        row["error"] = str(exc)[:160]
        return row
    row["items"] = items
    deadline = datetime.now(timezone.utc) - timedelta(days=30)
    row["recent_items_30d"] = sum(1 for dt in dates if dt >= deadline)
    if titles:
        row["space_relevance"] = round(sum(1 for t in titles if space_hit(t)) / len(titles), 3)
    row["status"] = "ok" if items else "empty"
    if not dates:
        row["error"] = "no dated items"
    row["elapsed_s"] = round(time.time() - started, 2)
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="太空域信源可用性探测")
    parser.add_argument("--proxy", default="", help="http 代理，例如 http://127.0.0.1:7897")
    parser.add_argument("--limit", type=int, default=0, help="只探测前 N 条（0 = 全部）")
    parser.add_argument("--concurrency", type=int, default=8, help="并发数，默认 8")
    parser.add_argument("--timeout", type=float, default=20.0, help="单源超时秒，默认 20")
    parser.add_argument("--only-new", action="store_true", help="只探测历史 audit 中未出现过的 id")
    parser.add_argument("--out", default="", help="输出文件路径（默认 audit/space-sources/feed-probe-YYYYMMDD.json）")
    args = parser.parse_args(argv)

    feeds = load_feeds()
    if args.only_new:
        known = seen_ids()
        feeds = [f for f in feeds if f["id"] not in known]
    if args.limit and args.limit > 0:
        feeds = feeds[: args.limit]
    if not feeds:
        print("scope 为空，无事可做")
        return 0

    proxy = args.proxy.strip() or None
    started = time.time()
    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        rows = list(pool.map(lambda f: probe(f, proxy, args.timeout), feeds))

    counts: dict[str, int] = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    payload = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "proxy": proxy or "",
        "scope": {
            "rule": "section == '航天' or id.startswith('space')",
            "feeds": len(rows),
            "only_new": bool(args.only_new),
            "limit": args.limit,
            "concurrency": args.concurrency,
            "timeout": args.timeout,
        },
        "summary": {
            "counts": counts,
            "ok": counts.get("ok", 0),
            "empty": counts.get("empty", 0),
            "http_error": counts.get("http_error", 0),
            "network_error": counts.get("network_error", 0),
            "parse_error": counts.get("parse_error", 0),
            "items_total": sum(r["items"] for r in rows),
            "recent_items_30d_total": sum(r["recent_items_30d"] for r in rows),
            "elapsed_s": round(time.time() - started, 2),
        },
        "feeds": rows,
    }
    if args.out:
        out_path = Path(args.out)
        if not out_path.is_absolute():
            out_path = ROOT / out_path
    else:
        out_path = AUDIT_DIR / f"feed-probe-{datetime.now().strftime('%Y%m%d')}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", "utf-8")

    print(f"探测 {len(rows)} 条，用时 {payload['summary']['elapsed_s']}s，结果 {out_path}")
    print("状态分布：", json.dumps(counts, ensure_ascii=False))
    for row in rows:
        print(
            f"  {row['status']:<13} {row['id']:<26} code={row['http_code']:<4} "
            f"items={row['items']:<3} 30d={row['recent_items_30d']:<3} "
            f"rel={row['space_relevance']:<5} {row['error'][:60]}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
