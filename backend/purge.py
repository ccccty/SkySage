"""删除任务与交付包：级联清理数据库记录与磁盘文件。

边界：
- 只删除当前项目内的对象；排队/运行/等待中的任务不允许删除，需先取消。
- 只删除 runtime 目录内的文件，越界路径一律跳过并计数上报。
- 任务删除会连带删除它产出的文件、数据集、日志与工作流留痕；
  交付包删除只删除该包对应的 bundle 文件，保留任务记录。
"""
from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import HTTPException

from . import core

ACTIVE = {"QUEUED", "RUNNING", "WAITING_INPUT", "CANCEL_REQUESTED"}
DEPENDENT_TABLES = ("workflow_outputs", "autopilot_runs")


def _table_columns(connection, table: str) -> set[str]:
    try:
        return {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
    except Exception:  # noqa: BLE001 - 表不存在时视为空
        return set()


def artifact_path(row) -> Path | None:
    """artifact 行对应的磁盘文件；必须落在 runtime 内。"""
    try:
        path = Path(row["path"]).resolve()
    except (OSError, KeyError, TypeError):
        return None
    try:
        if not path.is_relative_to(core.RUNTIME):
            return None
    except (OSError, ValueError):
        return None
    return path


def drop_paths(paths) -> tuple[int, list[str]]:
    """删除文件或目录，返回 (成功的条数, 失败明细)。"""
    removed = 0
    failed: list[str] = []
    for path in paths:
        if path is None:
            continue
        try:
            if path.is_dir():
                shutil.rmtree(path)
                removed += 1
            elif path.is_file():
                path.unlink()
                removed += 1
        except OSError as exc:
            failed.append(f"{path.name}: {exc.strerror or exc}")
    return removed, failed


def delete_job(project_id: str, ident: str) -> dict:
    """删除一个任务及其产出；活动任务拒绝。"""
    job = core.one("SELECT * FROM jobs WHERE id=? AND project_id=?", (ident, project_id))
    if not job:
        raise HTTPException(404, "任务不存在")
    if job["status"] in ACTIVE:
        raise HTTPException(409, "任务仍在进行或等待配置，请先取消后再删除")

    artifacts = core.rows("SELECT * FROM artifacts WHERE job_id=? AND project_id=?", (ident, project_id))
    datasets = core.rows("SELECT * FROM datasets WHERE job_id=? AND project_id=?", (ident, project_id))

    with core.connect() as connection:
        connection.execute("DELETE FROM job_logs WHERE job_id=?", (ident,))
        for table in DEPENDENT_TABLES:
            columns = _table_columns(connection, table)
            if columns and "job_id" in columns:
                connection.execute(f"DELETE FROM {table} WHERE job_id=?", (ident,))
        connection.execute("DELETE FROM artifacts WHERE job_id=? AND project_id=?", (ident, project_id))
        connection.execute("DELETE FROM datasets WHERE job_id=? AND project_id=?", (ident, project_id))
        connection.execute("DELETE FROM jobs WHERE id=? AND project_id=?", (ident, project_id))

    paths = [artifact_path(row) for row in artifacts]
    paths.append(core.FILES / ident)  # 仿真等大文件产物按 job 目录存放
    removed, failed = drop_paths(paths)
    return {
        "deleted": True,
        "id": ident,
        "artifacts": len(artifacts),
        "datasets": len(datasets),
        "files": removed,
        "failed": failed,
    }


def delete_delivery(project_id: str, ident: str) -> dict:
    """删除一个交付包对应的 bundle 文件；任务记录保留。"""
    from . import deliveries  # 延迟导入，避免与 deliveries 互相 import 成环

    group = next((g for g in deliveries.collect(project_id) if g["id"] == ident), None)
    if group is None:
        raise HTTPException(404, "交付包不存在或已被删除")

    job_id = group.get("job_id")
    rows = core.rows(
        "SELECT * FROM artifacts WHERE job_id=? AND project_id=? AND kind IN ('bundle','dataset_bundle')",
        (job_id, project_id),
    )
    if not rows:
        raise HTTPException(409, "交付包文件已不存在，可直接刷新列表")

    datasets = []
    if group.get("kind") == "dataset":
        datasets = core.rows("SELECT * FROM datasets WHERE job_id=? AND project_id=?", (job_id, project_id))

    with core.connect() as connection:
        connection.execute(
            "DELETE FROM artifacts WHERE job_id=? AND project_id=? AND kind IN ('bundle','dataset_bundle')",
            (job_id, project_id),
        )
        if group.get("kind") == "dataset":
            connection.execute("DELETE FROM datasets WHERE job_id=? AND project_id=?", (job_id, project_id))

    paths = [artifact_path(row) for row in rows]
    paths.append(core.RUNTIME / "deliveries" / ident)  # 打包缓存目录
    removed, failed = drop_paths(paths)
    return {
        "deleted": True,
        "id": ident,
        "title": group.get("title", ""),
        "artifacts": len(rows),
        "datasets": len(datasets),
        "files": removed,
        "failed": failed,
    }
