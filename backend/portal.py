"""Read and publish project intelligence in the local portal."""
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urlparse

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from . import core, deliveries, intel_geo, intel_hub, intelligence_content

router = APIRouter(prefix="/api/v1/portal", tags=["情报门户"])
KINDS = ("intel", "rss", "webpage", "legacy_excerpt")
REPORT_KINDS = ("proposal", "intelligence")
FACETS = ("kind", "topic", "region", "source")
FEED_CATALOG = Path("engines") / "sourcing" / "config" / "intel_feeds.json"
TIMELINE_DAYS = 14
CHANNEL_LABELS = {"official": "官方机构", "thinktank": "智库院校", "media": "专业媒体",
                  "social": "社媒渠道", "other": "其他"}
# 来源性质判定按「具体 → 宽泛」顺序匹配，命中即归类
CHANNEL_RULES = (
    ("social", re.compile(r"mastodon|telegram|twitter|t\.me|weibo|微博|社媒|reddit|vk\.com", re.I)),
    ("official", re.compile(r"国防部|国防|總参谋|总参谋|司令部|白宫|国会|议会|政府|五角大楼|"
                            r"ministry of defen|department of defen|ministry of defence|"
                            r"nato|北约|\.mil\b|\bgov\b|pentagon|congress", re.I)),
    ("thinktank", re.compile(r"研究所|研究院|智库|学会|战略研究|大学|学院|"
                             r"institute|foundation|university|\bcsis\b|\brusi\b|\biiss\b|\brand\b", re.I)),
)


def _norm_name(value):
    return re.sub(r"\s+", " ", str(value or "")).strip().casefold()


@lru_cache(maxsize=1)
def _feed_names():
    """情报源目录里的 id / 正式名 → 正式名；用来把英文 id 样式的来源名归并成同一条。"""
    mapping = {}
    try:
        data = json.loads((core.ROOT / FEED_CATALOG).read_text("utf-8"))
    except (OSError, ValueError):
        return mapping
    for entry in data.get("feeds") or []:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        mapping[_norm_name(entry.get("id"))] = name
        mapping[_norm_name(name)] = name
    return mapping


def canonical_source(name):
    """别名归一：defence24_pl / Defence24 (Polish) 统一成目录里的正式名。"""
    raw = str(name or "").strip()
    if not raw:
        return ""
    return _feed_names().get(_norm_name(raw), raw)


def channel_of(name):
    for key, pattern in CHANNEL_RULES:
        if pattern.search(str(name or "")):
            return key
    return "media" if str(name or "").strip() else "other"


def _source_alias_index(items):
    """原始来源名 → 正式名，以及正式名 → 全部原始名（供来源筛选展开）。"""
    alias, groups = {}, defaultdict(set)
    for item in items:
        raw = str(item.get("source") or "").strip()
        if not raw:
            continue
        canonical = canonical_source(raw)
        alias[raw] = canonical
        groups[canonical].add(raw)
    return alias, groups


def _timeline(items):
    """近 14 天入库曲线（UTC 日）：给门户趋势条供数。"""
    days = [(datetime.now(timezone.utc) - timedelta(days=offset)).date()
            for offset in range(TIMELINE_DAYS - 1, -1, -1)]
    counts = Counter()
    for item in items:
        stamp = item.get("_ts")
        if stamp is not None:
            counts[stamp.date()] += 1
    return [{"day": day.isoformat(), "count": counts.get(day, 0)} for day in days]


def _channel_mix(items):
    """来源性质构成：官方 / 智库院校 / 专业媒体 / 社媒。"""
    counts, names = Counter(), defaultdict(set)
    for item in items:
        source = str(item.get("source") or "").strip()
        key = channel_of(source)
        counts[key] += 1
        if source:
            names[key].add(canonical_source(source))
    order = ["official", "thinktank", "media", "social", "other"]
    return [{"name": key, "label": CHANNEL_LABELS[key], "count": counts[key],
             "sources": len(names[key])} for key in order if counts[key]]
REPORTS = """
    SELECT p.manuscript_id, p.revision, p.topic, p.summary, p.published_at, m.kind, m.title
    FROM portal_report_editions p JOIN manuscripts m ON m.id=p.manuscript_id
"""


def init():
    with core.connect() as connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS portal_report_editions (
                manuscript_id TEXT NOT NULL,
                revision INTEGER NOT NULL,
                topic TEXT NOT NULL,
                summary TEXT NOT NULL,
                published_at TEXT NOT NULL,
                is_current INTEGER NOT NULL,
                PRIMARY KEY (manuscript_id, revision),
                FOREIGN KEY (manuscript_id, revision) REFERENCES manuscript_versions(manuscript_id, revision)
            );
            CREATE UNIQUE INDEX IF NOT EXISTS portal_report_current
                ON portal_report_editions(manuscript_id) WHERE is_current=1;
        """)


def _record(row, names):
    item = intel_hub._library_item(row, names)
    meta = intel_hub._meta(row["metadata"])
    summary, content_scope = intelligence_content.presentation(
        item["title"], item["_content"], meta,
    )
    original_title = meta.get("original_title") or item["title"]
    item["title"] = item["title_zh"] or original_title
    item["original_title"] = original_title
    item["snippet"] = summary
    try:
        host = urlparse(item["url"]).hostname
    except ValueError:
        host = None
    item["source"] = item["source"] or meta.get("legacy_platform") or host or ""
    classification = meta.get("classification")
    legacy_topic = classification.get("topic", "") if isinstance(classification, dict) else ""
    item["topic"] = item["topic"] or item["category"] or legacy_topic
    item["content_scope"] = content_scope
    item["summary_language"] = meta.get("summary_language") or ""
    item["scheduled"] = bool(meta.get("platform") == "launches" and item["_ts"]
                             and item["_ts"] > datetime.now(timezone.utc))
    item["imported_at"] = meta.get("acquired_at") or item["imported_at"]
    item["countries"] = item["countries"] or intel_geo.countries(item["title"] + " " + summary)
    item["source_name"] = canonical_source(item["source"])
    item["_meta"] = meta
    return item


def _library(project_id, ident=None, include_body=True):
    statement = intel_hub.LIBRARY_SQL
    if not include_body:
        statement = statement.replace("v.content content", "substr(v.content, 1, 700) content")
    query = statement + "d.kind IN (?,?,?,?)"
    params = list(KINDS)
    if project_id is not None:
        query += " AND d.project_id=?"
        params.append(project_id)
    if ident is not None:
        query += " AND d.id=?"
        params.append(ident)
    names = intel_hub._source_names()
    return [_record(row, names) for row in core.rows(query, params)]


def _score(item, query, fields, exact):
    if not query:
        return 0
    title = (item["title"] + "\n" + item["original_title"]).casefold()
    values = {"title": title, "summary": item["snippet"].casefold(), "body": item["_content"].casefold()}
    terms = [query] if exact else query.split()
    weights = {"title": 8, "summary": 4, "body": 1}
    total = 0
    for term in terms:
        matched = sum(weights[field] for field in fields if term in values[field])
        if not matched:
            return 0
        total += matched
    return total


@router.get("/intelligence")
def search_intelligence(
    project_id: str, scope: Literal["project", "all"] = "project",
    q: str = Query("", max_length=200), fields: str = "title,summary,body",
    exact: bool = False, kind: str = "", topic: str = "", region: str = "", source: str = "",
    days: int = Query(0, ge=0, le=3650), sort: Literal["latest", "relevance"] = "latest",
    page: int = Query(1, ge=1), limit: int = Query(14, ge=1, le=50),
):
    core.require_project(project_id)
    query = q.strip().casefold()
    search_fields = {"title", "summary", "body"}.intersection(fields.split(",")) or {"title", "summary", "body"}
    cutoff = datetime.now(timezone.utc) - timedelta(days=days) if days else None
    filters = {"kind": kind, "topic": topic, "region": region, "source": source}
    facets = {name: Counter() for name in FACETS}
    results = []
    rows = _library(project_id if scope == "project" else None,
                    include_body=bool(query and "body" in search_fields))
    # 来源别名归一：同一家源的中英名/英文 id 合成一条，筛选时按别名组展开
    alias, groups = _source_alias_index(rows)
    wanted_source = filters["source"]
    source_group = groups.get(wanted_source) or {wanted_source} if wanted_source else None
    for item in rows:
        if not item["snippet"]:
            continue
        if cutoff and (not item["_ts"] or item["_ts"] < cutoff):
            continue
        score = _score(item, query, search_fields, exact)
        if query and not score:
            continue
        raw_source = str(item.get("source") or "").strip()
        canonical = alias.get(raw_source, raw_source)
        item["source_name"] = canonical
        choices = {"kind": [item["kind"]], "topic": [item["topic"]],
                   "region": item["countries"], "source": [canonical] if canonical else []}
        source_hit = True
        if wanted_source:
            source_hit = canonical == wanted_source or raw_source in source_group
        mismatches = {name for name, value in filters.items()
                      if value and (not source_hit if name == "source" else value not in choices[name])}
        for name in FACETS:
            if not mismatches - {name}:
                facets[name].update(value for value in choices[name] if value)
        if not mismatches:
            item["_score"] = score
            results.append(item)
    results.sort(key=lambda item: (
        not item["scheduled"],
        item["_score"] if sort == "relevance" else 0,
        item["_ts"] or intel_hub.MIN_TIME, item["id"],
    ), reverse=True)
    offset = (page - 1) * limit
    return {
        "items": [intel_hub._public(item) for item in results[offset:offset + limit]],
        "facets": {name: intel_hub._rank(counts, 100) for name, counts in facets.items()},
        "timeline": _timeline(results), "channel_mix": _channel_mix(results),
        "total": len(results), "page": page, "limit": limit,
    }


def _document(project_id, ident):
    items = _library(project_id, ident)
    if not items:
        raise HTTPException(404, "情报不属于指定项目或已不可用")
    return items[0]


def _collection_run(project_id, item):
    meta = item["_meta"]
    found = core.one(
        """SELECT id, status, updated_at FROM jobs WHERE project_id=? AND
           (id=? OR (kind='source.collect' AND EXISTS(
              SELECT 1 FROM json_each(result,'$.documents') WHERE json_extract(value,'$.version_id')=?
           ))) ORDER BY (id=?) DESC, updated_at DESC LIMIT 1""",
        (project_id, meta.get("job_id"), item["version_id"], meta.get("job_id")),
    )
    if found:
        return found
    if item["kind"] == "intel":
        intel_hub.init()
        return core.one(
            """SELECT id, status, updated_at FROM intel_syncs WHERE json_extract(report,'$.project_id')=? AND
               (id=? OR EXISTS(SELECT 1 FROM json_each(report,'$.import.document_ids') WHERE value=?))
               ORDER BY (id=?) DESC, updated_at DESC LIMIT 1""",
            (project_id, meta.get("sync_id"), item["id"], meta.get("sync_id")),
        )
    return None


@router.get("/intelligence/{ident}")
def intelligence_detail(ident: str, project_id: str):
    item = _document(project_id, ident)
    meta = item["_meta"]
    origin = None
    if meta.get("origin_project_id") and meta.get("origin_document_id"):
        origin = {"project_id": meta["origin_project_id"], "document_id": meta["origin_document_id"]}
    crawler_record = None
    if core.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='items'"):
        if meta.get("crawler_item_id") and meta.get("platform"):
            crawler_record = core.one("SELECT platform, item_id FROM items WHERE platform=? AND item_id=?",
                                      (meta["platform"], meta["crawler_item_id"]))
        if not crawler_record and item["kind"] in ("intel", "legacy_excerpt") and item["url"]:
            crawler_record = core.one("SELECT platform, item_id FROM items WHERE url=? ORDER BY last_seen DESC LIMIT 1",
                                      (item["url"],))
    content = item["_content"]
    if meta.get("reading_version") != intelligence_content.VERSION:
        content = intelligence_content.prepare(item["title"], content, platform=meta.get("platform") or "",
                                               origin_title=item["original_title"], provider=item["source"])["body"]
    return {
        **intel_hub._public(item), "content": content if item["snippet"] else "", "crawler_record": crawler_record,
        "collected_at": meta.get("acquired_at") or meta.get("original_collected_at") or "",
        "run": _collection_run(project_id, item), "origin": origin,
    }


class AddItem(BaseModel):
    source_project_id: str
    project_id: str


@router.post("/intelligence/{ident}/add")
def add_intelligence(ident: str, payload: AddItem):
    item = _document(payload.source_project_id, ident)
    if payload.project_id == payload.source_project_id:
        return {"document_id": ident, "version_id": item["version_id"], "duplicate": True}
    meta = {**item["_meta"], "imported_at": core.now(),
            "origin_project_id": payload.source_project_id, "origin_document_id": ident}
    for private_field in ("job_id", "sync_id", "acquired_at"):
        meta.pop(private_field, None)
    return core.store_document(
        payload.project_id, item["original_title"], item["_content"], item["url"] or None,
        item["kind"], meta, keep_current=True,
    )


def _report_filters(project_id, kind="", q=""):
    statement = REPORTS + " WHERE m.project_id=? AND p.is_current=1"
    params = [project_id]
    if kind:
        statement += " AND m.kind=?"
        params.append(kind)
    if q.strip():
        query = "%" + intel_hub._escape_like(q.strip()) + "%"
        statement += " AND (m.title LIKE ? ESCAPE '\\' OR p.topic LIKE ? ESCAPE '\\' OR p.summary LIKE ? ESCAPE '\\')"
        params.extend([query, query, query])
    return statement, params


@router.get("/reports")
def list_reports(project_id: str, kind: Literal["", "proposal", "intelligence"] = "",
                 q: str = Query("", max_length=200), page: int = Query(1, ge=1),
                 limit: int = Query(12, ge=1, le=50)):
    core.require_project(project_id)
    statement, params = _report_filters(project_id, kind, q)
    total = core.one("SELECT count(*) AS count FROM (" + statement + ")", params)["count"]
    items = core.rows(statement + " ORDER BY p.published_at DESC, p.manuscript_id LIMIT ? OFFSET ?",
                      (*params, limit, (page - 1) * limit))
    return {"items": items, "total": total, "page": page, "limit": limit}


def _research_pdf_attachments(project_id, manuscript_id, revision):
    """研究原文 PDF 与申报书原件直接作为附件给单文件下载，不参与交付包分组。"""
    result = []
    for row in core.rows(
        "SELECT id,name,size,metadata FROM artifacts "
        "WHERE project_id=? AND kind IN ('research_pdf','proposal_doc','proposal_pdf') "
        "ORDER BY created_at DESC,rowid DESC",
        (project_id,),
    ):
        meta = core.decode(row)["metadata"] or {}
        if meta.get("manuscript_id") != manuscript_id:
            continue
        if revision is not None and meta.get("revision") not in (None, revision):
            continue
        ext = row["name"].rsplit(".", 1)[-1].lower() if "." in row["name"] else ""
        label = {"pdf": "PDF", "docx": "Word", "doc": "Word", "md": "Markdown"}.get(ext, "文件")
        result.append({"id": row["id"], "formats": [label], "bytes": row["size"],
                       "download_url": "/api/v1/artifacts/%s/download" % row["id"],
                       "files": [{"name": row["name"]}]})
    return result

@router.get("/reports/{ident}")
def report_detail(ident: str, project_id: str, revision: int | None = Query(None, ge=1)):
    editions = core.rows(
        REPORTS +
        """ WHERE m.project_id=? AND m.id=? AND EXISTS(
                SELECT 1 FROM portal_report_editions WHERE manuscript_id=m.id AND is_current=1)
            ORDER BY p.is_current DESC, p.revision DESC""",
        (project_id, ident),
    )
    report = next((r for r in editions if revision is None or r["revision"] == revision), None)
    if not report:
        raise HTTPException(404, "研报未上架或该版本不可用")
    version = core.decode(core.one(
        "SELECT content, metadata FROM manuscript_versions WHERE manuscript_id=? AND revision=?",
        (ident, report["revision"]),
    ))
    evidence_ids = list(dict.fromkeys(version["metadata"].get("evidence_ids") or []))
    evidence = []
    if evidence_ids:
        placeholders = ",".join("?" for _ in evidence_ids)
        by_id = {row["id"]: row for row in core.rows(
            """SELECT e.id, e.quote, e.note, d.id AS document_id, d.title, e.version_id, d.url
               FROM evidence e JOIN document_versions v ON e.version_id=v.id
               JOIN documents d ON v.document_id=d.id WHERE e.project_id=? AND e.id IN ("""
            + placeholders + ")", (project_id, *evidence_ids),
        )}
        evidence = [by_id[eid] for eid in evidence_ids if eid in by_id]
        for entry in evidence:
            entry["url"] = intel_hub._web_url(entry["url"])
    attachments = [
        deliveries.public(group, project_id) for group in deliveries.collect(project_id)
        if group.get("manuscript_id") == ident and group["revision"] == report["revision"]
        and not group["candidate"]
    ]
    attachments += _research_pdf_attachments(project_id, ident, report["revision"])
    return {**report, "content": version["content"], "evidence": evidence,
            "editions": [{"revision": r["revision"], "published_at": r["published_at"]} for r in editions],
            "attachments": attachments}


def _manuscript(ident, project_id):
    manuscript = core.one("SELECT id, title, kind FROM manuscripts WHERE id=? AND project_id=?", (ident, project_id))
    if not manuscript or manuscript["kind"] not in REPORT_KINDS:
        raise HTTPException(404, "可上架的稿件不存在")
    return manuscript


MODALITY_LABELS = {"optical": "可见光", "ir": "红外", "radar": "雷达",
                   "lidar": "激光雷达", "sar": "SAR"}
PREVIEW_DIRS = (("合成预览", "images/preview"), ("可见光", "images/optical"),
                ("红外", "images/ir_lwir"), ("雷达", "images/radar"))
TRACK_SPECS = (
    ("preview", "三联合成", "images/preview", ""),
    ("optical", "可见光", "images/optical", "labels/optical"),
    ("ir_mwir", "红外 · 中波", "images/ir_mwir", "labels/ir_mwir"),
    ("ir_lwir", "红外 · 长波", "images/ir_lwir", "labels/ir_lwir"),
    ("radar", "雷达 · 距离-多普勒", "images/radar", "labels/radar"),
    ("radar_ra", "雷达 · 距离-角度", "images/radar_ra", ""),
)
WEATHER_LABELS = {"clear": "晴", "cloudy": "多云", "rain": "雨", "fog": "雾"}


@lru_cache(maxsize=8)
def _scene_titles(project_id, runtime):
    """Preset scene display names, taken from the studio catalogue."""
    try:
        from . import simulation_studio
        module = simulation_studio.studio(project_id, runtime)
        return {row["key"]: row.get("title") or row["key"] for row in module._scenes()}
    except Exception:
        return {}


def _scene_label(project_id, scene):
    stem = str(scene or "").rsplit(".", 1)[0]
    if not stem:
        return ""
    return _scene_titles(project_id, str(core.RUNTIME)).get(stem, stem)


def _dataset_previews(project_id, job_id, output, frames):
    """Middle-frame stills for a dataset, served through the simulation image route."""
    root = Path(str(output or ""))
    if not root.is_absolute() or not root.is_dir() or not root.is_relative_to(core.FILES):
        return []
    index = max(0, int(frames or 1) // 2)
    previews = []
    for label, folder in PREVIEW_DIRS:
        directory = root / folder
        if not directory.is_dir():
            continue
        candidate = directory / ("%06d.png" % index)
        if not candidate.is_file():
            stills = sorted(path for path in directory.glob("*.png") if path.is_file())
            if not stills:
                continue
            candidate = stills[0]
        previews.append({
            "label": label,
            "url": "/api/v1/simulation-native/%s/img/%s/%s" % (
                quote(project_id), quote(job_id), candidate.relative_to(root).as_posix()),
        })
    return previews


@router.get("/datasets")
def list_datasets(project_id: str, limit: int = Query(6, ge=1, le=24)):
    """Simulation datasets shown on the portal home page."""
    core.require_project(project_id)
    items = []
    for row in core.rows(
        "SELECT * FROM datasets WHERE project_id=? ORDER BY created_at DESC, rowid DESC",
        (project_id,),
    ):
        dataset = core.decode(row)
        meta = dataset["metadata"] or {}
        if meta.get("preview"):
            continue
        frames = int(meta.get("frames") or 0)
        bundle = core.one(
            "SELECT id FROM artifacts WHERE job_id=? AND kind='dataset_bundle' ORDER BY rowid DESC",
            (dataset["job_id"],),
        )
        previews = _dataset_previews(project_id, dataset["job_id"], meta.get("output_path"), frames)
        quality = meta.get("quality") or {}
        items.append({
            "id": dataset["id"],
            "job_id": dataset["job_id"],
            "name": dataset["name"],
            "scene": meta.get("scene") or "",
            "scene_label": _scene_label(project_id, meta.get("scene")),
            "frames": frames,
            "modalities": [{"key": key, "label": MODALITY_LABELS.get(key, key)}
                           for key in meta.get("modalities") or []],
            "status": dataset["status"],
            "seed": meta.get("seed"),
            "bytes": int(meta.get("bytes") or 0),
            "file_count": int(meta.get("file_count") or 0),
            "quality_passed": bool(quality.get("passed")),
            "previews": previews,
            "download_url": "/api/v1/artifacts/%s/download" % bundle["id"] if bundle else "",
            "created_at": dataset["created_at"],
        })
        if len(items) >= limit:
            break
    return {"items": items, "limit": limit}


def _dataset_root(output):
    root = Path(str(output or ""))
    if not root.is_absolute() or not root.is_dir() or not root.is_relative_to(core.FILES):
        raise HTTPException(404, "数据集文件已不可用")
    return root


def _frame_index(directory, suffix=".png"):
    if not directory.is_dir():
        return []
    return sorted(int(path.stem) for path in directory.iterdir()
                  if path.is_file() and path.suffix.lower() == suffix and path.stem.isdigit())


def _label(root, folder, index):
    if not folder:
        return {}
    try:
        return json.loads((root / folder / ("%06d.json" % index)).read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _tracks(root):
    tracks = []
    for key, label, images, labels in TRACK_SPECS:
        frames = _frame_index(root / images)
        if not frames:
            continue
        boxes = []
        for index in frames:
            data = _label(root, labels, index)
            entries = data.get("boxes") or data.get("boxes_rd") or {}
            boxes.append(len(entries) if isinstance(entries, dict) else len(entries or []))
        tracks.append({"key": key, "label": label, "dir": images,
                       "frames": frames, "boxes": boxes, "count": len(frames)})
    return tracks


def _frame_facts(root, frames):
    facts = []
    for index in range(frames):
        ir = _label(root, "labels/ir_lwir", index) or _label(root, "labels/ir_mwir", index)
        radar = _label(root, "labels/radar", index)
        target = (radar.get("targets") or [{}])[0] if radar else {}
        facts.append({
            "frame": index,
            "range_m": ir.get("range_m"),
            "target_px": ir.get("target_px"),
            "points": radar.get("num_points"),
            "clutter": radar.get("clutter_count"),
            "snr_db": target.get("snr_db"),
            "detected": target.get("detected"),
        })
    return facts


@router.get("/datasets/{ident}")
def dataset_detail(ident: str, project_id: str):
    """One simulation dataset, ready to browse inside the portal."""
    core.require_project(project_id)
    row = core.one("SELECT * FROM datasets WHERE id=? AND project_id=?", (ident, project_id))
    if not row:
        raise HTTPException(404, "数据集不属于指定项目")
    dataset = core.decode(row)
    meta = dataset["metadata"] or {}
    if meta.get("preview"):
        raise HTTPException(404, "预览任务没有可浏览的数据集")
    root = _dataset_root(meta.get("output_path"))
    products_meta = {}
    try:
        products_meta = json.loads((root / "meta.json").read_text("utf-8"))
    except (OSError, ValueError):
        pass
    weather = (products_meta.get("weather") or [{}])[0]
    config_path = root.parent / "config.resolved.json"
    interference = {"enabled": False, "label": "无干扰"}
    sensors = {}
    frames = {"n": int(meta.get("frames") or 0), "dt": 0.05}
    try:
        config = json.loads(config_path.read_text("utf-8"))
        raw = config.get("interference") or {}
        interference = {"enabled": bool(raw.get("enabled")), "label": "有干扰" if raw.get("enabled") else "无干扰",
                        "events": len(raw.get("events") or [])}
        sensors = {
            "radar_band": ((config.get("sensors") or {}).get("radar") or {}).get("band"),
            "ir_bands": (config.get("ir") or {}).get("bands") or [],
            "optical": {key: (config.get("sensors") or {}).get("optical", {}).get(key)
                        for key in ("fov_deg", "width", "height")},
        }
        frames = config.get("frames") or frames
    except (OSError, ValueError):
        pass
    bundle = core.one(
        "SELECT id FROM artifacts WHERE job_id=? AND kind='dataset_bundle' ORDER BY rowid DESC",
        (dataset["job_id"],),
    )
    tracks = _tracks(root)
    frames_total = int(meta.get("frames") or 0) or max((track["count"] for track in tracks), default=0)
    quality = meta.get("quality") or {}
    return {
        "id": dataset["id"],
        "job_id": dataset["job_id"],
        "name": dataset["name"],
        "scene": meta.get("scene") or "",
        "scene_label": _scene_label(project_id, meta.get("scene")),
        "status": dataset["status"],
        "created_at": dataset["created_at"],
        "frames": frames_total,
        "dt": frames.get("dt"),
        "fps": round(1 / frames["dt"], 2) if frames.get("dt") else None,
        "seed": meta.get("seed"),
        "bytes": int(meta.get("bytes") or 0),
        "file_count": int(meta.get("file_count") or 0),
        "quality_passed": bool(quality.get("passed")),
        "quality": {"passed": bool(quality.get("passed")),
                    "image_counts": quality.get("image_counts") or {},
                    "labelled_frames": quality.get("labelled_frames") or {}},
        "weather": {"name": weather.get("name") or "",
                    "label": WEATHER_LABELS.get(weather.get("name") or "", weather.get("name") or ""),
                    "cloud_cover": weather.get("cloud_cover"),
                    "visibility_m": weather.get("visibility_m"),
                    "rain_mmh": weather.get("rain_mmh"),
                    "sun_elev_deg": weather.get("sun_elev_deg")},
        "interference": interference,
        "sensors": sensors,
        "tracks": tracks,
        "frame_facts": _frame_facts(root, frames_total),
        "download_url": "/api/v1/artifacts/%s/download" % bundle["id"] if bundle else "",
    }


@router.get("/publications/{ident}")
def publication(ident: str, project_id: str):
    _manuscript(ident, project_id)
    return {"current": core.one(
        """SELECT revision, topic, summary, published_at FROM portal_report_editions
           WHERE manuscript_id=? AND is_current=1""", (ident,),
    )}


class PublishReport(BaseModel):
    project_id: str
    revision: int = Field(ge=1)
    topic: str = Field(default="", max_length=80)
    summary: str = Field(default="", max_length=500)


@router.put("/publications/{ident}")
def publish_report(ident: str, payload: PublishReport):
    _manuscript(ident, payload.project_id)
    with core.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        version = connection.execute(
            "SELECT content FROM manuscript_versions WHERE manuscript_id=? AND revision=?",
            (ident, payload.revision),
        ).fetchone()
        if not version:
            raise HTTPException(404, "该稿件版本不存在")
        paragraphs = [line.strip() for line in version["content"].splitlines()
                      if line.strip() and not line.lstrip().startswith(("#", ":::"))]
        if not paragraphs:
            raise ValueError("请补充正文并保存后再上架")
        summary = payload.summary.strip() or " ".join(paragraphs)[:260]
        connection.execute("UPDATE portal_report_editions SET is_current=0 WHERE manuscript_id=? AND is_current=1", (ident,))
        connection.execute(
            """INSERT INTO portal_report_editions VALUES(?,?,?,?,?,1)
               ON CONFLICT(manuscript_id, revision) DO UPDATE SET
               topic=excluded.topic, summary=excluded.summary, published_at=excluded.published_at, is_current=1""",
            (ident, payload.revision, payload.topic.strip(), summary, core.now()),
        )
    return publication(ident, payload.project_id)


@router.delete("/publications/{ident}")
def unpublish_report(ident: str, project_id: str):
    _manuscript(ident, project_id)
    core.execute("UPDATE portal_report_editions SET is_current=0 WHERE manuscript_id=? AND is_current=1", (ident,))
    return {"current": None}
