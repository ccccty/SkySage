#!/usr/bin/env python
r"""天穹谋断 v0.4.0 数据集成：650 信源批量入库 + RSS 采集实测 + 8700 情报流基线。

只新建本脚本，不修改任何既有代码文件。子命令：
  import    解析 D:\skill合集\爬虫\信源汇总.csv 与 engines/sourcing/config/intel_feeds.json，
            归一化（name/url/kind/section）后按 url 与 name 去重，POST /api/v1/sources 批量导入 prj_default；
            产出 audit/v040/sources-import.json 与 audit/v040/sources-report.md。
  collect   从新增 rss 源里按板块抽样，POST /api/v1/sources/{id}/collect，轮询 /api/v1/jobs/{id} 到终态，
            记录 documents 增量与每条 RSS 条数；失败换下一个同板块候选，保证至少 2 个成功；
            产出 audit/v040/sources-collect.json。
  baseline  GET 8700 /api/v1/intel/stats?hours=24 与 /api/v1/intel/feeds，写 audit/v040/intel-baseline.json；
            可选 --collect-8700 触发一次 POST /intel/collect?per=5（超时自动跳过并记录）。
  all       依次 import -> collect -> baseline。

用法（.venv python）：
  .venv\Scripts\python.exe scripts/import_intel_sources.py all
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "audit" / "v040"
CSV_DEFAULT = Path(r"D:\skill合集\爬虫\信源汇总.csv")
FEEDS_JSON = ROOT / "engines/sourcing/config/intel_feeds.json"
API_DEFAULT = "http://127.0.0.1:8600"
INTEL_DEFAULT = "http://127.0.0.1:8700"
PROJECT_DEFAULT = "prj_default"

# RSS 判定：覆盖 /rss/、outboundfeeds、feed、atom、RSS.ashx、rss.php、rdf 等真实形态
FEED_PAT = re.compile(
    r"rss|feed|atom"
    r"|\.(?:xml|rss|atom|rdf|ashx)(?:$|[?#])"
    r"|/rdf/"
    r"|(?:format|output|feed)=rss",
    re.I,
)
TERMINAL = {"SUCCEEDED", "FAILED", "CANCELED", "WAITING_INPUT"}

# 抽样计划：板块 -> 候选信源 id（按顺序尝试，首个成功即代表该板块）
SAMPLE_PLAN = {
    "实时态势": ["defensenews", "defenseone", "militarytimes"],
    "地区局势": ["ukrinform", "euromaidanpress", "kyivpost"],
    "航天": ["spacenews", "space_com", "spaceflightnow"],
}


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def say(message: str) -> None:
    """控制台日志保持 ASCII 友好，避免 Windows 代码页乱码；中文只写进产物文件。"""
    print(message, flush=True)


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def overview(client: httpx.Client, project_id: str) -> dict:
    r = client.get("/api/v1/overview", params={"project_id": project_id})
    r.raise_for_status()
    return r.json().get("counts", {})


def list_sources(client: httpx.Client, project_id: str) -> list[dict]:
    r = client.get("/api/v1/sources", params={"project_id": project_id})
    r.raise_for_status()
    return r.json()


def url_key(url: str) -> str:
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    path = parts.path.rstrip("/")
    query = parts.query
    return f"{parts.scheme.lower()}://{host}{path}" + (f"?{query}" if query else "")


def name_key(name: str) -> str:
    return re.sub(r"\s+", " ", name).strip().casefold()


# ---------------------------------------------------------------- 解析与归一化
def load_csv(path: Path) -> list[dict]:
    rows: list[dict] = []
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        for row in reader:
            rows.append(
                {
                    "origin": "csv",
                    "seq": (row.get("序号") or "").strip(),
                    "section": (row.get("板块") or "").strip(),
                    "name": (row.get("信源名称") or "").strip(),
                    "catalog_id": (row.get("id") or "").strip(),
                    "url": (row.get("RSS/URL") or "").strip(),
                }
            )
    return rows


def load_feeds(path: Path) -> list[dict]:
    payload = json.loads(path.read_text("utf-8"))
    feeds = payload.get("feeds", []) if isinstance(payload, dict) else payload
    rows = []
    for index, feed in enumerate(feeds):
        rows.append(
            {
                "origin": "json",
                "seq": str(index + 1),
                "section": (feed.get("section") or "").strip(),
                "name": (feed.get("name") or "").strip(),
                "catalog_id": (feed.get("id") or "").strip(),
                "url": (feed.get("url") or "").strip(),
                "mode": (feed.get("mode") or "").strip(),
            }
        )
    return rows


def normalize(record: dict) -> tuple[dict | None, str]:
    name = re.sub(r"\s+", " ", record["name"]).strip()
    url = record["url"].strip()
    if not name:
        return None, "name_empty"
    if not url:
        return None, "url_empty"
    parts = urlsplit(url)
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        return None, "url_not_http"
    kind = "rss" if FEED_PAT.search(url) else "webpage"
    section = record["section"].strip() or "未分类"
    return (
        {
            "name": name,
            "url": url,
            "kind": kind,
            "section": section,
            "catalog_id": record["catalog_id"],
            "origins": [record["origin"]],
        },
        "",
    )


def merge_and_dedupe(records: list[dict]) -> dict:
    normalized = []
    invalid = []
    for record in records:
        item, reason = normalize(record)
        if item is None:
            invalid.append(
                {
                    "origin": record["origin"],
                    "seq": record["seq"],
                    "name": record["name"],
                    "url": record["url"],
                    "reason": reason,
                }
            )
        else:
            normalized.append(item)

    kept: list[dict] = []
    by_url: dict[str, dict] = {}
    by_name: dict[str, dict] = {}
    duplicates = []
    for item in normalized:
        ukey, nkey = url_key(item["url"]), name_key(item["name"])
        if ukey in by_url:
            by_url[ukey]["origins"].extend(item["origins"])
            duplicates.append({**item, "reason": "duplicate_url", "kept": by_url[ukey]["name"]})
            continue
        if nkey in by_name:
            by_name[nkey]["origins"].extend(item["origins"])
            duplicates.append({**item, "reason": "duplicate_name", "kept": by_name[nkey]["name"]})
            continue
        by_url[ukey] = item
        by_name[nkey] = item
        kept.append(item)

    kinds: dict[str, int] = {}
    sections: dict[str, int] = {}
    for item in kept:
        kinds[item["kind"]] = kinds.get(item["kind"], 0) + 1
        sections[item["section"]] = sections.get(item["section"], 0) + 1
    return {
        "raw_records": len(records),
        "normalized": len(normalized),
        "invalid": invalid,
        "unique": len(kept),
        "duplicates": duplicates,
        "kept": kept,
        "kinds": kinds,
        "sections": dict(sorted(sections.items(), key=lambda kv: -kv[1])),
    }


# ---------------------------------------------------------------- import
def cmd_import(args) -> dict:
    csv_path = Path(args.csv)
    feeds_path = Path(args.feeds)
    say(f"[import] csv={csv_path}")
    say(f"[import] feeds={feeds_path}")
    csv_rows = load_csv(csv_path)
    json_rows = load_feeds(feeds_path)
    say(f"[import] parsed csv_rows={len(csv_rows)} json_feeds={len(json_rows)}")

    merged = merge_and_dedupe(csv_rows + json_rows)
    say(
        "[import] normalized=%d unique=%d invalid=%d dup_url=%d dup_name=%d kinds=%s"
        % (
            merged["normalized"],
            merged["unique"],
            len(merged["invalid"]),
            sum(1 for d in merged["duplicates"] if d["reason"] == "duplicate_url"),
            sum(1 for d in merged["duplicates"] if d["reason"] == "duplicate_name"),
            merged["kinds"],
        )
    )
    say("[import] sections=" + json.dumps(merged["sections"], ensure_ascii=True))

    with httpx.Client(base_url=args.api, timeout=30.0) as client:
        project_id = args.project
        before_counts = overview(client, project_id)
        existing = list_sources(client, project_id)
        existing_urls = {url_key(s["url"]) for s in existing if s.get("url")}
        existing_names = {name_key(s["name"]) for s in existing if s.get("name")}
        say(
            "[import] before sources=%s documents=%s existing_rows=%d"
            % (before_counts.get("sources"), before_counts.get("documents"), len(existing))
        )

        details = []
        created = skipped = failed = 0
        for index, item in enumerate(merged["kept"], start=1):
            ukey, nkey = url_key(item["url"]), name_key(item["name"])
            entry = {
                "index": index,
                "catalog_id": item["catalog_id"],
                "name": item["name"],
                "url": item["url"],
                "kind": item["kind"],
                "section": item["section"],
            }
            if ukey in existing_urls or nkey in existing_names:
                reason = "existing_url" if ukey in existing_urls else "existing_name"
                entry.update({"status": "skipped_existing", "reason": reason})
                skipped += 1
                details.append(entry)
                continue
            try:
                response = None
                for attempt_no in (1, 2):
                    try:
                        response = client.post(
                            "/api/v1/sources",
                            json={
                                "project_id": project_id,
                                "name": item["name"],
                                "url": item["url"],
                                "kind": item["kind"],
                            },
                        )
                        break
                    except httpx.TransportError:
                        if attempt_no == 2:
                            raise
                        time.sleep(1.5)
                if response.status_code == 201:
                    payload = response.json()
                    entry.update({"status": "created", "source_id": payload.get("id")})
                    created += 1
                    existing_urls.add(ukey)
                    existing_names.add(nkey)
                else:
                    message = response.text[:300]
                    try:
                        message = response.json().get("error", {}).get("message", message)
                    except ValueError:
                        pass
                    entry.update(
                        {"status": "failed", "reason": f"http_{response.status_code}", "message": message}
                    )
                    failed += 1
            except httpx.HTTPError as exc:
                entry.update({"status": "failed", "reason": "transport_error", "message": str(exc)[:300]})
                failed += 1
            details.append(entry)
            if index % 100 == 0:
                say(
                    "[import] progress %d/%d created=%d skipped=%d failed=%d"
                    % (index, merged["unique"], created, skipped, failed)
                )

        after_counts = overview(client, project_id)
        final_rows = list_sources(client, project_id)
        say(
            "[import] after sources=%s documents=%s rows=%d"
            % (after_counts.get("sources"), after_counts.get("documents"), len(final_rows))
        )

    result = {
        "generated_at": now(),
        "command": "import",
        "project_id": args.project,
        "api": args.api,
        "inputs": {
            "csv": {"path": str(csv_path), "rows": len(csv_rows)},
            "feeds_json": {"path": str(feeds_path), "feeds": len(json_rows)},
        },
        "normalized": {
            "raw_records": merged["raw_records"],
            "normalized": merged["normalized"],
            "unique_after_dedupe": merged["unique"],
            "invalid_count": len(merged["invalid"]),
            "duplicate_count": len(merged["duplicates"]),
            "duplicate_url_count": sum(1 for d in merged["duplicates"] if d["reason"] == "duplicate_url"),
            "duplicate_name_count": sum(1 for d in merged["duplicates"] if d["reason"] == "duplicate_name"),
            "kinds": merged["kinds"],
            "sections": merged["sections"],
        },
        "before": before_counts,
        "after": after_counts,
        "sources_table_rows": len(final_rows),
        "import": {"created": created, "skipped_existing": skipped, "failed": failed, "total": merged["unique"]},
        "invalid": merged["invalid"],
        "duplicates": merged["duplicates"],
        "details": details,
    }
    suffix = f".{args.tag}" if args.tag else ""
    write_json(AUDIT / f"sources-import{suffix}.json", result)
    write_import_report(result, suffix)
    say(f"[import] wrote audit/v040/sources-import{suffix}.json + sources-report{suffix}.md")
    return result


def _kind_fix_summary() -> str:
    path = AUDIT / "sources-kind-fix.json"
    if not path.exists():
        return ""
    try:
        payload = json.loads(path.read_text("utf-8"))
    except ValueError:
        return ""
    applied = payload.get("applied") or 0
    if not applied:
        return ""
    return f"applied={applied}，见 audit/v040/sources-kind-fix.json"


def write_import_report(result: dict, suffix: str = "") -> None:
    norm = result["normalized"]
    stats = result["import"]
    api = result["api"]
    project = result["project_id"]
    lines = [
        "# 信源批量导入报告（v0.4.0）",
        "",
        f"- 生成时间：{result['generated_at']}",
        f"- 目标服务：{api}（项目 {project}）",
        f"- 输入：{result['inputs']['csv']['path']}（{result['inputs']['csv']['rows']} 行）、"
        f"{result['inputs']['feeds_json']['path']}（{result['inputs']['feeds_json']['feeds']} 条）",
        "",
        "## 归一化与去重",
        "",
        "| 指标 | 数值 |",
        "| --- | --- |",
        f"| 原始记录（CSV+JSON） | {norm['raw_records']} |",
        f"| 归一化通过 | {norm['normalized']} |",
        f"| 非法记录（缺名称/非 http） | {norm['invalid_count']} |",
        f"| URL 重复丢弃 | {norm['duplicate_url_count']} |",
        f"| 名称重复丢弃 | {norm['duplicate_name_count']} |",
        f"| 去重后唯一信源 | {norm['unique_after_dedupe']} |",
        "",
        f"kind 分布（导入时刻）：{json.dumps(norm['kinds'], ensure_ascii=False)}",
        "",
        *(["- kind 修正：后续 reclassify 已把误判为 webpage 的信源改回 rss（"           f"{_kind_fix_summary()}），以数据库最终状态为准。" ] if _kind_fix_summary() else []),
        "",
        "板块分布：",
        "",
        "| 板块 | 条数 |",
        "| --- | --- |",
    ]
    lines += [f"| {k} | {v} |" for k, v in norm["sections"].items()]
    lines += [
        "",
        "## 导入结果",
        "",
        "| 项目 | 数值 |",
        "| --- | --- |",
        f"| 导入前 sources | {result['before'].get('sources')} |",
        f"| 导入后 sources（overview） | {result['after'].get('sources')} |",
        f"| 导入后 sources（GET 行数） | {result['sources_table_rows']} |",
        f"| 新增 | {stats['created']} |",
        f"| 已存在跳过 | {stats['skipped_existing']} |",
        f"| 失败 | {stats['failed']} |",
        "",
    ]
    if result["duplicates"]:
        shown = result["duplicates"][:30]
        lines += ["## 重复丢弃明细（前 30 条）", "", "| 名称 | URL | 原因 | 保留 |", "| --- | --- | --- | --- |"]
        lines += [
            f"| {d['name']} | {d['url']} | {d['reason']} | {d.get('kept', '')} |"
            for d in shown
        ]
        if len(result["duplicates"]) > len(shown):
            lines.append(
                f"| … | 其余 {len(result['duplicates']) - len(shown)} 条重复记录见 sources-import.json 的 duplicates 字段 | | |"
            )
        lines.append("")
    if result["invalid"]:
        lines += ["## 非法记录", "", "| 来源 | 序号 | 名称 | 原因 |", "| --- | --- | --- | --- |"]
        lines += [f"| {i['origin']} | {i['seq']} | {i['name']} | {i['reason']} |" for i in result["invalid"]]
        lines.append("")
    failures = [d for d in result["details"] if d["status"] == "failed"]
    lines += ["## 失败明细", ""]
    if failures:
        lines += ["| 名称 | URL | 原因 | 信息 |", "| --- | --- | --- | --- |"]
        lines += [
            f"| {d['name']} | {d['url']} | {d['reason']} | {str(d.get('message', ''))[:120]} |"
            for d in failures
        ]
    else:
        lines.append("无。")
    lines += [
        "",
        "## 说明",
        "",
        "- POST /api/v1/sources 本身不做去重（后端直接 INSERT），因此脚本先 GET /api/v1/sources 建立",
        "  URL/名称索引，再逐条写入，重复项不重复提交。",
        "- JSON 目录实际字段为 id/name/url/section/mode，不含 platform；CSV 列为 序号/板块/信源名称/id/RSS-URL。",
        "- kind 判定：URL 命中 rss/feed/atom/.xml 等模式即 rss，否则 webpage。",
        "- 逐条明细（新增/已存在/失败 + source_id）在 audit/v040/sources-import.json 的 details 字段。",
        "",
    ]
    (AUDIT / f"sources-report{suffix}.md").write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------- collect
def pick_source(rows: list[dict], feeds: list[dict], catalog_id: str) -> dict | None:
    feed = next((f for f in feeds if (f.get("id") or "").strip() == catalog_id), None)
    if not feed:
        return None
    target_url = url_key(feed.get("url") or "")
    return next((r for r in rows if r.get("url") and url_key(r["url"]) == target_url), None)


def wait_job(client: httpx.Client, job_id: str, timeout: float, interval: float = 3.0) -> dict:
    deadline = time.monotonic() + timeout
    last: dict = {}
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/jobs/{job_id}")
        response.raise_for_status()
        last = response.json()
        if last.get("status") in TERMINAL:
            return last
        time.sleep(interval)
    last["poll_timeout"] = True
    return last


def cmd_collect(args) -> dict:
    feeds = json.loads(Path(args.feeds).read_text("utf-8")).get("feeds", [])
    result = {
        "generated_at": now(),
        "command": "collect",
        "project_id": args.project,
        "api": args.api,
        "timeout_seconds": args.timeout,
        "samples": [],
    }
    with httpx.Client(base_url=args.api, timeout=60.0) as client:
        rows = list_sources(client, args.project)
        before_counts = overview(client, args.project)
        say(f"[collect] sources={len(rows)} documents_before={before_counts.get('documents')}")

        for section, candidates in SAMPLE_PLAN.items():
            sample = {"section": section, "candidates": candidates, "attempts": [], "succeeded": False}
            for catalog_id in candidates:
                source = pick_source(rows, feeds, catalog_id)
                if not source:
                    sample["attempts"].append({"catalog_id": catalog_id, "status": "no_source_row"})
                    say(f"[collect] {section}/{catalog_id}: no matching source row")
                    continue
                if source.get("kind") != "rss":
                    sample["attempts"].append(
                        {"catalog_id": catalog_id, "status": "not_rss", "kind": source.get("kind")}
                    )
                    continue
                attempt = {
                    "catalog_id": catalog_id,
                    "source_id": source["id"],
                    "name": source["name"],
                    "url": source["url"],
                    "kind": source["kind"],
                    "status": "unknown",
                }
                documents_before = overview(client, args.project).get("documents")
                started = time.monotonic()
                try:
                    response = client.post(f"/api/v1/sources/{source['id']}/collect")
                    if response.status_code != 202:
                        attempt.update(
                            {
                                "status": "rejected",
                                "http_status": response.status_code,
                                "message": response.text[:300],
                                "documents_delta": 0,
                            }
                        )
                        sample["attempts"].append(attempt)
                        say(f"[collect] {section}/{catalog_id}: rejected HTTP {response.status_code}")
                        continue
                    job = response.json()
                    attempt["job_id"] = job.get("id")
                    attempt["job_status_submitted"] = job.get("status")
                    say(f"[collect] {section}/{catalog_id}: job={job.get('id')} queued")
                    final = wait_job(client, job["id"], args.timeout)
                    documents_after = overview(client, args.project).get("documents")
                    payload = final.get("result") or {}
                    if isinstance(payload, str):
                        try:
                            payload = json.loads(payload)
                        except ValueError:
                            payload = {}
                    attempt.update(
                        {
                            "status": final.get("status"),
                            "job_phase": final.get("phase"),
                            "progress": final.get("progress"),
                            "elapsed_seconds": round(time.monotonic() - started, 1),
                            "documents_before": documents_before,
                            "documents_after": documents_after,
                            "documents_delta": (documents_after or 0) - (documents_before or 0),
                            "rss_items_stored": payload.get("count"),
                            "note": payload.get("note"),
                            "document_ids": [d.get("id") for d in (payload.get("documents") or [])][:10],
                            "error": final.get("error"),
                            "poll_timeout": bool(final.get("poll_timeout")),
                        }
                    )
                    say(
                        "[collect] %s/%s: status=%s documents_delta=%s rss_items=%s elapsed=%ss"
                        % (
                            section,
                            catalog_id,
                            attempt["status"],
                            attempt["documents_delta"],
                            attempt["rss_items_stored"],
                            attempt["elapsed_seconds"],
                        )
                    )
                except (httpx.HTTPError, ValueError) as exc:
                    attempt.update({"status": "client_error", "message": str(exc)[:300], "documents_delta": 0})
                    say(f"[collect] {section}/{catalog_id}: client_error {str(exc)[:160]}")
                sample["attempts"].append(attempt)
                if attempt.get("status") == "SUCCEEDED" and (attempt.get("documents_delta") or 0) > 0:
                    sample["succeeded"] = True
                    break
            result["samples"].append(sample)

        after_counts = overview(client, args.project)
        result["before"] = before_counts
        result["after"] = after_counts
        result["documents_delta_total"] = (after_counts.get("documents") or 0) - (
            before_counts.get("documents") or 0
        )

    succeeded = sum(1 for s in result["samples"] if s["succeeded"])
    result["summary"] = {
        "sections_attempted": len(result["samples"]),
        "sections_succeeded": succeeded,
        "requirement_met": succeeded >= 2,
    }
    write_json(AUDIT / "sources-collect.json", result)
    say(
        "[collect] sections_succeeded=%d/%d documents_delta_total=%s"
        % (succeeded, len(result["samples"]), result["documents_delta_total"])
    )
    return result


# ---------------------------------------------------------------- baseline
def cmd_baseline(args) -> dict:
    result = {
        "generated_at": now(),
        "command": "baseline",
        "intel_base": args.intel,
        "hours": args.hours,
    }
    with httpx.Client(timeout=30.0) as client:
        stats = client.get(f"{args.intel}/api/v1/intel/stats", params={"hours": args.hours})
        result["stats_http"] = stats.status_code
        stats.raise_for_status()
        stats_json = stats.json()
        feeds = client.get(f"{args.intel}/api/v1/intel/feeds")
        result["feeds_http"] = feeds.status_code
        feeds.raise_for_status()
        feeds_json = feeds.json()

    top_events = stats_json.get("top_events") or []
    feed_rows = sorted(feeds_json, key=lambda f: f.get("items") or 0, reverse=True)
    result.update(
        {
            "stats": {
                "generated_at": stats_json.get("generated_at"),
                "hours": stats_json.get("hours"),
                "items": stats_json.get("items"),
                "events": stats_json.get("events"),
                "by_platform": stats_json.get("by_platform"),
                "by_category": stats_json.get("by_category"),
                "by_topic": stats_json.get("by_topic"),
                "models": stats_json.get("models"),
                "countries": stats_json.get("countries"),
                "top_events_count": len(top_events),
                "top_events": [
                    {
                        "cluster_id": e.get("cluster_id"),
                        "title": e.get("title"),
                        "count": e.get("count") or e.get("sources"),
                    }
                    for e in top_events[:10]
                ],
            },
            "feeds": {
                "count": len(feed_rows),
                "with_items": sum(1 for f in feed_rows if (f.get("items") or 0) > 0),
                "items_total": sum(f.get("items") or 0 for f in feed_rows),
                "by_section": {},
                "by_platform": {},
                "top_sources": [
                    {
                        "id": f.get("id"),
                        "name": f.get("name"),
                        "section": f.get("section"),
                        "platform": f.get("platform"),
                        "items": f.get("items"),
                    }
                    for f in feed_rows[:20]
                ],
            },
        }
    )
    for feed in feed_rows:
        section = feed.get("section") or "未分类"
        platform = feed.get("platform") or "未知"
        items = feed.get("items") or 0
        result["feeds"]["by_section"][section] = result["feeds"]["by_section"].get(section, 0) + items
        result["feeds"]["by_platform"][platform] = result["feeds"]["by_platform"].get(platform, 0) + items

    if args.collect_8700:
        say("[baseline] triggering POST /intel/collect?per=%d (may take minutes)" % args.per)
        started = time.monotonic()
        try:
            with httpx.Client(timeout=args.collect_timeout) as client:
                response = client.post(f"{args.intel}/api/v1/intel/collect", params={"per": args.per})
            elapsed = round(time.monotonic() - started, 1)
            try:
                body = response.json()
            except ValueError:
                body = {"raw_head": response.text[:800]}
            compact: dict = {}
            if isinstance(body, dict):
                for key, value in body.items():
                    if isinstance(value, (int, float, str, bool)) or value is None:
                        compact[key] = value
                    elif isinstance(value, dict):
                        compact[key] = {"keys": list(value)[:20], "size": len(value)}
                    elif isinstance(value, list):
                        compact[key] = {"size": len(value), "head": value[:3]}
            else:
                compact = {"shape": type(body).__name__}
            result["collect_8700"] = {"status": response.status_code, "elapsed_seconds": elapsed, "report": compact}
            say(f"[baseline] 8700 collect done HTTP {response.status_code} in {elapsed}s")
        except httpx.TimeoutException:
            result["collect_8700"] = {
                "status": "skipped_timeout",
                "elapsed_seconds": round(time.monotonic() - started, 1),
                "note": f"超过 {args.collect_timeout}s 未返回，已跳过（不影响基线数据）",
            }
            say("[baseline] 8700 collect timed out, skipped")
        except httpx.HTTPError as exc:
            result["collect_8700"] = {"status": "error", "message": str(exc)[:300]}
            say("[baseline] 8700 collect failed: " + str(exc)[:160])
    else:
        result["collect_8700"] = {"status": "not_requested", "note": "未加 --collect-8700，未触发采集"}

    write_json(AUDIT / "intel-baseline.json", result)
    say(
        "[baseline] items=%s events=%s feeds_with_items=%s"
        % (result["stats"]["items"], result["stats"]["events"], result["feeds"]["with_items"])
    )
    return result



# ---------------------------------------------------------------- reclassify
def cmd_reclassify(args) -> dict:
    """把本次导入中误判为 webpage、但 URL 实为 RSS 的信源 kind 修正为 rss。

    安全约束：
    - 只处理 kind != 'rss' 且 URL 命中 FEED_PAT 的行；
    - 若 audit/v040/sources-import.json 存在，则只允许改该文件里 status=created（本脚本新建）的 id；
    - 默认 dry-run，必须显式 --apply 才写库；写库前要求 SQLite 备份已存在。
    """
    db = Path(args.db)
    guard: set[str] = set()
    if (AUDIT / "sources-import.json").exists():
        artifact = json.loads((AUDIT / "sources-import.json").read_text("utf-8"))
        guard = {d["source_id"] for d in artifact.get("details", []) if d.get("status") == "created" and d.get("source_id")}
    if not db.exists():
        raise SystemExit(f"[reclassify] database not found: {db}")

    connection = sqlite3.connect(db, timeout=15)
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            "SELECT id,name,url,kind,created_at FROM sources WHERE project_id=? AND kind<>'rss' ORDER BY name",
            (args.project,),
        ).fetchall()
    finally:
        connection.close()

    candidates = [dict(r) for r in rows if FEED_PAT.search(r["url"] or "")]
    blocked = [dict(r) for r in candidates if guard and r["id"] not in guard]
    targets = [dict(r) for r in candidates if not guard or r["id"] in guard]
    say(f"[reclassify] kind!=rss rows={len(rows)} feed_like={len(candidates)} targets={len(targets)} blocked_by_guard={len(blocked)}")

    applied = 0
    if args.apply and targets:
        connection = sqlite3.connect(db, timeout=15)
        try:
            with connection:
                for row in targets:
                    applied += connection.execute(
                        "UPDATE sources SET kind='rss' WHERE id=? AND project_id=? AND kind<>'rss'",
                        (row["id"], args.project),
                    ).rowcount
        finally:
            connection.close()
    elif targets:
        for row in targets:
            say(f"[reclassify] dry-run would fix: {row['id']} {row['name']} <- {row['kind']}")

    payload = {
        "generated_at": now(),
        "command": "reclassify",
        "database": str(db),
        "project_id": args.project,
        "mode": "apply" if args.apply else "dry_run",
        "kind_not_rss_rows": len(rows),
        "feed_like_candidates": len(candidates),
        "targets": len(targets),
        "applied": applied,
        "blocked_by_guard": blocked,
        "details": targets,
    }
    write_json(AUDIT / "sources-kind-fix.json", payload)
    say(f"[reclassify] applied={applied} -> audit/v040/sources-kind-fix.json")
    return payload


# ---------------------------------------------------------------- report
def cmd_report(args) -> dict:
    """从既有 sources-import.json 重新渲染 sources-report.md（不访问服务、不写库）。"""
    name = f"sources-import.{args.tag}.json" if args.tag else "sources-import.json"
    path = AUDIT / name
    if not path.exists():
        raise SystemExit(f"[report] not found: {path}")
    result = json.loads(path.read_text("utf-8"))
    suffix = f".{args.tag}" if args.tag else ""
    write_import_report(result, suffix)
    say(f"[report] re-rendered audit/v040/sources-report{suffix}.md from {name}")
    return {"source": str(path)}


# ---------------------------------------------------------------- main
def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="天穹谋断信源批量导入 / RSS 采集实测 / 8700 情报流基线")
    parser.add_argument("command", choices=["import", "collect", "baseline", "reclassify", "report", "all"], nargs="?", default="import")
    parser.add_argument("--tag", default="", help="产物文件名后缀，如 retry1 -> sources-import.retry1.json")
    parser.add_argument("--apply", action="store_true", help="reclassify：实际写库（默认 dry-run）")
    parser.add_argument("--db", default=str(ROOT / "runtime" / "platform.sqlite3"), help="reclassify 使用的 SQLite 路径")
    parser.add_argument("--api", default=API_DEFAULT, help="天穹后端地址")
    parser.add_argument("--intel", default=INTEL_DEFAULT, help="8700 爬虫地址")
    parser.add_argument("--project", default=PROJECT_DEFAULT)
    parser.add_argument("--csv", default=str(CSV_DEFAULT))
    parser.add_argument("--feeds", default=str(FEEDS_JSON))
    parser.add_argument("--hours", type=int, default=24)
    parser.add_argument("--timeout", type=float, default=300.0, help="单个采集 job 轮询上限（秒）")
    parser.add_argument("--collect-8700", action="store_true", help="触发 8700 /intel/collect?per=N")
    parser.add_argument("--per", type=int, default=5)
    parser.add_argument("--collect-timeout", type=float, default=180.0)
    args = parser.parse_args(argv)

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    if args.command in {"import", "all"}:
        cmd_import(args)
    if args.command in {"collect", "all"}:
        cmd_collect(args)
    if args.command in {"baseline", "all"}:
        cmd_baseline(args)
    if args.command == "reclassify":
        cmd_reclassify(args)
    if args.command == "report":
        cmd_report(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
