# -*- coding: utf-8 -*-
"""太空态势与防护域标签回填：给 document_versions.metadata 补写 space_* 字段。

默认 dry-run，只统计不落库；--apply 才写。判定逻辑全部在 backend/space_taxonomy.tag，
本脚本只负责取文本、拼装 metadata、按幂等规则跳过未变化的行、出统计。

用法：
    python scripts/backfill_space_tags.py                # dry-run，全库
    python scripts/backfill_space_tags.py --limit 200    # dry-run，只跑前 200 个文档
    python scripts/backfill_space_tags.py --project prj_default
    python scripts/backfill_space_tags.py --apply        # 真写库

落库字段：space_domain（域代码或空串）、space_nodes（节点 id，≤3）、
space_hits（命中词，≤24）、space_score（所选域命中节点数）。四字段同进同出，
不覆盖 metadata 里已有的其它键；写前后三字段完全一致的行计为 unchanged 并跳过。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import space_taxonomy  # noqa: E402

DB_PATH = ROOT / "runtime" / "platform.sqlite3"
TAG_KEYS = ("space_domain", "space_nodes", "space_hits", "space_score")
# 漏检候选：标题里带太空语境词、但四个字段全空的文档，供人工复核词表缺口
TITLE_HINTS = (
    "卫星", "太空", "航天", "星座", "在轨", "运载", "入轨", "星链", "星盾",
    "satellite", "space", "orbital", "constellation", "Starlink",
)
# 参与打标的字段：标题（原文）+ 中文标题 + 中文导语 + 摘要。source_summary 与
# original_title 不入参——它们是机器翻译的长段转述，会把周边实体（军种、盟友、预算）
# 一并带进来，实测按全字段打标会让 POL/G1.1 的误命中翻一倍（77 条版本 vs 46 条文档）。
SUMMARY_KEYS = ("title_zh", "desc_zh", "summary")


def build_text(title: str, metadata: dict) -> str:
    """标题 + 摘要类字段。正文略去：门户检索与分栏读的就是这几个字段。"""
    parts = [title or ""]
    for key in SUMMARY_KEYS:
        value = metadata.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(value)
    return "\n".join(parts)


def load_rows(conn: sqlite3.Connection, project: str | None, limit: int | None):
    sql = [
        "SELECT v.id AS version_id, v.metadata AS metadata, v.created_at AS created_at,",
        "       d.id AS doc_id, d.kind AS kind, d.title AS title",
        "FROM document_versions v JOIN documents d ON d.id = v.document_id",
    ]
    params: list = []
    if project:
        sql.append("WHERE d.project_id = ?")
        params.append(project)
    sql.append("ORDER BY d.id, v.created_at")
    rows = conn.execute(" ".join(sql), params).fetchall()
    if limit is not None:
        keep: list[str] = []
        for row in rows:
            if row["doc_id"] not in keep:
                if len(keep) >= limit:
                    continue
                keep.append(row["doc_id"])
        rows = [row for row in rows if row["doc_id"] in keep]
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="太空态势与防护域标签回填（默认 dry-run）")
    parser.add_argument("--apply", action="store_true", help="写入 metadata；缺省只统计")
    parser.add_argument("--dry-run", action="store_true", help="显式声明只统计（默认行为）")
    parser.add_argument("--limit", type=int, default=None, help="只处理前 N 个文档")
    parser.add_argument("--project", default=None, help="只处理指定 project_id")
    parser.add_argument("--db", default=str(DB_PATH), help="sqlite 路径")
    args = parser.parse_args(argv)

    apply_changes = args.apply and not args.dry_run
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    rows = load_rows(conn, args.project, args.limit)

    domain_docs: Counter = Counter()
    domain_versions: Counter = Counter()
    node_docs: Counter = Counter()
    node_versions: Counter = Counter()
    kind_total: Counter = Counter()
    kind_hit: dict[str, set] = {}
    hits_docs = 0
    missed: dict[str, str] = {}
    written = 0
    unchanged = 0
    samples: list[tuple] = []
    seen_docs: set[str] = set()

    for row in rows:
        try:
            metadata = json.loads(row["metadata"] or "{}")
        except json.JSONDecodeError:
            metadata = {}
        if not isinstance(metadata, dict):
            metadata = {}
        result = space_taxonomy.tag(build_text(row["title"], metadata))
        domain = result["space_domain"]
        kind = row["kind"] or ""
        kind_total[kind] += 1
        doc_id = row["doc_id"]
        if not domain:
            title = (row["title"] or "").lower()
            if any(hint.lower() in title for hint in TITLE_HINTS):
                missed.setdefault(doc_id, row["title"])
        if domain:
            kind_hit.setdefault(kind, set()).add(doc_id)
            domain_versions[domain] += 1
            for node_id in result["space_nodes"]:
                node_versions[node_id] += 1
            if doc_id not in seen_docs:
                seen_docs.add(doc_id)
                hits_docs += 1
                domain_docs[domain] += 1
                for node_id in result["space_nodes"]:
                    node_docs[node_id] += 1
                if len(samples) < 10:
                    samples.append((row["title"], domain, list(result["space_nodes"]), list(result["space_hits"])))
        if apply_changes:
            current = {key: metadata.get(key) for key in TAG_KEYS}
            incoming = {key: result[key] for key in TAG_KEYS}
            if current == incoming:
                unchanged += 1
                continue
            metadata.update(incoming)
            conn.execute(
                "UPDATE document_versions SET metadata = ? WHERE id = ?",
                (json.dumps(metadata, ensure_ascii=False), row["version_id"]),
            )
            written += 1

    if apply_changes:
        conn.commit()

    mode = "apply（已写库）" if apply_changes else "dry-run（未写库）"
    print(f"模式：{mode}　库：{args.db}")
    print(f"扫描：版本 {len(rows)} 条 / 文档 {len({row['doc_id'] for row in rows})} 个"
          + (f"　project={args.project}" if args.project else "")
          + (f"　limit={args.limit}" if args.limit else ""))
    print(f"命中：文档 {hits_docs} 个（{hits_docs / max(len({r['doc_id'] for r in rows}), 1):.1%}）/ 版本 {sum(domain_versions.values())} 条")
    if apply_changes:
        print(f"写入：{written} 条　未变化跳过：{unchanged} 条")

    print("\n按域（文档 / 版本）：")
    for code in space_taxonomy.DOMAIN_ORDER:
        print(f"  {code} {space_taxonomy.domain_name(code)}：{domain_docs[code]} / {domain_versions[code]}")

    print("\n按节点（文档 / 版本）：")
    for node in space_taxonomy.NODES:
        total = node_docs[node["id"]] + node_versions[node["id"]]
        if not total:
            continue
        print(f"  {node['id']:<5} {node['domain']} {node['level2']} / {node['name']}："
              f"{node_docs[node['id']]} / {node_versions[node['id']]}")

    print("\n按 kind：")
    for kind, total in kind_total.most_common():
        hit = len(kind_hit.get(kind, ()))
        print(f"  {kind or '(空)':<8} 命中 {hit} / 共 {total} 个版本")

    print(f"\n漏检候选：{len(missed)} 个文档（标题含太空语境词但四个字段全空）")
    for title in list(missed.values())[:5]:
        print(f"  - {title[:60]}")

    print("\n抽样 10 条：")
    for title, domain, nodes, hits in samples:
        print(f"  [{domain}] {'、'.join(nodes)}｜{title[:60]}｜命中：{'、'.join(hits[:8])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
