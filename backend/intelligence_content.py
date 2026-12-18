"""Extract and retain readable public intelligence while preserving evidence versions."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup
from fastapi import APIRouter
from pydantic import BaseModel, Field

from engines.sourcing.sourcing.core.news_text import (
    body_text, clean_line, launch_text, localized_summary, summary_text,
)

from . import core, retrieval

router = APIRouter(prefix="/api/v1/intel-hub/library", tags=["情报正文"])
VERSION = 2
NETWORK_PLATFORMS = {"defense_news", "gdelt", "rss", "", "dsh_search"}
NOISE_SELECTORS = (
    "script, style, nav, aside, footer, header, form, noscript, figure, "
    "[hidden], [aria-hidden=true], .related-posts, .advertisement, .newsletter, "
    ".byline, .share, .social-share, .comments, .read-more, .caption"
)


def _json_nodes(value):
    if isinstance(value, list):
        for item in value:
            yield from _json_nodes(item)
    elif isinstance(value, dict):
        yield value
        yield from _json_nodes(value.get("@graph"))


def extract_article(raw, title=""):
    """Extract attributed article paragraphs from public article markup."""
    soup = BeautifulSoup(raw, "html.parser")
    structured = []
    for node in soup.select('script[type="application/ld+json"]'):
        try:
            candidates = list(_json_nodes(json.loads(node.get_text())))
        except (TypeError, ValueError):
            continue
        for entry in candidates:
            types = entry.get("@type") or []
            types = [types] if isinstance(types, str) else types if isinstance(types, list) else []
            if not any(isinstance(name, str) and ("Article" in name or name == "BlogPosting") for name in types):
                continue
            free = entry.get("isAccessibleForFree")
            if free is False or str(free).lower() == "false":
                return ""
            value = entry.get("articleBody")
            if isinstance(value, str):
                structured.append(body_text(value, titles=(title, entry.get("headline") or "")))
    for node in soup.select(NOISE_SELECTORS):
        node.decompose()
    matches = []
    for node in soup.select('[itemprop="articleBody"], .article-body, .article-content, .entry-content, .post-content, main article, article'):
        paragraphs = "\n".join(part.get_text(" ", strip=True) for part in node.select("p, blockquote"))
        parsed = body_text(paragraphs, titles=(title,))
        if len(parsed) >= 220:
            matches.append(parsed)
    if not matches:
        main = soup.find("main")
        if main:
            paragraphs = "\n".join(part.get_text(" ", strip=True) for part in main.select("p"))
            parsed = body_text(paragraphs, titles=(title,))
            if len(parsed) >= 380 and "\n\n" in parsed:
                matches.append(parsed)
    body = max((*structured, *matches), key=len, default="")
    return body if len(body) >= 220 else ""


def _host(url):
    try:
        parsed = urlsplit(url or "")
        return parsed.hostname if parsed.scheme in ("http", "https") and not parsed.username and not parsed.password else ""
    except ValueError:
        return ""


def fetch_article(url, title):
    try:
        raw, media, entry_url = retrieval.get_public(url, max_bytes=3_500_000, timeout=7, max_seconds=15)
        if "html" not in media.lower():
            return "", ""
        body = extract_article(raw, title)
        return (body, entry_url) if body else ("", "")
    except (httpx.HTTPError, OSError, ValueError, UnicodeError):
        return "", ""


def fetch_batch(candidates, limit):
    if limit < 1:
        return {}
    selected = {}
    domains = Counter()
    for url, title in candidates:
        host = _host(url)
        if not host or url in selected or domains[host] >= 2:
            continue
        selected[url] = title
        domains[host] += 1
        if len(selected) == limit:
            break
    if not selected:
        return {}
    with ThreadPoolExecutor(max_workers=min(5, len(selected))) as pool:
        results = pool.map(fetch_article, selected, selected.values())
        return dict(zip(selected, results))


def crawler_records(items):
    if not core.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='items'"):
        return {}
    wanted = {(item.get("platform"), item.get("item_id")) for item in items
              if item.get("platform") and item.get("item_id")}
    found = {}
    with core.connect() as connection:
        for platform, ident in wanted:
            row = connection.execute(
                """SELECT title, "desc" AS body, url, first_seen
                   FROM items WHERE platform=? AND item_id=?""",
                (platform, ident),
            ).fetchone()
            if row:
                found[(platform, ident)] = dict(row)
    return found


def _launch(title, platform, text, provider):
    if platform != "launches":
        return ""
    line = next((line for line in text.splitlines() if line.count("|") >= 2), "")
    fields = [clean_line(value) for value in line.split("|")]
    if len(fields) < 3 or len(fields) > 6:
        return ""
    original = [clean_line(value) for value in title.split("|")]
    mission = original[-1] or fields[-1]
    rocket = original[0] if len(original) > 1 else ""
    if not provider:
        provider = fields[0]
    location = next((field for field in reversed(fields[:-1]) if field and field != provider and field != rocket), "")
    return launch_text(mission=mission, rocket=rocket, provider=provider, location=location, planned=False)


def prepare(title, source, *, platform="", origin_title="", provider="", localized="", scope="feed_excerpt"):
    original = origin_title or title
    structured = _launch(original, platform, source, provider)
    body = structured or body_text(source, titles=(title, original))
    if structured or (platform == "launches" and body.startswith("任务名称为 ")):
        scope = "structured"
    summary = summary_text(body.split("\n\n", 1)[0]) if body else ""
    chinese = localized_summary(localized, body) if summary else ""
    return {
        "body": body, "summary": chinese or summary, "source_summary": summary,
        "content_scope": scope if summary else "lead", "summary_language": "zh" if chinese else "",
        "reading_version": VERSION,
    }


def presentation(title, content, metadata):
    if metadata.get("reading_version") == VERSION:
        return metadata.get("summary", ""), metadata.get("content_scope", "lead")
    profile = prepare(title, content, platform=metadata.get("platform", ""),
                      origin_title=metadata.get("original_title", ""),
                      provider=metadata.get("source", ""),
                      localized=metadata.get("desc_zh", ""),
                      scope=metadata.get("content_scope") or "feed_excerpt")
    return profile["summary"], profile["content_scope"]


def metadata_fields(profile):
    return {key: value for key, value in profile.items() if key != "body"}


def _save_profile(row, profile, extra):
    """Advance the selected version only if it is still current. Leave past evidence intact."""
    body = profile["body"]
    with core.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        current = connection.execute(
            """SELECT d.current_version_id, v.metadata FROM documents d JOIN document_versions v
               ON v.id=d.current_version_id WHERE d.id=?""", (row["id"],),
        ).fetchone()
        if not current or current["current_version_id"] != row["version_id"]:
            return False
        meta = json.loads(current["metadata"])
        meta.update(metadata_fields(profile), **extra)
        if not body or body == row["content"]:
            connection.execute("UPDATE document_versions SET metadata=? WHERE id=?",
                               (core.dump(meta), row["version_id"]))
            return True
        digest = hashlib.sha256(body.encode()).hexdigest()
        prior = connection.execute(
            "SELECT id FROM document_versions WHERE document_id=? AND hash=?", (row["id"], digest),
        ).fetchone()
        if prior:
            target = prior["id"]
            # A known version is already citable. Refresh its reading metadata only when adopted.
            connection.execute("UPDATE document_versions SET metadata=? WHERE id=?", (core.dump(meta), target))
        else:
            target = core.uid("dv")
            connection.execute("INSERT INTO document_versions VALUES(?,?,?,?,?,?,?)",
                               (target, row["id"], body, digest, row["file_path"], core.dump(meta), core.now()))
        connection.execute("UPDATE documents SET current_version_id=? WHERE id=?", (target, row["id"]))
        return True


def _archived_source(row, meta, candidates):
    raw = candidates.get((meta.get("platform"), meta.get("crawler_item_id")))
    if not raw and row["url"] and not row["url"].startswith("intel://"):
        raw = candidates.get(row["url"].rstrip("/"))
    return raw or {}


def refresh_project(project_id, *, fetch_limit=0):
    """Rebuild publication text for existing intelligence and supplement weak public cases."""
    core.require_project(project_id)
    rows = core.rows(
        """SELECT d.id, d.title, d.url, d.kind, v.id AS version_id, v.content, v.metadata, v.file_path
           FROM documents d JOIN document_versions v ON v.id=d.current_version_id
           WHERE d.project_id=? AND d.kind IN ('intel','rss','webpage','legacy_excerpt')
           ORDER BY d.rowid DESC""", (project_id,),
    )
    shared = bool(core.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='items'"))
    crawled = {}
    if shared:
        for item in core.rows("""SELECT platform, item_id, title, "desc" AS body, url, first_seen
                                  FROM items WHERE platform IN ('defense_news','gdelt','launches','telegram','mastodon','youtube','fchan')"""):
            crawled[(item["platform"], item["item_id"])] = item
            if item["url"]:
                crawled.setdefault(item["url"].rstrip("/"), item)
    cache = {}
    if core.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='translations'"):
        cache = {entry["source"]: entry["zh"] for entry in core.rows("SELECT source, zh FROM translations")}
    prepared = []
    for row in rows:
        meta = json.loads(row["metadata"])
        raw = _archived_source(row, meta, crawled)
        platform = raw.get("platform") or meta.get("platform") or meta.get("legacy_platform") or ""
        title = raw.get("title") or meta.get("original_title") or row["title"]
        source = row["content"]
        scope = meta.get("content_scope") or ("web_article" if row["kind"] == "webpage" else "feed_excerpt")
        if raw.get("body") and scope not in {"web_article", "structured"} and not meta.get("manual_notes"):
            source = raw["body"]
        archive_summary = summary_text(body_text(source, titles=(title, row["title"])).split("\n\n", 1)[0])
        localized = (
            (meta.get("summary") if meta.get("summary_language") == "zh" else "")
            or meta.get("desc_zh")
            or cache.get(archive_summary)
            or cache.get(source.strip()[:450])
            or (row["content"] if source != row["content"] else "")
        )
        if localized == row["content"]:
            localized = body_text(localized, titles=(title, row["title"]))
        profile = prepare(row["title"], source, platform=platform, origin_title=title,
                          provider=meta.get("source") or "", localized=localized, scope=scope)
        if not profile["body"] and source != row["content"]:
            profile = prepare(row["title"], row["content"], platform=platform, origin_title=title,
                              provider=meta.get("source") or "", localized=localized, scope=scope)
        url = meta.get("original_url") or row["url"]
        prepared.append((row, meta, title, platform, profile, url, localized, raw.get("first_seen")))
    candidates = sorted(prepared, key=lambda entry: min(500, len(entry[4]["body"])))
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="seconds")
    fetched = fetch_batch(((url, title) for _, meta, title, platform, profile, url, _, _ in candidates
                           if platform in NETWORK_PLATFORMS and profile["content_scope"] != "web_article"
                           and len(profile["body"]) < 500 and not meta.get("reading_source_url")
                           and (meta.get("reading_checked_at") or "") < cutoff), fetch_limit)
    totals = Counter()
    for row, meta, title, platform, profile, url, localized, first_seen in prepared:
        extra = {"original_title": title}
        if first_seen and not meta.get("original_collected_at"):
            extra["original_collected_at"] = first_seen
        if not meta.get("title_zh") and cache.get(title):
            extra["title_zh"] = cache[title]
        if url in fetched:
            extra["reading_checked_at"] = core.now()
        body, resolved = fetched.get(url, ("", ""))
        if body and len(body) > len(profile["body"]):
            profile = prepare(row["title"], body, origin_title=title,
                              localized=localized, scope="web_article")
            extra["reading_source_url"] = resolved
            totals["extracted"] += 1
        if profile["body"] == row["content"] and all(meta.get(k) == v for k, v in {**metadata_fields(profile), **extra}.items()):
            totals["unchanged"] += 1
        elif _save_profile(row, profile, extra):
            totals["updated"] += 1
        totals["readable" if profile["summary"] else "leads"] += 1
    return {"total": len(rows), "attempted": len(fetched), "extracted": totals["extracted"],
            "updated": totals["updated"], "unchanged": totals["unchanged"],
            "readable": totals["readable"], "leads": totals["leads"]}


class ReadabilityInput(BaseModel):
    project_id: str
    fetch_limit: int = Field(default=0, ge=0, le=80)


@router.post("/readability")
def improve_existing(payload: ReadabilityInput):
    return refresh_project(payload.project_id, fetch_limit=payload.fetch_limit)

