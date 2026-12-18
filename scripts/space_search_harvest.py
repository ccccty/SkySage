# -*- coding: utf-8 -*-
"""太空态势与防护定向检索采集：走平台已配置的 DeepSeek 官方检索通道。

信源侧的现实约束（2026-12-08 实测）：
- 8700 的 defense_news 平台走 127.0.0.1:7897 代理，该代理不在监听，采集全空；
- Google News / Bing News 的 RSS 直连不可达；GDELT DOC API 持续 429；
- 可达的航天垂类 RSS 仅 15/64，单轮不足 200 条。
可用通道：平台系统设置里的 DeepSeek 检索（search_api_key 已配置），单查询最多 50 条，
带标题、链接、摘要与发布时间。

用法：
    python scripts/space_search_harvest.py --dry-run --limit-queries 3
    python scripts/space_search_harvest.py --count 20 --fetch-body --body-cap 600
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import core, intelligence_content, intel_filter, intel_taxonomy, retrieval, space_taxonomy  # noqa: E402

KEYWORDS = ROOT / "config" / "space_keywords.json"
OUT_DIR = ROOT / "audit" / "space-harvest"
PROJECT = "prj_default"
TAG_RE = re.compile(r"<[^>]+>")


def clean(value):
    text = TAG_RE.sub(" ", str(value or ""))
    return re.sub(r"\s+", " ", text).strip()


def load_queries(limit=0):
    """切片的 70 条在前提；再按 47 个节点各补一条「节点名＋首词」，把长尾主题覆盖进来。"""
    data = json.loads(KEYWORDS.read_text("utf-8"))
    queries = []
    for slice_row in data.get("slices") or []:
        for query in slice_row.get("queries") or []:
            text = clean(query)[:120]
            if text and text not in queries:
                queries.append(text)
    for node in space_taxonomy.NODES:
        name = clean(node.get("name"))
        words = [clean(word) for word in (node.get("keywords_zh") or [])[:1]]
        words += [clean(word) for word in (node.get("keywords_en") or [])[:1]]
        for word in words:
            text = ("%s %s" % (name, word)).strip()[:120]
            if text and text not in queries:
                queries.append(text)
    # 专题题名与国别×节点组合：把各国动向这类跨节点的稿子也检索进来。
    for topic in getattr(space_taxonomy, "NODES", [])[:0]:
        pass
    for country in ("美国", "俄罗斯", "中国", "日本", "印度", "欧洲"):
        for node in space_taxonomy.NODES[:8]:
            text = ("%s %s" % (country, clean(node.get("name"))))[:120]
            if text not in queries:
                queries.append(text)
    if limit:
        queries = queries[:limit]
    return queries


def url_key(value):
    try:
        parts = urlsplit(value or "")
        return (parts.netloc + parts.path).rstrip("/").casefold()
    except ValueError:
        return (value or "").casefold()


def fetch_body(url, title):
    try:
        body, _ = intelligence_content.fetch_article(url, title)
        return clean(body)
    except Exception:
        return ""


def store(hit, query, stats, dry_run, body=""):
    title = clean(hit.get("title"))[:300]
    url = str(hit.get("url") or "").strip()
    snippet = clean(hit.get("snippet"))[:1500]
    if not title or not url.startswith("http"):
        stats["skipped"] += 1
        return None
    if url_key(url) in stats["_urls"]:
        stats["duplicate"] += 1
        return None
    stats["_urls"].add(url_key(url))
    source = urlsplit(url).hostname or "检索"
    gate = intel_filter.verdict(title, snippet, source, "航天")
    # 太空域采集以 space_taxonomy 的语义判定为主口径；intel_filter 只当噪声闸用
    # （军语缺失不算拒收，站内聚合页与动物园/体育这类噪声仍拒）。
    if gate["reason"] in ("junk", "noise"):
        stats["filtered"] += 1
        return None
    tag = space_taxonomy.tag(title + "\n" + snippet)
    if not tag.get("space_domain"):
        stats["off_space"] += 1
        return None
    text = body or snippet or title
    if len(text.strip()) < 40:
        stats["thin"] += 1
        return None
    profile = intelligence_content.prepare(title, text, platform="dsh_search", provider=source,
                                          scope="web_article" if body else "feed_excerpt")
    rendered = profile["body"] or text
    countries, models = intel_taxonomy.extract(title + " " + snippet)
    published = clean(hit.get("published_at"))
    metadata = {
        "title": title, "original_url": url, "source": source, "platform": "dsh_search",
        "section": "航天", "category": "航天领域", "topic": "太空态势",
        "published_at": published or None, "imported_at": core.now(),
        "countries": countries, "models": models,
        "collect_channel": "deepseek_search", "search_query": query,
        "search_provider": clean(hit.get("provider_id")) or "deepseek_web",
        "space_domain": tag["space_domain"], "space_nodes": tag["space_nodes"],
        "space_hits": tag["space_hits"], "space_score": tag.get("space_score", 0),
        "harvested_by": "space_search_harvest",
    }
    metadata.update(intelligence_content.metadata_fields(profile))
    if dry_run:
        stats["stored"] += 1
        stats["by_domain"][tag["space_domain"]] = stats["by_domain"].get(tag["space_domain"], 0) + 1
        return {"title": title, "domain": tag["space_domain"]}
    record = core.store_document(PROJECT, title, rendered, url=url, kind="intel",
                                 metadata=metadata, keep_current=True)
    if record["duplicate"]:
        stats["duplicate"] += 1
        return None
    stats["stored"] += 1
    stats["by_domain"][tag["space_domain"]] = stats["by_domain"].get(tag["space_domain"], 0) + 1
    if body:
        stats["with_body"] += 1
    return {"title": title, "domain": tag["space_domain"], "url": url}


def main(argv=None):
    parser = argparse.ArgumentParser(description="太空域定向检索采集（DeepSeek 官方检索）")
    parser.add_argument("--count", type=int, default=20, help="单查询取多少条（1-50）")
    parser.add_argument("--limit-queries", type=int, default=0, help="只跑前 N 个查询")
    parser.add_argument("--sleep", type=float, default=0.6, help="查询间隔秒")
    parser.add_argument("--fetch-body", action="store_true", help="抓原文正文（升级为 web_article）")
    parser.add_argument("--body-cap", type=int, default=400, help="最多抓多少篇正文")
    parser.add_argument("--body-workers", type=int, default=8)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--report", default="")
    args = parser.parse_args(argv)

    core.init()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    queries = load_queries(args.limit_queries)
    stats = {"stored": 0, "duplicate": 0, "filtered": 0, "off_space": 0, "thin": 0,
             "skipped": 0, "with_body": 0, "queries": len(queries),
             "by_domain": {}, "_urls": set(), "errors": []}
    started = time.time()
    pending = []
    for index, query in enumerate(queries, 1):
        try:
            hits = retrieval.remote_search(query, max(1, min(args.count, 50)))
        except Exception as exc:  # noqa: BLE001 - 单查询失败不影响整批
            stats["errors"].append({"query": query, "error": "%s: %s" % (type(exc).__name__, str(exc)[:120])})
            time.sleep(args.sleep)
            continue
        for hit in hits or []:
            if isinstance(hit, dict):
                pending.append((hit, query))
        if index % 10 == 0:
            print("已检索 %d/%d 个查询，候选 %d 条" % (index, len(queries), len(pending)), flush=True)
        time.sleep(args.sleep)

    bodies = {}
    if args.fetch_body and pending:
        selected = pending[: args.body_cap]
        with ThreadPoolExecutor(max_workers=max(1, args.body_workers)) as pool:
            futures = {pool.submit(fetch_body, str(hit.get("url")), clean(hit.get("title"))): index
                       for index, (hit, _) in enumerate(selected)}
            for future, index in futures.items():
                bodies[index] = future.result()
        print("正文抓取完成：%d/%d 篇有正文" % (sum(1 for v in bodies.values() if v), len(selected)), flush=True)

    for index, (hit, query) in enumerate(pending):
        store(hit, query, stats, args.dry_run, body=bodies.get(index, ""))

    stats.pop("_urls", None)
    report = {"generated_at": core.now(), "elapsed_sec": round(time.time() - started, 1),
              "dry_run": bool(args.dry_run), "candidates": len(pending), **stats}
    suffix = args.report or datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    path = OUT_DIR / ("search-%s.json" % suffix)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("queries", "candidates", "stored", "duplicate",
                                            "filtered", "off_space", "thin", "with_body",
                                            "by_domain", "elapsed_sec")}, ensure_ascii=False, indent=1))
    print("报告：%s" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
