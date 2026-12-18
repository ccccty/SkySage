# -*- coding: utf-8 -*-
"""第十六届中国航展（珠海，2026-12-07 至 12-13）定向采集。

走平台已配置的两条通道：
1. DeepSeek 官方检索（检索 -> 候选）；
2. 平台正文抓取 intelligence_content.fetch_article（候选 -> 正文，公网 IP 钉扎）。

入库 documents(kind='intel')，metadata 带 section='航展'、domain 与检索词，供研报取证。

用法：
    .venv\\Scripts\\python.exe -X utf8 scripts\\airshow_harvest.py --count 30 --fetch-body --body-cap 300
    .venv\\Scripts\\python.exe -X utf8 scripts\\airshow_harvest.py --dry-run --limit-queries 5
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

from backend import core, intelligence_content, retrieval  # noqa: E402

PROJECT = "prj_default"
OUT_DIR = ROOT / "audit" / "airshow-harvest"
TAG_RE = re.compile(r"<[^>]+>")

QUERIES = [
    # 届次与总体
    "第十六届中国航展 珠海 开幕",
    "2026中国航展 一展三区 参展规模",
    "中国航展 三十周年 2026",
    "珠海航展 2026 参展企业 数量 国家和地区",
    "珠海航展 2026 飞行表演 节目",
    # 主战航空装备与动力
    "歼-20A 首次亮相 中国航展 国产发动机",
    "歼-35A 真机 静态展示 珠海航展",
    "歼-35 舰载战斗机 航展 2026",
    "运-20B 首次 静态展示 货舱 航展",
    "运油-20A 空中加油 航展 飞行展示",
    "空警-600 舰载预警机 航展 首次",
    "直-20T 突击型直升机 陆军 航展",
    "直-20F 反潜直升机 航展",
    "教-15 教练机 首次 航展",
    "612 预警雷达 航展 首次展出",
    "歼-16 歼-10C 航展 飞行展示 2026",
    "航空发动机 航展 2026 涡扇 太行",
    "中国航发 航展 2026 发动机 展品",
    # 无人系统与低空经济
    "航展 2026 无人机 首次亮相 察打一体",
    "珠海航展 无人机 蜂群 演示 2026",
    "航展 反无人机 激光 微波 装备 2026",
    "珠海航展 2026 无人艇 无人潜航器",
    "低空经济 航展 2026 eVTOL 飞行汽车",
    "珠海航展 低空经济 签约 项目 2026",
    "亿航 峰飞 小鹏汇天 航展 2026",
    "航展 2026 无人作战 体系 展示",
    # 海上装备与舰载航空
    "中国航展 海上装备展区 首次 舰艇",
    "航展 2026 海军 主战水面舰艇 展示",
    "珠海航展 2026 舰载 直升机 反潜",
    "航展 2026 两栖 登陆 装备 海上演示",
    # 航天与防空反导
    "航展 2026 防空 反导 系统 红旗",
    "珠海航展 2026 商业航天 火箭 卫星",
    "航展 2026 航天科技 航天科工 展品",
    "航展 2026 高超声速 导弹 展出",
    # 产业与交易
    "第十六届中国航展 签约 金额 成交",
    "珠海航展 2026 订单 飞机 成交 架",
    "航展 2026 国际合作 出口 军贸",
    "珠海航展 2026 观众 人数 门票",
    "珠海航展 2026 现场 最新 消息",
    "珠海航展 2026年12月10日",
    "珠海航展 2026年12月11日",
    "珠海航展 2026 闭幕 成果",
]

JUNK = re.compile(
    r"招标|中标|采购公告|采购结果|竞标|询价|单一来源|门票|门票价格|搭建服务|接待综合服务|"
    r"酒店|房价|民宿|机票|志愿者|交通管制|停车|摆渡|直播预约|宣传合作|服务合同|"
    r"竞价|公示|标段|供应商|造价|监理|保险采购|安保服务|保洁")

DOMAINS = {
    "A_主战航空装备与动力": ("歼-20", "歼-35", "歼-16", "歼-10", "运-20", "运油-20", "空警-600", "空警600",
                        "直-20", "教-15", "教-10", "轰-6", "战斗机", "运输机", "预警机", "加油机",
                        "直升机", "教练机", "发动机", "涡扇", "涡轴", "太行", "中国航发", "航空工业",
                        "飞行表演", "舰载战斗机"),
    "B_无人系统与低空经济": ("无人机", "无人艇", "无人潜航", "无人系统", "蜂群", "反无人机", "反无人",
                       "激光武器", "微波", "eVTOL", "低空经济", "飞行汽车", "通航", "亿航", "峰飞",
                       "小鹏汇天", "察打一体", "巡飞弹", "机器狗", "无人战车"),
    "C_海上装备与舰载航空": ("海上装备", "舰艇", "驱逐舰", "护卫舰", "两栖", "登陆舰", "航母", "舰载",
                       "反潜", "水面舰", "海军", "潜艇", "海上演示", "无人艇编队"),
    "D_航天与防空反导": ("防空", "反导", "红旗", "HQ-", "高超声速", "高超音速", "导弹", "火箭", "卫星",
                     "商业航天", "航天科技", "航天科工", "长征", "星座", "反卫"),
    "E_产业与交易": ("签约", "成交", "订单", "合同", "金额", "亿元", "架", "出口", "军贸", "国际合作",
                 "观众", "参展企业", "展商", "展区面积", "首发", "首秀"),
}

AIRSHOW = re.compile(r"航展|珠海|airshow|中国国际航空航天博览会|中国航展", re.I)


def clean(value):
    text = TAG_RE.sub(" ", str(value or ""))
    return re.sub(r"\s+", " ", text).strip()


def url_key(value):
    try:
        parts = urlsplit(value or "")
        return (parts.netloc + parts.path).rstrip("/").casefold()
    except ValueError:
        return (value or "").casefold()


def domains_of(text):
    hits = []
    for name, words in DOMAINS.items():
        if any(word.lower() in text.lower() for word in words):
            hits.append(name)
    return hits


def fetch_body(url, title):
    try:
        body, _ = intelligence_content.fetch_article(url, title)
        return clean(body)
    except Exception:
        return ""


def store(hit, query, stats, dry_run, body=""):
    title = clean(hit.get("title"))[:300]
    url = str(hit.get("url") or "").strip()
    snippet = clean(hit.get("snippet"))[:1200]
    hay = title + " " + snippet
    if not title or not url.startswith("http"):
        stats["skipped"] += 1
        return None
    if url_key(url) in stats["_urls"]:
        stats["duplicate"] += 1
        return None
    stats["_urls"].add(url_key(url))
    if JUNK.search(title) or JUNK.search(snippet[:200]):
        stats["filtered"] += 1
        return None
    if not AIRSHOW.search(hay):
        stats["off_topic"] += 1
        return None
    domains = domains_of(hay)
    core_domains = [name for name in domains if not name.startswith("E_")]
    if core_domains:
        domains = core_domains
    if not domains:
        stats["off_domain"] += 1
        return None
    text = body or snippet or title
    if len(text.strip()) < 60:
        stats["thin"] += 1
        return None
    source = urlsplit(url).hostname or "检索"
    profile = intelligence_content.prepare(title, text, platform="dsh_search", provider=source,
                                           scope="web_article" if body else "feed_excerpt")
    rendered = profile["body"] or text
    metadata = {
        "title": title, "original_url": url, "source": source, "platform": "dsh_search",
        "section": "航展", "category": "中国航展", "topic": "第十六届中国航展",
        "published_at": clean(hit.get("published_at")) or None, "imported_at": core.now(),
        "collect_channel": "deepseek_search", "search_query": query,
        "search_provider": clean(hit.get("provider_id")) or "deepseek_web",
        "airshow_domains": domains, "airshow_score": len(domains),
        "has_body": bool(body), "harvested_by": "airshow_harvest",
    }
    metadata.update(intelligence_content.metadata_fields(profile))
    if dry_run:
        stats["stored"] += 1
        for name in domains:
            stats["by_domain"][name] = stats["by_domain"].get(name, 0) + 1
        return {"title": title, "domains": domains, "url": url}
    record = core.store_document(PROJECT, title, rendered, url=url, kind="intel",
                                 metadata=metadata, keep_current=True)
    if record["duplicate"]:
        stats["duplicate"] += 1
        return None
    stats["stored"] += 1
    for name in domains:
        stats["by_domain"][name] = stats["by_domain"].get(name, 0) + 1
    if body:
        stats["with_body"] += 1
    return {"title": title, "domains": domains, "url": url}


def main(argv=None):
    parser = argparse.ArgumentParser(description="珠海航展定向采集（DeepSeek 检索 + 平台正文抓取）")
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--limit-queries", type=int, default=0)
    parser.add_argument("--sleep", type=float, default=0.6)
    parser.add_argument("--fetch-body", action="store_true")
    parser.add_argument("--body-cap", type=int, default=200)
    parser.add_argument("--body-workers", type=int, default=6)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--report", default="")
    args = parser.parse_args(argv)

    core.init()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    queries = QUERIES[: args.limit_queries] if args.limit_queries else QUERIES
    stats = {"stored": 0, "duplicate": 0, "filtered": 0, "off_topic": 0, "off_domain": 0,
             "thin": 0, "skipped": 0, "with_body": 0, "queries": len(queries),
             "by_domain": {}, "_urls": set(), "errors": [], "hits": []}
    started = time.time()
    pending = []
    for index, query in enumerate(queries, 1):
        try:
            hits = retrieval.remote_search(query, max(1, min(args.count, 50)))
        except Exception as exc:  # noqa: BLE001
            stats["errors"].append({"query": query, "error": "%s: %s" % (type(exc).__name__, str(exc)[:120])})
            time.sleep(args.sleep)
            continue
        for hit in hits or []:
            if isinstance(hit, dict):
                pending.append((hit, query))
        print("检索 %d/%d：候选 %d" % (index, len(queries), len(pending)), flush=True)
        time.sleep(args.sleep)

    bodies = {}
    if args.fetch_body and pending:
        selected = pending[: args.body_cap]
        with ThreadPoolExecutor(max_workers=max(1, args.body_workers)) as pool:
            futures = {pool.submit(fetch_body, str(hit.get("url")), clean(hit.get("title"))): i
                       for i, (hit, _) in enumerate(selected)}
            for future, i in futures.items():
                bodies[i] = future.result()
        print("正文抓取：%d/%d 篇有正文" % (sum(1 for v in bodies.values() if v), len(selected)), flush=True)

    for index, (hit, query) in enumerate(pending):
        row = store(hit, query, stats, args.dry_run, body=bodies.get(index, ""))
        if row:
            stats["hits"].append(row)

    stats.pop("_urls", None)
    report = {"generated_at": core.now(), "elapsed_sec": round(time.time() - started, 1),
              "dry_run": bool(args.dry_run), "candidates": len(pending), **stats}
    suffix = args.report or datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    path = OUT_DIR / ("harvest-%s.json" % suffix)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    summary = {k: report[k] for k in ("queries", "candidates", "stored", "duplicate", "filtered",
                                      "off_topic", "off_domain", "thin", "with_body", "by_domain",
                                      "elapsed_sec")}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("报告：%s" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
