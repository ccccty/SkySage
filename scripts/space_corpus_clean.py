# -*- coding: utf-8 -*-
"""太空域采集语料清洗：去专利图与图书馆代理页，修「标题 - 同一标题」的重复后缀。

只处理本次检索采集写入的条目（metadata.harvested_by=space_search_harvest），
不碰存量库与其它通道的资料。默认 dry-run。

用法：
    python scripts/space_corpus_clean.py
    python scripts/space_corpus_clean.py --apply
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DB = ROOT / "runtime" / "platform.sqlite3"
MARK = "space_search_harvest"
# 专利附图与图书馆代理页不是情报条目：前者是 PDF 抽图，后者是馆藏跳转页。
JUNK_HOSTS = {
    # 专利附图与馆藏代理页
    "patentimages.storage.googleapis.com", "patents.google.com", "lib-wfywt.sgst.cn",
    # 学术出版与文献库：论文是研究文献，不是情报条目
    "www.cnki.net", "wap.cnki.net", "www.cnki.com.cn", "kns.cnki.net",
    "www.sciencedirect.com", "ieeexplore.ieee.org", "link.springer.com", "www.springer.com",
    "www.mdpi.com", "www.researchgate.net", "arxiv.org", "www.semanticscholar.org",
    "amostech.com", "iris.cnr.it", "onlinelibrary.wiley.com", "www.tandfonline.com",
    "www.cambridge.org", "www.nature.com", "www.science.org", "papers.ssrn.com",
    "www.academia.edu", "iafastro.directory",
    # 百科、文档站与文库：二手汇编与转载页
    "baike.baidu.com", "www.docin.com", "max.book118.com", "www.doc88.com",
    # 词典释义、期刊目录、分类索引、会议日程与检索门户：不是情报正文
    "dict.youdao.com", "www.researching.cn", "js.bkzx.cn", "www.science.gov",
    "amostech.space", "read.cnki.net", "wiki.cnki.com.cn", "opaj.napstic.cn",
    "conference.sdo.esoc.esa.int", "tudasportal.uni-nke.hu", "www.afahc.ro",
}
# 标题即目录或索引的条目：期刊卷期、首字母分类、网络释义一类。
JUNK_TITLE = re.compile(r"第s*d+s*卷|按首字母分类|网络释义|期刊目录|^s*searchs*$|检索结果", re.I)
DUP_TITLE = re.compile(r"^(.{6,}?)\s*[-–—|]\s*\1$")


def main(argv=None):
    parser = argparse.ArgumentParser(description="太空域采集语料清洗（默认 dry-run）")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)

    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    rows = connection.execute(
        "SELECT d.id, d.title, v.id AS version_id, v.metadata FROM documents d "
        "JOIN document_versions v ON v.id=d.current_version_id "
        "WHERE json_extract(v.metadata,'$.harvested_by')=?", (MARK,),
    ).fetchall()

    deleted, renamed, kept = [], [], 0
    for row in rows:
        metadata = json.loads(row["metadata"] or "{}")
        host = str(metadata.get("source") or "").casefold()
        title = (row["title"] or "").strip()
        if host in JUNK_HOSTS:
            deleted.append((row["id"], host, title[:50]))
            if args.apply:
                connection.execute("DELETE FROM document_versions WHERE document_id=?", (row["id"],))
                connection.execute("DELETE FROM documents WHERE id=?", (row["id"],))
            continue
        if JUNK_TITLE.search(title):
            deleted.append((row["id"], host, title[:50]))
            if args.apply:
                connection.execute("DELETE FROM document_versions WHERE document_id=?", (row["id"],))
                connection.execute("DELETE FROM documents WHERE id=?", (row["id"],))
            continue
        match = DUP_TITLE.match(title)
        if match:
            fixed = match.group(1).strip()
            renamed.append((row["id"], title, fixed))
            if args.apply:
                data = dict(metadata)
                data["title"] = fixed
                connection.execute("UPDATE documents SET title=? WHERE id=?", (fixed, row["id"]))
                connection.execute("UPDATE document_versions SET metadata=? WHERE id=?",
                                   (json.dumps(data, ensure_ascii=False), row["version_id"]))
            continue
        kept += 1
    if args.apply:
        connection.commit()
    print("扫描 %d 条｜删除 %d 条｜改名 %d 条｜保留 %d 条"
          % (len(rows), len(deleted), len(renamed), kept))
    for item in deleted[:8]:
        print("  删除", item[1], "|", item[2])
    for item in renamed[:6]:
        print("  改名", item[1][:48], "→", item[2][:48])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
