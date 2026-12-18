"""Freeze source provenance and extract exact snippets before writing."""
from __future__ import annotations

import json
import re
import httpx

from . import core, research_runs as trace, retrieval

MAX_CONTEXT = 43000
REMOTE_LIMIT = 5


def origin(document):
    metadata = document.get("metadata") or {}
    if metadata.get("parser") == "deepseek_fetch" or metadata.get("provider_id") == "deepseek_web":
        return "dsh"
    if document.get("kind") in {"webpage", "rss", "intel", "legacy_excerpt"} or metadata.get("source_id"):
        return "crawler"
    return "knowledge"


def _terms(title):
    terms = set(re.findall(r"[a-zA-Z0-9]{3,}", title.lower()))
    for span in re.findall(r"[\u4e00-\u9fff]+", title):
        terms.update(span[index:index + 2] for index in range(len(span) - 1))
    return terms


def fragment(document, terms):
    content = document.get("content") or ""
    matches = [match for match in re.finditer(r"[^\r\n]+", content)
               if len(match.group().strip()) >= 12]
    if not matches:
        matches = list(re.finditer(r"\S[^\r\n]*", content))
    if not matches:
        return None
    match = max(matches, key=lambda item: sum(term in item.group().lower() for term in terms))
    value = match.group()
    start = match.start() + len(value) - len(value.lstrip())
    excerpt = value.strip()[:280]
    return {
        "source": origin(document),
        "document_id": document["id"],
        "title": document["title"],
        "version_id": document["version_id"],
        "location": f"字符 {start + 1}–{start + len(excerpt)}",
        "excerpt": excerpt,
    }


def _lookup(job, query):
    from .jobs import check_cancel

    cache = core.FILES / job["id"] / "search-leads.json"
    if cache.exists():
        return json.loads(cache.read_text("utf-8"))
    terms = retrieval.remote_search(query, REMOTE_LIMIT)
    check_cancel(job["id"])
    leads = [{"title": str(item.get("title") or "")[:140],
              "url": str(item.get("url") or "")[:500],
              "snippet": str(item.get("snippet") or "")[:260]} for item in terms]
    tmp = cache.with_suffix(".tmp")
    tmp.write_text(core.dump(leads), "utf-8")
    tmp.replace(cache)
    return leads


def prepare(job, snapshot, title):
    """Keep exact file-version provenance and separate search leads from verified material."""
    sources = {key: [] for key in trace.SOURCE_NAMES}
    materials = {row["version_id"]: row for row in snapshot.get("materials", [])}
    existing_evidence = snapshot.get("evidence", [])
    for evidence in existing_evidence:
        version_id = evidence["version_id"]
        if version_id in materials:
            continue
        row = core.one(
            "SELECT d.id,d.kind,d.title,v.id AS version_id,v.metadata "
            "FROM document_versions v JOIN documents d ON d.id=v.document_id "
            "WHERE v.id=? AND d.project_id=?", (version_id, job["project_id"]),
        )
        if row:
            materials[version_id] = core.decode(row)
    for document in materials.values():
        sources[origin(document)].append(document)

    leads = []
    query = (job["payload"].get("online_query") or "").strip()
    for key, documents in sources.items():
        reports = {"candidate_documents": len(documents)}
        if key != "dsh" or not query:
            message = f"已选 {len(documents)} 个资料版本" if documents else "本次未选用此来源"
            trace.record(job, key, "done" if documents else "skipped", message, metrics=reports)
            continue
        trace.record(job, key, "running", "正在向 DeepSeek 发起公开资料检索", metrics=reports)
        try:
            leads = _lookup(job, query)
        except (ValueError, TimeoutError, httpx.HTTPError):
            trace.record(job, key, "failed", "在线检索未返回可用结果，继续使用已选材料", metrics=reports)
        else:
            trace.record(job, key, "done", f"返回 {len(leads)} 条检索线索，原文待核验",
                         metrics={**reports, "search_leads": len(leads)})

    trace.record(job, "extract", "running", "按稿件主题筛选资料片段并保留原文定位")
    items = []
    picked_versions = set()
    for evidence in existing_evidence:
        document = materials.get(evidence["version_id"])
        if not document:
            continue
        excerpt = evidence["quote"][:280]
        items.append({
            "source": origin(document), "document_id": document["id"], "title": document["title"],
            "version_id": evidence["version_id"],
            "location": f"字符 {evidence['start_char'] + 1}–{evidence['start_char'] + len(excerpt)}",
            "excerpt": excerpt,
        })
        picked_versions.add(evidence["version_id"])
    terms = _terms(title)
    for document in materials.values():
        if document["version_id"] not in picked_versions:
            picked = fragment(document, terms)
            if picked:
                items.append(picked)
    kept = []
    seen = set()
    for item in items:
        key = (item["version_id"], re.sub(r"\s+", " ", item["excerpt"]).casefold())
        if key not in seen:
            seen.add(key)
            kept.append(item)
    ready = {**snapshot}
    for key, values in (("located_excerpts", kept), ("discovery_leads_do_not_cite", leads)):
        if values:
            bounded = []
            for item in values:
                candidate = bounded + [item]
                if len(core.dump({**ready, key: candidate})) > MAX_CONTEXT:
                    break
                bounded.append(item)
            if bounded:
                ready[key] = bounded
    adopted = len({item["version_id"] for item in kept})
    trace.record(job, "extract", "done", f"提取 {len(kept)} 段原文，覆盖 {adopted} 个资料版本",
                 metrics={"candidate_documents": len(materials), "evidence_count": len(kept),
                          "matched_documents": adopted,
                          "coverage_percent": round(100 * adopted / len(materials), 1) if materials else None},
                 evidence=kept[:12])
    return ready
