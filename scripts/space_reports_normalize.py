# -*- coding: utf-8 -*-
"""统一精选研报的小节层级：正文小标题一律「### 判断 / 事实 / 分析 / 影响 / 观察点」。

模型两次成稿用了两种写法（**判断** 与 ## 判断），进研报中心与合订本后层级不一致。
本脚本按 manuscripts.metadata.generated_by='space_report' 定位，只改这一批稿件。
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "runtime" / "platform.sqlite3"
SECTIONS = ("判断", "事实", "分析", "影响", "观察点")
BOLD = re.compile(r"(?m)^\s*\*\*(%s)\*\*\s*$" % "|".join(SECTIONS))
HASH = re.compile(r"(?m)^\s*#{2,3}\s*(%s)\s*$" % "|".join(SECTIONS))
LEAD = re.compile(r"(?m)^\s*\*\*核心判断\*\*\s*$")


def normalize(body):
    text = LEAD.sub("", body or "")
    text = BOLD.sub(lambda m: "### " + m.group(1), text)
    text = HASH.sub(lambda m: "### " + m.group(1), text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def main():
    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    rows = connection.execute(
        "SELECT id, content, metadata FROM manuscripts "
        "WHERE json_extract(metadata,'$.generated_by')='space_report'").fetchall()
    changed = 0
    for row in rows:
        fixed = normalize(row["content"])
        if fixed == row["content"]:
            continue
        connection.execute("UPDATE manuscripts SET content=?, updated_at=datetime('now') WHERE id=?",
                           (fixed, row["id"]))
        connection.execute("UPDATE manuscript_versions SET content=? WHERE manuscript_id=?",
                           (fixed, row["id"]))
        changed += 1
    connection.commit()
    print("规范化 %d 篇" % changed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
