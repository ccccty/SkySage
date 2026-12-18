"""Search the records indexed in the shared platform SQLite database."""
from typing import Literal
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from engines.sourcing.sourcing.services.intel import INTEL_PLATFORMS

from . import core, intelligence_content
from .intel_hub import _escape_like, _web_url

router = APIRouter(prefix="/api/v1/data-catalog", tags=["统一数据中心"])
CatalogKind = Literal["", "documents", "manuscripts", "datasets", "artifacts", "crawler", "jobs"]
SOURCES = {
    "documents": ("SELECT id,title,kind detail,created_at,0 AS bytes,'' AS version FROM documents WHERE project_id=?", 1),
    "manuscripts": ("SELECT id,title,kind detail,updated_at created_at,0 AS bytes,CAST(revision AS TEXT) AS version FROM manuscripts WHERE project_id=?", 1),
    "datasets": ("SELECT id,name title,status detail,created_at,COALESCE(json_extract(metadata,'$.bytes'),0) AS bytes,'' AS version FROM datasets WHERE project_id=?", 1),
    "artifacts": ("SELECT id,name title,kind detail,created_at,size AS bytes,'' AS version FROM artifacts WHERE project_id=?", 1),
    "jobs": ("SELECT id,COALESCE(NULLIF(json_extract(payload,'$.title'),''),NULLIF(json_extract(payload,'$.name'),''),kind) AS title,status detail,updated_at created_at,0 AS bytes,'' AS version FROM jobs WHERE project_id=?", 1),
    "crawler": ("SELECT item_id id,COALESCE(NULLIF(title,''),item_id) title,platform detail,last_seen created_at,0 AS bytes,'' AS version FROM items", 0),
}


def _crawler_exists():
    return core.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='items'") is not None


@router.get("")
def catalog(
    project_id: str, kind: CatalogKind = "", q: str = Query("", max_length=200),
    page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=50),
):
    core.require_project(project_id)
    statements = []
    values = []
    crawler_ready = _crawler_exists()
    for source, (selection, scoped) in SOURCES.items():
        if source == "crawler" and not crawler_ready:
            continue
        statements.append(f"SELECT '{source}' AS category, * FROM ({selection})")
        if scoped:
            values.append(project_id)
    cte = "WITH catalog AS (" + " UNION ALL ".join(statements) + ") "
    filters = ""
    if q.strip():
        term = "%" + _escape_like(q.strip()) + "%"
        filters = " WHERE (title LIKE ? ESCAPE '\\' OR detail LIKE ? ESCAPE '\\')"
        values.extend([term, term])
    counts = {row["category"]: row["count"] for row in core.rows(
        cte + "SELECT category,COUNT(*) AS count FROM catalog" + filters + " GROUP BY category", values,
    )}
    if kind:
        filters += (" AND" if filters else " WHERE") + " category=?"
        values.append(kind)
    items = core.rows(
        cte + "SELECT * FROM catalog" + filters + " ORDER BY created_at DESC, category, detail, id LIMIT ? OFFSET ?",
        (*values, limit, (page - 1) * limit),
    )
    return {"items": items, "counts": counts, "total": counts.get(kind, 0) if kind else sum(counts.values()),
            "page": page, "limit": limit, "crawler_ready": crawler_ready}


def _crawler_record(platform, item_id):
    row = None
    if _crawler_exists():
        row = core.one(
            """SELECT platform, item_id, title, "desc" AS content, url, gmt_create,
                      first_seen, last_seen, category_id, keywords
               FROM items WHERE platform=? AND item_id=?""", (platform, item_id),
        )
    if not row:
        raise HTTPException(404, "爬取记录不存在")
    row["url"] = _web_url(row["url"])
    row["title"] = row["title"] or row["item_id"]
    return row


@router.get("/crawler")
def crawler_detail(platform: str, item_id: str):
    row = _crawler_record(platform, item_id)
    public = {key: row[key] for key in ("platform", "item_id", "title", "content", "url", "first_seen", "last_seen")}
    return {**public, "importable": platform in INTEL_PLATFORMS and bool((row["content"] or "").strip())}


class CrawlerImport(BaseModel):
    project_id: str
    platform: str
    item_id: str


@router.post("/crawler/import")
def import_crawler(payload: CrawlerImport):
    if payload.platform not in INTEL_PLATFORMS:
        raise ValueError("当前只支持将公开情报记录加入科研项目")
    row = _crawler_record(payload.platform, payload.item_id)
    profile = intelligence_content.prepare(row["title"], row["content"] or "", platform=row["platform"])
    resolved = ""
    if not profile["body"] and row["url"] and row["platform"] in intelligence_content.NETWORK_PLATFORMS:
        body, resolved = intelligence_content.fetch_article(row["url"], row["title"])
        profile = intelligence_content.prepare(row["title"], body, scope="web_article")
    if not profile["body"]:
        raise ValueError("这条记录暂时只有线索，原始来源也未能提取到可读正文")
    metadata = {
        "platform": row["platform"], "source": urlparse(row["url"]).hostname or row["platform"],
        "topic": row["category_id"], "original_collected_at": row["first_seen"],
        "published_at": row["gmt_create"] or row["first_seen"], "imported_at": core.now(),
        "crawler_item_id": row["item_id"], **intelligence_content.metadata_fields(profile),
    }
    if resolved:
        metadata["reading_source_url"] = resolved
    return core.store_document(payload.project_id, row["title"], profile["body"], row["url"] or None,
                               "intel", metadata, keep_current=True)

