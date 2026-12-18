# -*- coding: utf-8 -*-
"""把太空域实时情报翻译成中文：驱动平台既有的批量翻译端点，直到没有待译条目。

端点：POST /api/v1/intel-hub/library/translate，每批 8 条、单次最多 40 条，
写回 document_versions.metadata 的 title_zh / desc_zh / translated_at / translated_by。
只处理 title_zh 缺失的条目，可重复调用。

用法：
    python scripts/space_translate.py                # 跑到没有待译条目
    python scripts/space_translate.py --rounds 5     # 只跑 5 轮
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import httpx  # noqa: E402

BASE = "http://127.0.0.1:8600/api/v1"
OUT = ROOT / "audit" / "space-translate"


def main(argv=None):
    parser = argparse.ArgumentParser(description="太空域情报批量翻译（驱动平台翻译端点）")
    parser.add_argument("--rounds", type=int, default=80)
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--sleep", type=float, default=1.0)
    args = parser.parse_args(argv)

    OUT.mkdir(parents=True, exist_ok=True)
    totals = {"round": 0, "translated": 0, "failed": 0, "skipped": 0, "remaining": None}
    started = time.time()
    with httpx.Client(timeout=300, trust_env=False) as client:
        for index in range(1, args.rounds + 1):
            try:
                response = client.post(BASE + "/intel-hub/library/translate",
                                       json={"limit": args.limit, "kind": "", "only_missing": True})
                response.raise_for_status()
                data = response.json()
            except Exception as exc:  # noqa: BLE001
                print("第 %d 轮失败：%s" % (index, str(exc)[:200]), flush=True)
                time.sleep(3)
                continue
            totals["round"] = index
            totals["translated"] += int(data.get("translated") or 0)
            totals["failed"] += int(data.get("failed") or 0)
            totals["skipped"] += int(data.get("skipped") or 0)
            totals["remaining"] = data.get("remaining")
            print("第 %d 轮：译 %s 条，跳过 %s，失败 %s，剩余待译 %s"
                  % (index, data.get("translated"), data.get("skipped"),
                     data.get("failed"), data.get("remaining")), flush=True)
            if not data.get("translated") and not data.get("skipped"):
                break
            if (data.get("remaining") or 0) == 0:
                break
            time.sleep(args.sleep)

    report = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "elapsed_sec": round(time.time() - started, 1), **totals}
    path = OUT / ("translate-%s.json" % datetime.now(timezone.utc).strftime("%Y%m%d-%H%M"))
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    print("报告：%s" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
