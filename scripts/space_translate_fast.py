# -*- coding: utf-8 -*-
"""太空域情报并发批量汉化：标题 + 摘要，直接写回 document_versions.metadata。

与平台端点 /intel-hub/library/translate 同一套提示词与字段口径（title_zh / desc_zh /
translated_at / translated_by），区别是每批 20 条、6 路并发，适合一次要把两千多条
英文情报翻完的场景。端点方式每批 8 条、串行执行，实测 4 条/分钟，跑完要十小时。

用法：
    python scripts/space_translate_fast.py --dry-run --limit 40
    python scripts/space_translate_fast.py            # 跑到没有待译条目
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

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import core, model_gateway  # noqa: E402
from backend import intel_hub  # noqa: E402

OUT = ROOT / "audit" / "space-translate"
BATCH = 20
SYSTEM = intel_hub.TRANSLATE_SYSTEM
RETRY = intel_hub.TRANSLATE_RETRY
DESC_CHARS = 420


def candidates(limit=0):
    rows = core.rows(
        "SELECT d.id id, d.title title, COALESCE(d.current_version_id,v.id) version_id, v.content content, v.metadata metadata "
        "FROM documents d JOIN document_versions v ON v.id=COALESCE(d.current_version_id,"
        "(SELECT id FROM document_versions WHERE document_id=d.id ORDER BY rowid DESC LIMIT 1)) "
        "WHERE json_extract(v.metadata,'$.space_domain') IS NOT NULL "
        "AND COALESCE(json_extract(v.metadata,'$.space_domain'),'')<>'' "
        "AND COALESCE(json_extract(v.metadata,'$.title_zh'),'')='' ORDER BY d.created_at DESC")
    out = []
    for row in rows:
        meta = json.loads(row["metadata"] or "{}")
        title = (row["title"] or "").strip()
        if not title:
            continue
        # 标题已是中文：直接补 title_zh，不调模型。
        if intel_hub._cjk_ratio(title) >= 0.3:
            intel_hub._update_metadata(row["version_id"], {"title_zh": title})
            continue
        desc = (meta.get("source_summary") or meta.get("summary") or (row["content"] or "")[:DESC_CHARS])
        out.append({"id": row["id"], "version_id": row["version_id"], "title": title,
                    "desc": (desc or "")[:DESC_CHARS], "meta": meta})
        if limit and len(out) >= limit:
            break
    return out


def translate(batch):
    payload = [{"id": item["id"], "title": item["title"], "desc": item["desc"]} for item in batch]
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]
    text, meta = model_gateway.chat(messages, max_tokens=6000)
    entries = intel_hub._json_array(text)
    if entries is None:
        messages.append({"role": "user", "content": RETRY})
        text, meta = model_gateway.chat(messages, max_tokens=6000)
        entries = intel_hub._json_array(text)
    return entries or [], str((meta or {}).get("model") or "")


def main(argv=None):
    parser = argparse.ArgumentParser(description="太空域情报并发汉化")
    parser.add_argument("--limit", type=int, default=0, help="只处理前 N 条（调试）")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--batch", type=int, default=BATCH)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    core.init()
    OUT.mkdir(parents=True, exist_ok=True)
    pending = candidates(args.limit)
    print("待译 %d 条" % len(pending), flush=True)
    if args.dry_run or not pending:
        print(json.dumps({"pending": len(pending), "dry_run": bool(args.dry_run)}))
        return 0

    stamp = core.now()
    stats = {"translated": 0, "failed": 0, "batches": 0}
    started = time.time()
    batches = [pending[i:i + args.batch] for i in range(0, len(pending), args.batch)]

    def work(batch):
        try:
            entries, model = translate(batch)
        except Exception as exc:  # noqa: BLE001
            return {"ok": 0, "fail": len(batch), "error": "%s: %s" % (type(exc).__name__, str(exc)[:100])}
        found = {}
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            ident = str(entry.get("id") or "").strip()
            title_zh = str(entry.get("title_zh") or entry.get("title") or "").strip()
            desc_zh = str(entry.get("desc_zh") or entry.get("desc") or "").strip()
            if ident and title_zh:
                found[ident] = (title_zh, desc_zh)
        ok = fail = 0
        for item in batch:
            pair = found.get(item["id"])
            if not pair:
                fail += 1
                continue
            updates = {"title_zh": pair[0], "translated_at": stamp, "translated_by": model}
            if pair[1]:
                updates["desc_zh"] = pair[1]
            if intel_hub._update_metadata(item["version_id"], updates):
                ok += 1
            else:
                fail += 1
        return {"ok": ok, "fail": fail, "error": ""}

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        for index, result in enumerate(pool.map(work, batches), 1):
            stats["translated"] += result["ok"]
            stats["failed"] += result["fail"]
            stats["batches"] += 1
            if result["error"]:
                print("批次 %d 出错：%s" % (index, result["error"]), flush=True)
            if index % 5 == 0:
                print("已完成 %d/%d 批，译 %d 条，失败 %d 条，用时 %.0f 秒"
                      % (index, len(batches), stats["translated"], stats["failed"],
                         time.time() - started), flush=True)

    report = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "pending": len(pending), "elapsed_sec": round(time.time() - started, 1), **stats}
    path = OUT / ("translate-%s.json" % datetime.now(timezone.utc).strftime("%Y%m%d-%H%M"))
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    print("报告：%s" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
