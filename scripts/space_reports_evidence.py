# -*- coding: utf-8 -*-
"""给精选研报补建证据记录：把每篇引用的情报条目挂成 evidence 行。

portal 的研报详情按 metadata.evidence_ids 去 evidence 表取原文摘录，而生成脚本最初写的是
文档 id，页面因此显示「未关联原文摘录」。本脚本为每个引用文档建一条 evidence
（quote 取摘要前 200 字，note 记归属篇目），再把 evidence_ids 改写成 evidence 行的 id。
幂等：同一 (version_id, note) 已存在则复用。
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "runtime" / "platform.sqlite3"
QUOTE = 200


def main():
    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    reports = connection.execute(
        "SELECT id, title, metadata FROM manuscripts "
        "WHERE json_extract(metadata,'$.generated_by')='space_report'").fetchall()
    created = reused = 0
    for report in reports:
        meta = json.loads(report["metadata"] or "{}")
        slot = meta.get("report_slot") or meta.get("topic_id") or ""
        note = "研报 %s 引用" % slot
        ids = []
        for doc_id in meta.get("source_document_ids") or []:
            row = connection.execute(
                "SELECT v.id AS version_id, v.content, v.metadata FROM documents d "
                "JOIN document_versions v ON v.id=COALESCE(d.current_version_id,"
                "(SELECT id FROM document_versions WHERE document_id=d.id ORDER BY rowid DESC LIMIT 1)) "
                "WHERE d.id=?", (doc_id,)).fetchone()
            if not row:
                continue
            version_meta = json.loads(row["metadata"] or "{}")
            quote = (version_meta.get("summary") or row["content"] or "")[:QUOTE].strip()
            if not quote:
                continue
            exists = connection.execute(
                "SELECT id FROM evidence WHERE project_id=? AND version_id=? AND note=?",
                ("prj_default", row["version_id"], note)).fetchone()
            if exists:
                ids.append(exists["id"])
                reused += 1
                continue
            ident = "ev_" + __import__("uuid").uuid4().hex[:16]
            connection.execute(
                "INSERT INTO evidence VALUES(?,?,?,?,?,?,?,datetime('now'))",
                (ident, "prj_default", row["version_id"], quote, 0, len(quote), note))
            ids.append(ident)
            created += 1
        meta["evidence_ids"] = ids
        connection.execute("UPDATE manuscripts SET metadata=? WHERE id=?",
                           (json.dumps(meta, ensure_ascii=False), report["id"]))
        connection.execute("UPDATE manuscript_versions SET metadata=? WHERE manuscript_id=?",
                           (json.dumps(meta, ensure_ascii=False), report["id"]))
    connection.commit()
    print("新建证据 %d 条，复用 %d 条，处理稿件 %d 篇" % (created, reused, len(reports)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
