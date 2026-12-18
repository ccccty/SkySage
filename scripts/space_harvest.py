# -*- coding: utf-8 -*-
"""太空态势与防护定向采集：拉航天板块信源，过相关性闸门与太空域标签后入库。

为什么不走 8700：
1. 8700 的 defense_news 平台配置指向 127.0.0.1:7897 代理，该代理当前不在监听，
   全部信源报 "Failed to connect over proxy"，采集为空；
2. 8700 的 collect 对 698 个信源串行执行，失败源按 20 秒超时重试 2 次，一轮要跑一小时。
本脚本用并发拉取 + 短超时，只处理需要的信源，入库走平台同一套闸门与正文规范化。

用法：
    python scripts/space_harvest.py --space-only            # 只拉航天板块 64 个源
    python scripts/space_harvest.py --all --per-feed 30     # 全部 698 个源
    python scripts/space_harvest.py --dry-run --space-only  # 只统计不入库
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from backend import core, intelligence_content, intel_filter, intel_taxonomy, space_taxonomy  # noqa: E402

FEEDS = ROOT / "engines" / "sourcing" / "config" / "intel_feeds.json"
OUT_DIR = ROOT / "audit" / "space-harvest"
PROJECT = "prj_default"
TAG_RE = re.compile(r"<[^>]+>")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"


def clean(value):
    if not value:
        return ""
    text = TAG_RE.sub(" ", str(value))
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def load_feeds(space_only=False):
    data = json.loads(FEEDS.read_text("utf-8"))
    feeds = data.get("feeds") if isinstance(data, dict) else data
    rows = []
    for feed in feeds or []:
        if not isinstance(feed, dict) or not feed.get("url"):
            continue
        section = str(feed.get("section") or "")
        if space_only and not (section == "航天" or str(feed.get("id", "")).startswith("space")):
            continue
        rows.append({"id": str(feed.get("id") or ""), "name": str(feed.get("name") or ""),
                     "url": str(feed["url"]), "section": section})
    return rows


def parse_feed(raw: bytes):
    """RSS2 / Atom / RDF 都归一成 [{title, link, desc, published}]。"""
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError:
        return []
    entries = []
    for node in root.iter():
        tag = node.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        title = link = desc = published = ""
        for child in node:
            name = child.tag.split("}")[-1]
            if name == "title":
                title = clean(child.text)
            elif name == "link":
                href = child.get("href")
                link = href or clean(child.text)
            elif name in ("description", "summary", "content"):
                if not desc:
                    desc = clean(child.text)
            elif name in ("pubDate", "published", "updated", "date"):
                published = clean(child.text) or published
        if title and link:
            entries.append({"title": title, "link": link, "desc": desc, "published": published})
    return entries


def to_time(value):
    if not value:
        return ""
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return ""
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def fetch(feed, per_feed, timeout, retries=1):
    last = ""
    for attempt in range(retries + 1):
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True, trust_env=False,
                              headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"}) as client:
                response = client.get(feed["url"])
            if response.status_code != 200:
                last = "HTTP %d" % response.status_code
                continue
            entries = parse_feed(response.content)[:per_feed]
            return {"id": feed["id"], "name": feed["name"], "url": feed["url"], "status": "ok",
                    "items": len(entries), "anchor": entries, "error": ""}
        except Exception as exc:  # noqa: BLE001 - 单源失败不影响整批
            last = "%s: %s" % (type(exc).__name__, str(exc)[:80])
        time.sleep(0.5)
    return {"id": feed["id"], "name": feed["name"], "url": feed["url"], "status": "error",
            "items": 0, "anchor": [], "error": last}


def store(entry, feed, stats, dry_run):
    title = entry["title"][:300]
    desc = entry["desc"][:4000]
    url = entry["link"]
    host = urlsplit(url).hostname or ""
    gate = intel_filter.verdict(title, desc, feed["name"], "航天")
    if not gate["keep"]:
        stats["filtered"] += 1
        return None
    tag = space_taxonomy.tag(title + "\n" + desc)
    if not tag.get("space_domain"):
        stats["off_space"] += 1
        return None
    published = to_time(entry["published"])
    profile = intelligence_content.prepare(title, desc, platform="rss", provider=feed["name"], scope="feed_excerpt")
    body = profile["body"] or desc
    if len(body.strip()) < 40:
        stats["thin"] += 1
        return None
    countries, models = intel_taxonomy.extract(title + " " + desc)
    metadata = {
        "title": title, "original_url": url, "source": feed["name"], "platform": "rss",
        "section": "航天", "category": "航天领域", "topic": "太空态势",
        "published_at": published or None, "imported_at": core.now(),
        "countries": countries, "models": models,
        "feed_id": feed.get("id", ""), "feed_section": feed.get("section", ""),
        "space_domain": tag["space_domain"], "space_nodes": tag["space_nodes"],
        "space_hits": tag["space_hits"], "space_score": tag.get("space_score", 0),
        "harvested_by": "space_harvest",
    }
    metadata.update(intelligence_content.metadata_fields(profile))
    if dry_run:
        return {"title": title, "domain": tag["space_domain"]}
    record = core.store_document(PROJECT, title, body, url=url, kind="intel",
                                 metadata=metadata, keep_current=True)
    if record["duplicate"]:
        stats["duplicate"] += 1
        return None
    stats["stored"] += 1
    stats["by_domain"][tag["space_domain"]] = stats["by_domain"].get(tag["space_domain"], 0) + 1
    stats["by_host"][host] = stats["by_host"].get(host, 0) + 1
    return {"title": title, "domain": tag["space_domain"], "url": url}


def main(argv=None):
    parser = argparse.ArgumentParser(description="太空态势与防护定向采集")
    parser.add_argument("--space-only", action="store_true", help="只处理航天板块与 space_ 前缀信源")
    parser.add_argument("--all", action="store_true", help="处理全部信源")
    parser.add_argument("--per-feed", type=int, default=30, help="单源最多取多少条（默认 30）")
    parser.add_argument("--workers", type=int, default=16, help="并发数（默认 16）")
    parser.add_argument("--timeout", type=float, default=10.0, help="单请求超时秒（默认 10）")
    parser.add_argument("--limit-feeds", type=int, default=0, help="只跑前 N 个源，调试用")
    parser.add_argument("--dry-run", action="store_true", help="只统计不入库")
    parser.add_argument("--report", default="", help="报告文件名后缀")
    args = parser.parse_args(argv)

    feeds = load_feeds(space_only=args.space_only and not args.all)
    if args.limit_feeds:
        feeds = feeds[: args.limit_feeds]

    core.init()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    started = time.time()
    stats = {"stored": 0, "duplicate": 0, "filtered": 0, "off_space": 0, "thin": 0,
             "by_domain": {}, "by_host": {}}
    results = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = [pool.submit(fetch, feed, args.per_feed, args.timeout) for feed in feeds]
        for index, future in enumerate(futures, 1):
            row = future.result()
            results.append({k: row[k] for k in ("id", "name", "url", "status", "items", "error")})
            for entry in row["anchor"]:
                store(entry, row, stats, args.dry_run)
            if index % 25 == 0:
                print("已处理 %d/%d 个源，入库 %d 条" % (index, len(feeds), stats["stored"]), flush=True)

    report = {
        "generated_at": core.now(), "scope": "all" if args.all else "space",
        "feeds": len(feeds), "ok": sum(1 for r in results if r["status"] == "ok"),
        "error": sum(1 for r in results if r["status"] == "error"),
        "raw_items": sum(r["items"] for r in results),
        "elapsed_sec": round(time.time() - started, 1),
        "dry_run": bool(args.dry_run), **stats,
        "sources": results,
    }
    suffix = args.report or datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    path = OUT_DIR / ("harvest-%s.json" % suffix)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("feeds", "ok", "error", "raw_items", "stored",
                                            "duplicate", "filtered", "off_space", "thin",
                                            "by_domain", "elapsed_sec")}, ensure_ascii=False, indent=1))
    print("报告：%s" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
