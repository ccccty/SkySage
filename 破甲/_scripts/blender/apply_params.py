# -*- coding: utf-8 -*-
"""apply_params.py — 把部件级 / 型号级参数落库并同步前端（可重跑、幂等）

做的事：
  1) 读四个型号的 parts.json（已由 missilelib 写入 params），缺 params 时回落到 partparams.py；
  2) 建表 weapon_part_params（型号级行用 part_key='__model__'）；
  3) 写 weapon_models.params（缺列先 ALTER TABLE）——型号级参数 JSON；
  4) 同步 parts.json 到 apps/web/public/models/<code>/parts.json（dist 存在则一并同步）；
  5) 打印每型号参数条数统计 + thaad 的 seeker/motor 全字段，便于抽查。

用法: python apply_params.py
"""
import hashlib, json, os, shutil, sys

ROOT = r"D:\work\天穹谋断"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "破甲", "_scripts", "blender"))
os.environ.setdefault("TQ_RUNTIME", os.path.join(ROOT, "runtime"))
from backend import core

import partparams as PP

MODELS_DIR = os.path.join(ROOT, "破甲", "模型")
WEB_DIRS = [os.path.join(ROOT, "apps", "web", "public", "models"),
            os.path.join(ROOT, "apps", "web", "dist", "models")]
CODES = ["thaad", "tomahawk", "s400_48n6", "iskander"]
ALIAS = {"thaad": "THAAD", "tomahawk": "Tomahawk", "s400_48n6": "S-400", "iskander": "Iskander"}

DDL = """
CREATE TABLE IF NOT EXISTS weapon_part_params(
  id TEXT PRIMARY KEY, model_id TEXT NOT NULL, part_key TEXT, name TEXT NOT NULL,
  value TEXT, unit TEXT, source_type TEXT, source_ref TEXT, confidence REAL, meta TEXT);
CREATE INDEX IF NOT EXISTS ix_wpp_model ON weapon_part_params(model_id);
CREATE INDEX IF NOT EXISTS ix_wpp_part ON weapon_part_params(model_id, part_key);
"""


def rid(*parts):
    return "wpp_" + hashlib.md5("|".join(parts).encode("utf-8")).hexdigest()[:12]


def ensure_model(conn, code):
    """按 alias 找型号；Iskander 在 weapon_models 里没有行，则补一行（幂等）。"""
    alias = ALIAS[code]
    row = conn.execute("SELECT id FROM weapon_models WHERE alias=? OR name LIKE ?",
                       (alias, "%" + alias + "%")).fetchone()
    if row:
        return row["id"]
    mid = "wm_" + hashlib.md5(alias.encode("utf-8")).hexdigest()[:12]
    meta = {"kw": alias, "source": "blender_param_pack", "note": "按部件参数包补录的型号行"}
    conn.execute(
        "INSERT OR IGNORE INTO weapon_models"
        "(id,name,alias,category,country,docs_count,parts_count,meta,created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (mid, alias, alias, "战术弹道导弹", "俄罗斯", 0, 0,
         json.dumps(meta, ensure_ascii=False), core.now()))
    return mid


def load_parts(code):
    p = os.path.join(MODELS_DIR, code, "parts.json")
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        data = data.get("parts") or []
    # 以数据层为准回写（幂等：重跑后 parts.json 与 partparams.py 永远一致）
    changed = False
    for item in data:
        rows = PP.part_params(code, item["key"])
        if item.get("params") != rows:
            item["params"] = rows
            changed = True
    if changed:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    return data, p


def main():
    with core.connect() as conn:
        conn.executescript(DDL)
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(weapon_models)")]
        if "params" not in cols:
            conn.execute("ALTER TABLE weapon_models ADD COLUMN params TEXT")

    stats = []
    for code in CODES:
        parts, path = load_parts(code)
        mparams = PP.model_params(code)
        with core.connect() as conn:
            mid = ensure_model(conn, code)
            conn.execute("DELETE FROM weapon_part_params WHERE model_id=?", (mid,))
            n_model = 0
            for p in mparams:
                conn.execute(
                    "INSERT OR REPLACE INTO weapon_part_params VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (rid(mid, "__model__", p["key"]), mid, "__model__", p["name"],
                     str(p["value"]), p.get("unit", ""), p.get("source_type", ""),
                     p.get("source_ref", ""), float(p.get("confidence") or 0.0),
                     json.dumps(p.get("meta") or {}, ensure_ascii=False)))
                n_model += 1
            per_part = []
            for item in parts:
                rows = item.get("params") or []
                for p in rows:
                    conn.execute(
                        "INSERT OR REPLACE INTO weapon_part_params VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (rid(mid, item["key"], p["key"]), mid, item["key"], p["name"],
                         str(p["value"]), p.get("unit", ""), p.get("source_type", ""),
                         p.get("source_ref", ""), float(p.get("confidence") or 0.0),
                         json.dumps(p.get("meta") or {}, ensure_ascii=False)))
                per_part.append((item["key"], len(rows)))
            conn.execute("UPDATE weapon_models SET params=?, parts_count=? WHERE id=?",
                         (json.dumps(mparams, ensure_ascii=False), len(parts), mid))
        # 同步同目录的 model.json / anno.json（卡片短写法随参数库更新，不动 GLB）
        mj = os.path.join(MODELS_DIR, code, "model.json")
        if os.path.exists(mj):
            with open(mj, encoding="utf-8") as fh:
                m = json.load(fh)
            m["params"] = mparams
            with open(mj, "w", encoding="utf-8") as fh:
                json.dump(m, fh, ensure_ascii=False, indent=2)
        aj = os.path.join(MODELS_DIR, code, "anno.json")
        if os.path.exists(aj):
            with open(aj, encoding="utf-8") as fh:
                a = json.load(fh)
            a["spec_card"] = [{"name": r["name"], "text": r["card_text"]}
                              for r in PP.spec_rows(code, 6)]
            with open(aj, "w", encoding="utf-8") as fh:
                json.dump(a, fh, ensure_ascii=False, indent=2)
        # 同步前端
        synced = []
        for wd in WEB_DIRS:
            tgt_dir = os.path.join(wd, code)
            if not os.path.isdir(tgt_dir):
                continue
            shutil.copyfile(path, os.path.join(tgt_dir, "parts.json"))
            synced.append(tgt_dir)
        stats.append({"code": code, "model_id": mid, "model_params": n_model,
                      "parts": per_part, "part_total": sum(n for _, n in per_part),
                      "synced": synced})

    # ---------------- 报告
    print("=" * 78)
    print("weapon_part_params 落库结果")
    print("=" * 78)
    print("%-11s %-18s %6s %6s %6s %s" % ("code", "model_id", "model", "part", "total", "parts(每部件条数)"))
    for s in stats:
        detail = " ".join("%s=%d" % (k, n) for k, n in s["parts"])
        print("%-11s %-18s %6d %6d %6d %s" % (s["code"], s["model_id"], s["model_params"],
                                              s["part_total"], s["model_params"] + s["part_total"], detail))
    with core.connect() as conn:
        tot = conn.execute("SELECT COUNT(*) c FROM weapon_part_params").fetchone()["c"]
        print("\nweapon_part_params 总行数：%d" % tot)

    # thaad seeker / motor 全字段抽查
    print("\n" + "=" * 78)
    print("抽查：thaad / seeker + motor 全字段（DB 原始行）")
    print("=" * 78)
    with core.connect() as conn:
        mid = [s for s in stats if s["code"] == "thaad"][0]["model_id"]
        for pk in ("seeker", "motor"):
            print("\n-- part_key=%s --" % pk)
            for r in conn.execute("SELECT * FROM weapon_part_params WHERE model_id=? AND part_key=? ORDER BY rowid",
                                  (mid, pk)):
                print("  " + json.dumps(dict(r), ensure_ascii=False))
    print("\n" + "=" * 78)
    print("留空字段（公开资料无法确认，未写入 DB / parts.json）")
    print("=" * 78)
    for code in CODES:
        for pk, field, why in PP.NULL_FIELDS.get(code, []):
            print("  %-10s %-18s %-14s %s" % (code, pk, field, why))
    print("\n完成。")


if __name__ == "__main__":
    main()
