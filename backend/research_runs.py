"""Project-scoped workflow topology and measured task events."""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException

from . import core

router = APIRouter(prefix="/api/v1/research-runs", tags=["运行监控"])
WRITING = {"writing.autopilot", "writing.workflow"}
COLLECTION = {"source.collect", "collect", "legacy.import", "intel.sync"}
TRACKED = (*sorted(WRITING | (COLLECTION - {"intel.sync"})), "simulate", "export")
SOURCE_NAMES = {"dsh": "DSH API 检索", "crawler": "爬虫资料", "knowledge": "本地知识库"}
MODALITIES = {"optical": "RGB", "sar": "SAR", "lidar": "LiDAR", "ir": "红外", "radar": "雷达"}
JOB_JOIN = """
    SELECT j.*, m.kind AS manuscript_kind, m.title AS manuscript_title, s.name AS source_name
    FROM jobs j
    LEFT JOIN manuscripts m ON m.id=json_extract(j.payload,'$.manuscript_id') AND m.project_id=j.project_id
    LEFT JOIN sources s ON s.id=json_extract(j.payload,'$.source_id') AND s.project_id=j.project_id
"""


def init():
    with core.connect() as connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS research_events(
              seq INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL,
              attempt INTEGER NOT NULL, node TEXT NOT NULL, state TEXT NOT NULL,
              message TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ix_research_run ON research_events(run_id, attempt, seq);
        """)


def record(run, node, state, message, **data):
    values = (run["id"], run["attempt"], node, state, core.redact(message)[:400], core.dump(data), core.now())
    with core.connect() as connection:
        statement = "INSERT INTO research_events(run_id,attempt,node,state,message,data,created_at) SELECT ?,?,?,?,?,?,?"
        if run.get("kind") == "intel.sync":
            connection.execute(statement, values)
        else:
            connection.execute(
                statement + " WHERE EXISTS (SELECT 1 FROM jobs WHERE id=? AND attempt=? AND status='RUNNING')",
                (*values, run["id"], run["attempt"]),
            )


def layer(title, *nodes):
    return {"title": title, "nodes": [{"id": key, "label": name, "parents": parents} for key, name, parents in nodes]}


def topology(kind, payload):
    if kind in WRITING:
        final = ("export", "交付包", ["review"]) if kind == "writing.autopilot" else ("save", "保存阶段产物", ["review"])
        return [
            layer("信息源", *((key, name, []) for key, name in SOURCE_NAMES.items())),
            layer("证据抽取", ("extract", "筛选与原文定位", list(SOURCE_NAMES))),
            layer("编制", ("outline", "材料与结构", ["extract"]), ("write", "分章撰写", ["outline"])),
            layer("复核", ("review", "合稿、自检与图式", ["write"])),
            layer("交付", final),
        ]
    if kind == "export":
        return [
            layer("准备", ("extract", "冻结稿件版本", [])),
            layer("生成", ("write", "文档渲染", ["extract"])),
            layer("复核", ("review", "版式检查", ["write"])),
            layer("交付", ("export", "文书交付包", ["review"])),
        ]
    if kind == "simulate":
        modalities = [value for value in payload.get("modalities", []) if value in MODALITIES]
        return [
            layer("配置", ("setup", "场景与传感器", [])),
            layer("预检", ("preflight", "场景校验", ["setup"])),
            layer("多模态生成", *((name, MODALITIES[name], ["preflight"]) for name in modalities)),
            layer("样本检查", ("quality", "文件、标注与帧校验", modalities)),
            layer("交付", ("export", "数据集 ZIP", ["quality"])),
        ]
    branches = [("classify", "分类标签", ["extract"])]
    if kind == "intel.sync":
        branches.append(("cluster", "事件聚合", ["extract"]))
    return [
        layer("信源", ("source", "公开信源", [])),
        layer("采集", ("fetch", "获取条目与正文", ["source"])),
        layer("整理", ("extract", "解析与去重", ["fetch"])),
        layer("归类", *branches),
        layer("入库", ("store", "项目资料与情报流", [branch[0] for branch in branches])),
    ]


def writing_group(stage):
    if stage in {"intake", "outline", "points", "prior_art", "strategy"}:
        return "outline"
    if stage in {"review", "assemble", "delivery"}:
        return "review"
    return "write"


def writing_complete(job, stages, index, reused=False, **data):
    stage = stages[index]
    group = writing_group(stage["id"])
    upcoming = stages[index + 1:]
    state = "running" if upcoming and writing_group(upcoming[0]["id"]) == group else "done"
    verb = "已复用" if reused else "已完成"
    record(job, group, state, f"{verb} · {stage['title']}", metrics={"stages_done": index + 1, **data})


def _kind(row, payload):
    if row["kind"] in WRITING or row["kind"] == "export":
        kind = payload.get("kind")
        if kind:
            return kind
        return row.get("manuscript_kind") or "paper"
    return "simulation" if row["kind"] == "simulate" else "intel"


def _summary(row, payload):
    title = payload.get("name") or payload.get("title") or payload.get("scene")
    title = row.get("manuscript_title") or row.get("source_name") or title
    return {
        "id": row["id"], "kind": _kind(row, payload), "task_kind": row["kind"],
        "title": title or ("情报采集与归类" if row["kind"] == "intel.sync" else "资料采集"),
        "status": row["status"], "attempt": row["attempt"],
        "manuscript_id": payload.get("manuscript_id"), "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _syncs(project_id, ident=None):
    from . import intel_hub
    intel_hub.init()
    args = [project_id]
    clause = ""
    if ident:
        clause = " AND id=?"
        args.append(ident)
    return core.rows(
        "SELECT *, 'intel.sync' AS kind, 1 AS attempt FROM intel_syncs "
        "WHERE json_extract(report, '$.project_id')=?" + clause +
        " ORDER BY created_at DESC, rowid DESC LIMIT 30", args,
    )


@router.get("")
def list_runs(project_id: str):
    core.require_project(project_id)
    placeholders = ",".join("?" for _ in TRACKED)
    jobs = core.rows(
        JOB_JOIN + f" WHERE j.project_id=? AND j.kind IN ({placeholders}) "
        "ORDER BY j.created_at DESC, j.rowid DESC LIMIT 150", (project_id, *TRACKED),
    )
    runs = [_summary(row, json.loads(row["payload"])) for row in jobs]
    runs += [_summary({**row, "project_id": project_id}, {}) for row in _syncs(project_id)]
    return sorted(runs, key=lambda row: row["created_at"], reverse=True)


@router.get("/{ident}")
def run_detail(ident: str, project_id: str):
    core.require_project(project_id)
    row = core.one(JOB_JOIN + " WHERE j.id=? AND j.project_id=?", (ident, project_id))
    if row and row["kind"] in TRACKED:
        payload = json.loads(row["payload"])
        result = json.loads(row["result"])
        error = core.redact(row["error"] or "")[:500]
        phase = row["phase"]
    else:
        rows = _syncs(project_id, ident) if ident.startswith("sync_") else []
        if not rows:
            raise HTTPException(404, "当前项目没有该运行记录")
        row = {**rows[0], "project_id": project_id}
        report = json.loads(row["report"])
        payload, result = {}, {}
        error = core.redact(report.get("error") or report.get("warning") or "")[:500]
        phase = "情报采集与归类"
    events = core.rows("""
        SELECT seq,node,state,message,data,created_at FROM research_events
        WHERE run_id=? AND attempt=? ORDER BY seq LIMIT 2500
    """, (ident, row["attempt"]))
    for event in events:
        event["data"] = json.loads(event["data"])
    return {
        **_summary(row, payload), "phase": phase, "error": error,
        "layers": topology(row["kind"], payload), "events": events,
        "frames_target": payload.get("frames"),
        "has_delivery": bool(result.get("bundle_artifact_id") or result.get("dataset_id")),
    }
