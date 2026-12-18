import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.environ.get("SOURCING_DB") or (ROOT / "data" / "sourcing.db"))
c = sqlite3.connect(str(DB))
for name, sql in [
    ("xianyu", "select count(*) from items where platform='xianyu'"),
    ("all_items", "select count(*) from items"),
    ("sellers", "select count(*) from sellers"),
    ("price_history", "select count(*) from price_history"),
    ("runs", "select count(*) from runs"),
]:
    print(name, c.execute(sql).fetchone()[0])
