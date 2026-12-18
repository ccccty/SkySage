# -*- coding: utf-8 -*-
"""按太空域语料写精选研判稿：取证 → 模型成稿 → 写 manuscripts 并上架研报中心。

正文规范沿用 backend/report_autogen.py：只依据给定材料，不引入材料之外的事实与数字，
不写媒体名与网址，不写「待核实」一类标注，五节结构（判断／事实／分析／影响／观察点）。
出处留在 metadata.source_document_ids，另出一份证据索引供复核。

用法：
    python scripts/space_reports.py --only 1
    python scripts/space_reports.py --all
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import core, model_gateway, space_research  # noqa: E402

PROJECT = "prj_default"
DOC_DIR = ROOT / "docs"
AUDIT = ROOT / "audit" / "space-reports"

SYSTEM = ('你是防务情报研报作者，按给定材料写简体中文研判稿。只使用材料中出现的事实、型号、机构、'
          '数量与时间；材料没有的数字、型号与时间一律不写，需要说明机理时只作定性分析。'
          '正文不出现媒体名称、记者名、网址与「据XX报道」这类标注；需要交代出处时统一写“公开报道”。'
          '不写「待核实」「仅供参考」这类话，不用口号式短句，段落连贯。')

STRUCTURE = ('结构：开篇两到三句给出核心判断，随后五节，节标题依次为「判断」「事实」「分析」「影响」「观察点」。'
             '「事实」只复述材料中的事件、装备、数量与时间；「分析」写机理、约束与不确定性；'
             '「影响」写对作战运用、采办、产业或地区态势的影响；「观察点」列四到六条可跟踪的指标。'
             '全文 1600 至 2400 字。只输出 Markdown 正文，不要重复标题，不要附注与参考文献。')

TOPICS = [
    {"slot": 1, "id": "R1", "source_topic": "SP-T01",
     "title": "天基预警与跟踪星座的组网进展与能力边界",
     "angle": "以美国下一代过顶红外、高超声速跟踪星座与太空发展局批次采购为主线，评估预警跟踪链路的覆盖、时延与拦截窗口的关系，并说明材料尚不能支撑的判断。"},
    {"slot": 2, "id": "R2", "source_topic": "SP-T11",
     "title": "低轨巨型星座的军事化路径与链路攻防",
     "angle": "以星链、星盾一类低轨星座的军用化为线索，分析其在通信、导航与侦察上的耦合方式，以及干扰、压制、终端管控三类反制手段的成本结构。"},
    {"slot": 3, "id": "R3", "source_topic": "SP-T08",
     "title": "反卫试验、碎片事件与轨道环境治理",
     "angle": "以反卫试验与碎片生成事件为主线，评估碎片对特定轨道带的长期影响、规避成本与治理机制的约束力。"},
    {"slot": 4, "id": "R4", "source_topic": "SP-T05",
     "title": "卫星导航干扰欺骗对精确打击与民用运行的影响",
     "angle": "以导航干扰与欺骗事件为主线，分析干扰源定位、欺骗识别与备份导航手段的现状，以及对手方在冲突中的使用门槛。"},
    {"slot": 5, "id": "R5", "source_topic": "SP-T06",
     "title": "太空网络攻击面与地面段安全",
     "angle": "以卫星网络与地面段的攻击事件为主线，分析终端、运控与供应链三个环节的暴露面，以及防护投入的优先次序。"},
]

MATERIALS = 16
MIN_BODY = 900


def _today():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def materials(topic_id, limit=MATERIALS):
    topic = space_research.TOPIC_INDEX[topic_id]
    items = space_research.resolve_evidence(PROJECT, topic, limit=limit * 3)
    picked, seen = [], set()
    for item in items:
        title = (item.get("title") or "").strip()
        if not title or title.casefold() in seen:
            continue
        seen.add(title.casefold())
        picked.append(item)
        if len(picked) >= limit:
            break
    return picked


def _block(items):
    lines = []
    for index, item in enumerate(items, 1):
        summary = (item.get("summary") or "").strip()
        nodes = "、".join(item.get("matched_nodes") or [])
        lines.append("%d. %s（%s｜节点 %s）\n要点：%s" % (
            index, (item.get("title") or "").strip(),
            (item.get("published") or "")[:10] or "时间未标注", nodes or "未标注",
            summary[:320] or "材料未给出摘要"))
    return "\n\n".join(lines)


def ask(topic, items):
    prompt = ("研报题目：%s\n写作侧重：%s\n\n可用材料（只能使用下列材料中的事实与数字）：\n%s\n\n%s"
              % (topic["title"], topic["angle"], _block(items), STRUCTURE))
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    body, meta = model_gateway.chat(messages, max_tokens=7000)
    return str(body).strip(), str((meta or {}).get("model") or "")


def summary_of(body):
    text = re.sub(r"[#>*\-\s]+", " ", body)
    return text.strip()[:240]


def store(topic, body, items, model, publish=True):
    ident = core.uid("ms")
    title = "%s：%s 太空态势研判" % (topic["title"], _today())
    meta = {"status": "published" if publish else "draft", "mode": "model", "topic": topic["title"],
            "topic_id": topic["source_topic"], "report_slot": topic["id"],
            "generated_by": "space_report", "generated_at": core.now(), "model": model,
            "space_domain": "太空态势", "auto": False,
            "evidence_ids": [item["document_id"] for item in items],
            "source_document_ids": [item["document_id"] for item in items],
            "source_names": list(dict.fromkeys([item.get("source") or "" for item in items]))[:16]}
    with core.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("INSERT INTO manuscripts VALUES(?,?,?,?,?,?,?,?,?)",
                           (ident, PROJECT, "intelligence", title, body, 1,
                            core.dump(meta), core.now(), core.now()))
        connection.execute("INSERT INTO manuscript_versions VALUES(?,?,?,?,?,?)",
                           (core.uid("mv"), ident, 1, body, core.dump(meta), core.now()))
        if publish:
            connection.execute("INSERT INTO portal_report_editions VALUES(?,?,?,?,?,1)",
                               (ident, 1, topic["title"], summary_of(body), core.now()))
    return ident, title


def main(argv=None):
    parser = argparse.ArgumentParser(description="太空域精选研报生成")
    parser.add_argument("--only", default="", help="只跑某几篇，如 1 或 1,3")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    core.init()
    AUDIT.mkdir(parents=True, exist_ok=True)
    wanted = [int(x) for x in re.split(r"[,，]", args.only) if x.strip().isdigit()] if args.only else []
    topics = [t for t in TOPICS if not wanted or t["slot"] in wanted]
    results, documents = [], []
    for topic in topics:
        items = materials(topic["source_topic"])
        print("第 %d 篇 %s：取证 %d 条" % (topic["slot"], topic["title"], len(items)), flush=True)
        if len(items) < 6:
            print("  材料不足，跳过", flush=True)
            continue
        if args.dry_run:
            results.append({"slot": topic["slot"], "title": topic["title"], "materials": len(items)})
            continue
        try:
            body, model = ask(topic, items)
        except Exception as exc:  # noqa: BLE001
            print("  生成失败：%s" % str(exc)[:200], flush=True)
            continue
        if len(body) < MIN_BODY:
            print("  正文 %d 字，过短，重试一次" % len(body), flush=True)
            try:
                body, model = ask(topic, items)
            except Exception as exc:  # noqa: BLE001
                print("  重试失败：%s" % str(exc)[:160], flush=True)
                continue
        if len(body) < MIN_BODY:
            print("  仍不足 %d 字，丢弃" % MIN_BODY, flush=True)
            continue
        ident, title = store(topic, body, items, model)
        print("  成稿 %d 字，稿件 %s" % (len(body), ident), flush=True)
        results.append({"slot": topic["slot"], "id": topic["id"], "title": title,
                        "manuscript_id": ident, "chars": len(body), "materials": len(items),
                        "model": model, "topic_id": topic["source_topic"]})
        documents.append((topic, body, items))
        time.sleep(1.5)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    (AUDIT / ("reports-%s.json" % stamp)).write_text(
        json.dumps({"generated_at": core.now(), "results": results}, ensure_ascii=False, indent=1),
        encoding="utf-8")

    if documents:
        parts = ["# 太空态势与防护精选研报", "",
                 "生成日期：%s ｜ 共 %d 篇" % (_today(), len(documents)), ""]
        for topic, body, items in documents:
            parts += ["## %s" % topic["title"], "", body.strip(), ""]
        (DOC_DIR / ("精选研报_太空态势_%s.md" % stamp)).write_text("\n".join(parts), encoding="utf-8")
        index = ["# 精选研报证据索引", "",
                 "记录每篇研判引用的条目，供内部复核；正文不出现出处。", ""]
        for topic, body, items in documents:
            index += ["## %s" % topic["title"], ""]
            for item in items:
                index.append("- %s ｜ %s ｜ %s" % (
                    (item.get("published") or "")[:10] or "时间未标注",
                    (item.get("title") or "").strip(), (item.get("source") or "").strip()))
            index.append("")
        (DOC_DIR / ("精选研报_证据索引_%s.md" % stamp)).write_text("\n".join(index), encoding="utf-8")

    print(json.dumps({"generated": len(documents), "results": results}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
