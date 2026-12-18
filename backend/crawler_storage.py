"""Move the managed crawler's SQLite tables into the platform database."""
from contextlib import closing
from pathlib import Path
import sqlite3

from engines.sourcing.sourcing.services import speech, translate
from engines.sourcing.sourcing.storage import db as sourcing_db

TABLES = ("items", "sellers", "price_history", "runs", "raw_payloads", "translations", "transcriptions")
MIGRATION = "legacy-sourcing-db-v1"


def _quote(identifier):
    return '"' + identifier.replace('"', '""') + '"'


def _copy_table(connection, table):
    identifier = _quote(table)
    current = {row[1] for row in connection.execute(f"PRAGMA main.table_info({identifier})")}
    columns = [row[1] for row in connection.execute(f"PRAGMA previous.table_info({identifier})") if row[1] in current]
    if not columns:
        return
    names = ", ".join(_quote(column) for column in columns)
    connection.execute(f"INSERT INTO main.{identifier} ({names}) SELECT {names} FROM previous.{identifier}")


def migrate(target: Path, legacy: Path):
    """Copy a stable snapshot once, before starting the first shared-database worker."""
    target = target.resolve()
    legacy = legacy.resolve()
    sourcing_db.init_db(target)
    with closing(sqlite3.connect(target, timeout=30, uri=True)) as connection, connection:
        connection.executescript(speech._SCHEMA + translate._SCHEMA + """
            CREATE TABLE IF NOT EXISTS crawler_migrations (id TEXT PRIMARY KEY, applied_at TEXT NOT NULL);
        """)
        if connection.execute("SELECT 1 FROM crawler_migrations WHERE id=?", (MIGRATION,)).fetchone():
            return
        copy_legacy = target != legacy and legacy.is_file()
        if copy_legacy:
            connection.execute("ATTACH DATABASE ? AS previous", (legacy.as_uri() + "?mode=ro",))
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute("SELECT 1 FROM crawler_migrations WHERE id=?", (MIGRATION,)).fetchone():
            return
        if copy_legacy:
            for table in TABLES:
                _copy_table(connection, table)
        connection.execute("INSERT INTO crawler_migrations VALUES (?, datetime('now'))", (MIGRATION,))

