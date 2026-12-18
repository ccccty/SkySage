"""SQLite 存储层：全项目唯一的写库入口。

表：items / sellers / price_history / runs / raw_payloads。
看板只读这里；抓取只写这里；原始响应同时落盘 data/raw/{platform}/。
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator

from ..core.config import db_path, raw_dir
from ..core.types import Item, Seller, iso_now

logger = logging.getLogger("sourcing.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    item_id        TEXT NOT NULL,
    platform       TEXT NOT NULL,
    title          TEXT,
    price          REAL,
    original_price REAL,
    "desc"         TEXT,
    url            TEXT,
    seller_id      TEXT,
    prov           TEXT,
    city           TEXT,
    browse_cnt     INTEGER,
    want_cnt       INTEGER,
    gmt_create     TEXT,
    first_seen     TEXT NOT NULL,
    last_seen      TEXT NOT NULL,
    pics           TEXT,
    category_id    TEXT,
    keywords       TEXT,
    status         TEXT NOT NULL DEFAULT 'on',  -- on / off（下架）
    PRIMARY KEY (platform, item_id)
);
CREATE INDEX IF NOT EXISTS idx_items_price    ON items (platform, price);
CREATE INDEX IF NOT EXISTS idx_items_seen     ON items (platform, first_seen);
CREATE INDEX IF NOT EXISTS idx_items_prov     ON items (platform, prov);
CREATE INDEX IF NOT EXISTS idx_items_seller   ON items (platform, seller_id);

CREATE TABLE IF NOT EXISTS sellers (
    seller_id  TEXT NOT NULL,
    platform   TEXT NOT NULL,
    nickname   TEXT,
    prov       TEXT,
    city       TEXT,
    good_rate  REAL,
    sold_cnt   INTEGER,
    join_years INTEGER,
    item_count INTEGER,
    avg_price  REAL,
    url        TEXT,
    first_seen TEXT NOT NULL,
    last_seen  TEXT NOT NULL,
    PRIMARY KEY (platform, seller_id)
);
CREATE INDEX IF NOT EXISTS idx_sellers_prov ON sellers (platform, prov);

CREATE TABLE IF NOT EXISTS price_history (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    item_id  TEXT NOT NULL,
    price    REAL NOT NULL,
    ts       TEXT NOT NULL,
    flag     TEXT  -- price_drop / price_up / null（常规快照）
);
CREATE INDEX IF NOT EXISTS idx_price_history_item ON price_history (platform, item_id, id);

CREATE TABLE IF NOT EXISTS runs (
    run_id         TEXT PRIMARY KEY,
    platform       TEXT NOT NULL,
    mode           TEXT NOT NULL,
    keyword        TEXT,
    pages          INTEGER,
    status         TEXT NOT NULL,
    started_at     TEXT NOT NULL,
    finished_at    TEXT,
    items_seen     INTEGER DEFAULT 0,
    items_upserted INTEGER DEFAULT 0,
    note           TEXT,
    error          TEXT
);
CREATE INDEX IF NOT EXISTS idx_runs_started ON runs (started_at);

CREATE TABLE IF NOT EXISTS raw_payloads (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    platform     TEXT NOT NULL,
    item_id      TEXT,
    kind         TEXT NOT NULL,
    path         TEXT NOT NULL,
    bytes        INTEGER NOT NULL,
    captured_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_raw_item ON raw_payloads (platform, item_id);
"""

_lock = threading.Lock()
_initialized: set[str] = set()

ITEM_COLUMNS = (
    "item_id",
    "platform",
    "title",
    "price",
    "original_price",
    '"desc"',
    "url",
    "seller_id",
    "prov",
    "city",
    "browse_cnt",
    "want_cnt",
    "gmt_create",
    "first_seen",
    "last_seen",
    "pics",
    "category_id",
    "keywords",
    "status",
)

SELLER_COLUMNS = (
    "seller_id",
    "platform",
    "nickname",
    "prov",
    "city",
    "good_rate",
    "sold_cnt",
    "join_years",
    "item_count",
    "avg_price",
    "url",
    "first_seen",
    "last_seen",
)

SORT_SQL = {
    "price_asc": "items.price IS NULL, items.price ASC, items.item_id ASC",
    "price_desc": "items.price IS NULL, items.price DESC, items.item_id ASC",
    "newest": "items.first_seen DESC, items.gmt_create DESC, items.item_id DESC",
    "margin_desc": None,  # 需要按毛利算，走内存排序
}

# 列表/详情左连 sellers：前端「卖家」列需要昵称，不必再单独查一次接口
ITEM_SELECT = (
    "SELECT items.*, s.nickname AS seller_nickname, s.url AS seller_url "
    "FROM items LEFT JOIN sellers s "
    "ON s.platform = items.platform AND s.seller_id = items.seller_id"
)
ITEM_FROM = (
    " FROM items LEFT JOIN sellers s "
    "ON s.platform = items.platform AND s.seller_id = items.seller_id"
)

SELLER_SORT_SQL = {
    "item_count_desc": "item_count IS NULL, item_count DESC, seller_id ASC",
    "avg_price_desc": "avg_price IS NULL, avg_price DESC, seller_id ASC",
    "good_rate_desc": "good_rate IS NULL, good_rate DESC, seller_id ASC",
}


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    """打开连接（WAL、Row 工厂），并确保表结构存在。"""
    target = Path(path) if path else db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=20, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    _ensure_schema(conn, str(target))
    return conn


def _ensure_schema(conn: sqlite3.Connection, key: str) -> None:
    if key in _initialized:
        return
    with _lock:
        if key in _initialized:
            return
        conn.executescript(SCHEMA)
        _migrate(conn)
        conn.commit()
        _initialized.add(key)


def _migrate(conn: sqlite3.Connection) -> None:
    """轻量迁移：老库补列（SQLite 不支持 ADD COLUMN IF NOT EXISTS，用 PRAGMA 判断）。"""
    item_columns = {row[1] for row in conn.execute("PRAGMA table_info(items)")}
    if "status" not in item_columns:
        conn.execute("ALTER TABLE items ADD COLUMN status TEXT NOT NULL DEFAULT 'on'")
    price_columns = {row[1] for row in conn.execute("PRAGMA table_info(price_history)")}
    if "flag" not in price_columns:
        conn.execute("ALTER TABLE price_history ADD COLUMN flag TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_items_status ON items (platform, status)")


@contextmanager
def session(path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """一次事务：正常退出提交，异常回滚，最后关闭。"""
    conn = connect(path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(path: str | Path | None = None) -> Path:
    """建库建表，返回实际路径（CLI doctor / 测试用）。"""
    target = Path(path) if path else db_path()
    with session(target):
        pass
    return target


# ---------------------------------------------------------------- items / sellers
def _item_params(item: Item) -> dict[str, Any]:
    return {
        "item_id": item.item_id,
        "platform": item.platform,
        "title": item.title,
        "price": item.price,
        "original_price": item.original_price,
        "desc": item.desc,
        "url": item.url,
        "seller_id": item.seller_id,
        "prov": item.prov,
        "city": item.city,
        "browse_cnt": item.browse_cnt,
        "want_cnt": item.want_cnt,
        "gmt_create": item.gmt_create,
        "first_seen": item.first_seen or iso_now(),
        "last_seen": item.last_seen or iso_now(),
        "pics": json.dumps(item.pics or [], ensure_ascii=False),
        "category_id": item.category_id,
        "keywords": json.dumps(item.keywords or [], ensure_ascii=False),
        "status": getattr(item, "status", None) or "on",
    }


def _upsert_item(conn: sqlite3.Connection, item: Item) -> bool:
    """写入/更新一条商品；first_seen 只保留首次，last_seen 每次刷新。"""
    existed = conn.execute(
        'SELECT 1 FROM items WHERE platform = ? AND item_id = ?', (item.platform, item.item_id)
    ).fetchone()
    columns = ", ".join(ITEM_COLUMNS)
    placeholders = ", ".join(":" + c.strip('"') for c in ITEM_COLUMNS)
    # status 不在常规 upsert 里覆盖：上/下架由 scheduler 显式维护
    updates = ", ".join(
        f'{c} = excluded.{c}'
        for c in ITEM_COLUMNS
        if c.strip('"') not in ("item_id", "platform", "first_seen", "status")
    )
    conn.execute(
        f'INSERT INTO items ({columns}) VALUES ({placeholders}) '
        f'ON CONFLICT(platform, item_id) DO UPDATE SET {updates}',
        _item_params(item),
    )
    return existed is None


def upsert_item(item: Item, conn: sqlite3.Connection | None = None) -> bool:
    """单条写入商品，返回是否新增。"""
    if conn is not None:
        return _upsert_item(conn, item)
    with session() as own:
        return _upsert_item(own, item)


def upsert_items(items: Iterable[Item], conn: sqlite3.Connection | None = None) -> int:
    """批量写入，返回新增条数（更新不计）。"""
    if conn is not None:
        return sum(1 for item in items if _upsert_item(conn, item))
    with session() as own:
        return sum(1 for item in items if _upsert_item(own, item))


def _upsert_seller(conn: sqlite3.Connection, seller: Seller) -> bool:
    existed = conn.execute(
        "SELECT 1 FROM sellers WHERE platform = ? AND seller_id = ?", (seller.platform, seller.seller_id)
    ).fetchone()
    columns = ", ".join(SELLER_COLUMNS)
    placeholders = ", ".join(":" + c for c in SELLER_COLUMNS)
    updates = ", ".join(f"{c} = excluded.{c}" for c in SELLER_COLUMNS if c not in ("seller_id", "platform", "first_seen"))
    params = {
        "seller_id": seller.seller_id,
        "platform": seller.platform,
        "nickname": seller.nickname,
        "prov": seller.prov,
        "city": seller.city,
        "good_rate": seller.good_rate,
        "sold_cnt": seller.sold_cnt,
        "join_years": seller.join_years,
        "item_count": seller.item_count,
        "avg_price": seller.avg_price,
        "url": seller.url,
        "first_seen": seller.first_seen or iso_now(),
        "last_seen": seller.last_seen or iso_now(),
    }
    conn.execute(
        f"INSERT INTO sellers ({columns}) VALUES ({placeholders}) "
        f"ON CONFLICT(platform, seller_id) DO UPDATE SET {updates}",
        params,
    )
    return existed is None


def upsert_seller(seller: Seller, conn: sqlite3.Connection | None = None) -> bool:
    if conn is not None:
        return _upsert_seller(conn, seller)
    with session() as own:
        return _upsert_seller(own, seller)


def write_batch(
    items: Iterable[Item],
    sellers: Iterable[Seller] = (),
    conn: sqlite3.Connection | None = None,
    *,
    record_prices: bool = True,
) -> dict[str, int]:
    """一个事务里批量写 items + price_history + sellers（采集管道唯一入口）。

    record_prices=False：价格快照交给调用方自己写（scheduler 要带 price_drop 标记）。
    """
    counters = {"created": 0, "updated": 0, "prices": 0, "sellers": 0}

    def _work(target: sqlite3.Connection) -> dict[str, int]:
        for item in items:
            if _upsert_item(target, item):
                counters["created"] += 1
            else:
                counters["updated"] += 1
            if record_prices and item.price and _record_price(target, item.platform, item.item_id, item.price):
                counters["prices"] += 1
        for seller in sellers:
            _upsert_seller(target, seller)
            counters["sellers"] += 1
        return counters

    if conn is not None:
        return _work(conn)
    with session() as own:
        return _work(own)


def _record_price(
    conn: sqlite3.Connection,
    platform: str,
    item_id: str,
    price: float,
    ts: str | None = None,
    *,
    force: bool = False,
    flag: str | None = None,
) -> bool:
    """写价格快照。

    force=False（默认）：价格没变就不写，避免刷库；
    force=True（scheduler 定期复检用）：每轮都留一条时间序列；
    flag：price_drop / price_up，便于看板和告警直接筛。
    """
    if price is None:
        return False
    last = conn.execute(
        "SELECT price FROM price_history WHERE platform = ? AND item_id = ? ORDER BY id DESC LIMIT 1",
        (platform, item_id),
    ).fetchone()
    unchanged = last is not None and last["price"] is not None and abs(float(last["price"]) - float(price)) < 1e-9
    if unchanged and not force:
        return False
    conn.execute(
        "INSERT INTO price_history (platform, item_id, price, ts, flag) VALUES (?, ?, ?, ?, ?)",
        (platform, item_id, float(price), ts or iso_now(), flag),
    )
    return True


def record_price(
    platform: str,
    item_id: str,
    price: float,
    ts: str | None = None,
    conn: sqlite3.Connection | None = None,
    *,
    force: bool = False,
    flag: str | None = None,
) -> bool:
    """记录一次价格快照，返回是否真的写入。"""
    if conn is not None:
        return _record_price(conn, platform, item_id, price, ts, force=force, flag=flag)
    with session() as own:
        return _record_price(own, platform, item_id, price, ts, force=force, flag=flag)


def price_snapshot_count(platform: str | None = None) -> int:
    with session() as conn:
        if platform:
            row = conn.execute("SELECT COUNT(*) AS n FROM price_history WHERE platform = ?", (platform,)).fetchone()
        else:
            row = conn.execute("SELECT COUNT(*) AS n FROM price_history").fetchone()
    return int(row["n"])


def set_item_status(platform: str, item_id: str, status: str) -> bool:
    """置 on/off（下架检测用）。返回是否有行被改。"""
    with session() as conn:
        cursor = conn.execute(
            "UPDATE items SET status = ? WHERE platform = ? AND item_id = ?", (status, platform, item_id)
        )
        return cursor.rowcount > 0


def get_item_status(platform: str, item_id: str) -> str | None:
    with session() as conn:
        row = conn.execute(
            "SELECT status FROM items WHERE platform = ? AND item_id = ?", (platform, item_id)
        ).fetchone()
    return str(row["status"]) if row else None


def items_stale(platform: str = "xianyu", older_than_seconds: int = 3600, limit: int = 50) -> list[Item]:
    """last_seen 超过阈值的在售商品（scheduler 复检候选）。"""
    from datetime import datetime, timedelta

    cutoff = (datetime.now().astimezone() - timedelta(seconds=max(int(older_than_seconds), 1))).isoformat(
        timespec="seconds"
    )
    sql = (
        ITEM_SELECT
        + " WHERE items.platform = ? AND items.status = 'on' AND items.last_seen < ? "
        "ORDER BY items.last_seen ASC LIMIT ?"
    )
    with session() as conn:
        rows = conn.execute(sql, (platform, cutoff, min(max(int(limit or 50), 1), 500))).fetchall()
    return [Item.from_row(row) for row in rows]


# ---------------------------------------------------------------- 原始响应落盘
def _safe_name(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z._-]+", "-", str(value)) or "unknown"


def save_raw_payload(
    platform: str,
    item_id: str | None,
    kind: str,
    body: bytes,
    conn: sqlite3.Connection | None = None,
    captured_at: str | None = None,
) -> dict[str, Any]:
    """原始 JSON 落盘 data/raw/{platform}/{item_id}.json，并在 raw_payloads 留痕。"""
    directory = raw_dir() / _safe_name(platform)
    directory.mkdir(parents=True, exist_ok=True)
    stem = _safe_name(item_id or kind)
    filename = f"{stem}.json" if kind in ("detail", "board") else f"{stem}.{_safe_name(kind)}.json"
    path = directory / filename
    path.write_bytes(body)
    stamp = captured_at or iso_now()
    record = {"platform": platform, "item_id": item_id, "kind": kind, "path": str(path), "bytes": len(body), "captured_at": stamp}
    with session() as own:
        own.execute(
            "INSERT INTO raw_payloads (platform, item_id, kind, path, bytes, captured_at) VALUES (?, ?, ?, ?, ?, ?)",
            (platform, item_id, kind, str(path), len(body), stamp),
        )
    return record


# ---------------------------------------------------------------- 读
def get_item(platform: str, item_id: str, conn: sqlite3.Connection | None = None) -> Item | None:
    sql = ITEM_SELECT + " WHERE items.platform = ? AND items.item_id = ?"
    if conn is not None:
        row = conn.execute(sql, (platform, item_id)).fetchone()
    else:
        with session() as own:
            row = own.execute(sql, (platform, item_id)).fetchone()
    return Item.from_row(row) if row else None


def get_seller(platform: str, seller_id: str, conn: sqlite3.Connection | None = None) -> Seller | None:
    sql = "SELECT * FROM sellers WHERE platform = ? AND seller_id = ?"
    if conn is not None:
        row = conn.execute(sql, (platform, seller_id)).fetchone()
    else:
        with session() as own:
            row = own.execute(sql, (platform, seller_id)).fetchone()
    return Seller.from_row(row) if row else None


def items_by_seller(platform: str, seller_id: str, limit: int = 100, conn: sqlite3.Connection | None = None) -> list[Item]:
    sql = (
        ITEM_SELECT
        + " WHERE items.platform = ? AND items.seller_id = ? "
        "ORDER BY items.price IS NULL, items.price ASC LIMIT ?"
    )
    if conn is not None:
        rows = conn.execute(sql, (platform, seller_id, limit)).fetchall()
    else:
        with session() as own:
            rows = own.execute(sql, (platform, seller_id, limit)).fetchall()
    return [Item.from_row(row) for row in rows]


def items_missing_seller(platform: str = "xianyu", limit: int = 40) -> list[Item]:
    """待补全卖家信息的商品（seller_id 为空），按浏览数从高到低。"""
    limit = min(max(int(limit or 40), 1), 500)
    sql = (
        "SELECT * FROM items WHERE platform = ? AND (seller_id IS NULL OR seller_id = '') "
        "ORDER BY browse_cnt IS NULL, browse_cnt DESC, first_seen DESC LIMIT ?"
    )
    with session() as conn:
        rows = conn.execute(sql, (platform, limit)).fetchall()
    return [Item.from_row(row) for row in rows]


def all_items(platform: str | None = None, conn: sqlite3.Connection | None = None) -> list[Item]:
    """全量取商品（当前数据量在千级以内，聚合直接内存算）。"""
    if platform:
        sql, params = "SELECT * FROM items WHERE platform = ?", (platform,)
    else:
        sql, params = "SELECT * FROM items", ()
    if conn is not None:
        rows = conn.execute(sql, params).fetchall()
    else:
        with session() as own:
            rows = own.execute(sql, params).fetchall()
    return [Item.from_row(row) for row in rows]


def _item_filters(
    platform: str | None,
    keyword: str | None,
    prov: str | None,
    city: str | None,
    min_price: float | None,
    max_price: float | None,
    status: str | None = "on",
) -> tuple[list[str], list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if platform:
        clauses.append("items.platform = ?")
        params.append(platform)
    if status and status not in ("all", "*"):
        clauses.append("items.status = ?")
        params.append(status)
    if keyword:
        clauses.append('(items.title LIKE ? OR items."desc" LIKE ? OR items.keywords LIKE ?)')
        like = f"%{keyword}%"
        params.extend([like, like, like])
    if prov:
        clauses.append("items.prov = ?")
        params.append(prov)
    if city:
        clauses.append("items.city = ?")
        params.append(city)
    if min_price is not None:
        clauses.append("items.price >= ?")
        params.append(float(min_price))
    if max_price is not None:
        clauses.append("items.price <= ?")
        params.append(float(max_price))
    return clauses, params


def list_items(
    platform: str | None = "xianyu",
    keyword: str | None = None,
    prov: str | None = None,
    city: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    sort: str = "newest",
    page: int = 1,
    size: int = 20,
    conn: sqlite3.Connection | None = None,
    status: str | None = "on",
) -> tuple[int, list[Item]]:
    """契约 items 查询：过滤 + 排序(price_asc/price_desc/newest/margin_desc) + 分页。

    status 默认 on（只出在售）；传 all 出全部，传 off 只看已下架。
    """
    page = max(int(page or 1), 1)
    size = min(max(int(size or 20), 1), 200)
    offset = (page - 1) * size
    clauses, params = _item_filters(platform, keyword, prov, city, min_price, max_price, status)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""

    def _run(sql: str, sql_params: list[Any]) -> list[sqlite3.Row]:
        if conn is not None:
            return conn.execute(sql, sql_params).fetchall()
        with session() as own:
            return own.execute(sql, sql_params).fetchall()

    if sort == "margin_desc":
        # 毛利排序依赖 est_resale（同关键词中位价），SQL 里算不了，取过滤后的全集内存排序
        rows = _run(f"{ITEM_SELECT}{where}", params)
        items = [Item.from_row(row) for row in rows]
        from ..services.analytics import rank_items_by_margin  # 延迟导入，避免 storage <-> services 循环

        ranked = rank_items_by_margin(items)
        return len(ranked), ranked[offset : offset + size]

    order = SORT_SQL.get(sort)
    if order is None:
        raise ValueError(f"不支持的排序: {sort}")
    total_row = _run(f"SELECT COUNT(*) AS n{ITEM_FROM}{where}", params)
    total = int(total_row[0]["n"]) if total_row else 0
    rows = _run(f"{ITEM_SELECT}{where} ORDER BY {order} LIMIT ? OFFSET ?", [*params, size, offset])
    return total, [Item.from_row(row) for row in rows]


def list_sellers(
    platform: str | None = "xianyu",
    prov: str | None = None,
    sort: str = "item_count_desc",
    page: int = 1,
    size: int = 20,
    conn: sqlite3.Connection | None = None,
) -> tuple[int, list[Seller]]:
    page = max(int(page or 1), 1)
    size = min(max(int(size or 20), 1), 200)
    offset = (page - 1) * size
    clauses: list[str] = []
    params: list[Any] = []
    if platform:
        clauses.append("platform = ?")
        params.append(platform)
    if prov:
        clauses.append("prov = ?")
        params.append(prov)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    order = SELLER_SORT_SQL.get(sort)
    if order is None:
        raise ValueError(f"不支持的卖家排序: {sort}")

    def _run(sql: str, sql_params: list[Any]) -> list[sqlite3.Row]:
        if conn is not None:
            return conn.execute(sql, sql_params).fetchall()
        with session() as own:
            return own.execute(sql, sql_params).fetchall()

    total = int(_run(f"SELECT COUNT(*) AS n FROM sellers{where}", params)[0]["n"])
    rows = _run(f"SELECT * FROM sellers{where} ORDER BY {order} LIMIT ? OFFSET ?", [*params, size, offset])
    return total, [Seller.from_row(row) for row in rows]


# ---------------------------------------------------------------- 统计
def count_items(platform: str | None = None) -> int:
    with session() as conn:
        if platform:
            return int(conn.execute("SELECT COUNT(*) AS n FROM items WHERE platform = ?", (platform,)).fetchone()["n"])
        return int(conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"])


def count_sellers(platform: str | None = None) -> int:
    with session() as conn:
        if platform:
            return int(conn.execute("SELECT COUNT(*) AS n FROM sellers WHERE platform = ?", (platform,)).fetchone()["n"])
        return int(conn.execute("SELECT COUNT(*) AS n FROM sellers").fetchone()["n"])


def platform_counts() -> dict[str, dict[str, int]]:
    """doctor 用：各平台 items / sellers 行数。"""
    out: dict[str, dict[str, int]] = {}
    with session() as conn:
        for row in conn.execute("SELECT platform, COUNT(*) AS n FROM items GROUP BY platform"):
            out.setdefault(row["platform"], {"items": 0, "sellers": 0})["items"] = int(row["n"])
        for row in conn.execute("SELECT platform, COUNT(*) AS n FROM sellers GROUP BY platform"):
            out.setdefault(row["platform"], {"items": 0, "sellers": 0})["sellers"] = int(row["n"])
    return out


# ---------------------------------------------------------------- runs
def create_run(platform: str, mode: str, keyword: str | None = None, pages: int | None = None) -> str:
    run_id = uuid.uuid4().hex[:12]
    with session() as conn:
        conn.execute(
            "INSERT INTO runs (run_id, platform, mode, keyword, pages, status, started_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (run_id, platform, mode, keyword, pages, "running", iso_now()),
        )
    return run_id


def finish_run(
    run_id: str,
    status: str,
    *,
    items_seen: int = 0,
    items_upserted: int = 0,
    note: str | None = None,
    error: str | None = None,
) -> None:
    with session() as conn:
        conn.execute(
            "UPDATE runs SET status = ?, finished_at = ?, items_seen = ?, items_upserted = ?, note = ?, error = ? "
            "WHERE run_id = ?",
            (status, iso_now(), items_seen, items_upserted, note, error, run_id),
        )


def _run_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "run_id": row["run_id"],
        "platform": row["platform"],
        "mode": row["mode"],
        "keyword": row["keyword"],
        "pages": row["pages"],
        "status": row["status"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
        "items_seen": row["items_seen"],
        "items_upserted": row["items_upserted"],
        "note": row["note"],
        "error": row["error"],
    }


def get_run(run_id: str) -> dict[str, Any] | None:
    with session() as conn:
        row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    return _run_to_dict(row) if row else None


def list_runs(limit: int = 20, platform: str | None = None) -> list[dict[str, Any]]:
    limit = min(max(int(limit or 20), 1), 200)
    sql = "SELECT * FROM runs"
    params: list[Any] = []
    if platform:
        sql += " WHERE platform = ?"
        params.append(platform)
    sql += " ORDER BY started_at DESC, rowid DESC LIMIT ?"
    params.append(limit)
    with session() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_run_to_dict(row) for row in rows]


def running_runs(platform: str | None = None) -> list[dict[str, Any]]:
    """用于 429：同一平台已有采集在跑就不让并发起。"""
    sql = "SELECT * FROM runs WHERE status = 'running'"
    params: list[Any] = []
    if platform:
        sql += " AND platform = ?"
        params.append(platform)
    with session() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_run_to_dict(row) for row in rows]


# ---------------------------------------------------------------- 看板（委托 services.analytics）
def overview(platform: str = "xianyu", days: int = 7):
    """KPI 聚合；实现放 services/analytics.py，这里只是便捷入口。"""
    from ..services.analytics import overview as _overview

    return _overview(platform, days)


def opportunities(platform: str = "xianyu", limit: int = 20):
    """机会榜；实现放 services/analytics.py。"""
    from ..services.analytics import opportunities as _opportunities

    return _opportunities(platform, limit)


# ---------------------------------------------------------------- 中转站（services.hub 用）
def count_items_since(since: str, platforms: Iterable[str] | None = None) -> int:
    """first_seen 不早于 since 的条数。

    since 传带时区的 ISO 字符串即可；比较交给 SQLite 的 datetime() 归一化到 UTC，
    这样库里 +08:00 与 Z 两种写法混存时，也不会把「今日新增」算错。
    """
    sql = "SELECT COUNT(*) FROM items WHERE datetime(first_seen) >= datetime(?)"
    params: list[Any] = [since]
    if platforms:
        names = tuple(platforms)
        sql += f" AND platform IN ({','.join('?' for _ in names)})"
        params.extend(names)
    with session() as conn:
        return int(conn.execute(sql, params).fetchone()[0])


def latest_item_time(platforms: Iterable[str], field: str = "first_seen") -> str | None:
    """一组平台里最近一次入库（first_seen）或最近一次更新（last_seen），返回 UTC 归一化的 'YYYY-MM-DD HH:MM:SS'。

    默认取 first_seen：情报源里 launches 这类条目会把发射日期写进 gmt_create（未来时间），
    按它算「最近入库」会得出未来时间。热搜这类同一条目每日复采的记录，
    first_seen 不会变，要看 last_seen 才知道「最近一次真的采到了」。
    """
    column = field if field in {"first_seen", "last_seen"} else "first_seen"
    names = tuple(platforms)
    if not names:
        return None
    with session() as conn:
        row = conn.execute(
            f"SELECT MAX(datetime({column})) FROM items WHERE platform IN ({','.join('?' for _ in names)})",
            names,
        ).fetchone()
    return row[0] if row and row[0] else None
