# -*- coding: utf-8 -*-
r"""天穹谋断 · 武器型号库采集器（Wikipedia 为主，CSIS / GlobalSecurity 提级）

用法：
  python catalog.py fetch [--level missile|aircraft|ship|tank]
  python catalog.py load  [--level ...] [--dry-run]
  python catalog.py report

特性：
  * 全量走代理 http://127.0.0.1:7897
  * 请求间隔 >= 1.2s，429/失败重试 3 次（退避 + Retry-After）
  * 分类递归下钻（顶层分类多为 by-country 子分类）
  * 页面响应缓存到 破甲\_data\catalog_cache，重跑/断点续跑不重复请求
  * 按 name 幂等入库；已存在记录只补空白字段
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

import httpx

try:
    import opencc
    _T2S = opencc.OpenCC("t2s")
except Exception:  # noqa: BLE001
    _T2S = None


def t2s(text: str) -> str:
    if not text:
        return text
    return _T2S.convert(text) if _T2S else text


ROOT = Path(r"D:\work\天穹谋断")
CACHE = ROOT / "破甲" / "_data" / "catalog_cache"
DB_PATH = ROOT / "runtime" / "platform.sqlite3"
PROXY = "http://127.0.0.1:7897"
UA = "TianqiongCatalogBot/1.0 (defense-research platform; contact ops@example.mil)"
EN_API = "https://en.wikipedia.org/w/api.php"
ZH_API = "https://zh.wikipedia.org/w/api.php"
MIN_INTERVAL = 1.2

CACHE.mkdir(parents=True, exist_ok=True)

_client = httpx.Client(proxy=PROXY, timeout=45.0, follow_redirects=True,
                       headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
_last_call = [0.0]
STATS = {"requests": 0, "cache_hits": 0, "retries": 0, "errors": 0, "http429": 0}


def _pace():
    gap = time.time() - _last_call[0]
    if gap < MIN_INTERVAL:
        time.sleep(MIN_INTERVAL - gap)
    _last_call[0] = time.time()


def _slug(text: str, n: int = 16) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()[:n]


def cached_json(key: str, url: str, params=None) -> dict:
    path = CACHE / (key + ".json")
    if path.exists() and path.stat().st_size > 2:
        STATS["cache_hits"] += 1
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            path.unlink(missing_ok=True)
    last = None
    for attempt in range(4):
        try:
            _pace()
            STATS["requests"] += 1
            r = _client.get(url, params=params)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, dict) and data.get("error"):
                    raise RuntimeError("api:" + str(data["error"].get("code")))
                path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                return data
            if r.status_code == 429:
                STATS["http429"] += 1
                wait = float(r.headers.get("Retry-After") or 0) or (6.0 * (attempt + 1))
                time.sleep(wait)
                last = RuntimeError("HTTP 429")
                STATS["retries"] += 1
                continue
            last = RuntimeError(f"HTTP {r.status_code}")
        except Exception as exc:  # noqa: BLE001
            last = exc
        STATS["retries"] += 1
        time.sleep(3.0 * (attempt + 1))
    STATS["errors"] += 1
    print(f"  [warn] {key} 失败: {last}")
    return {}


def cached_text(key: str, url: str) -> str:
    path = CACHE / (key + ".txt")
    if path.exists() and path.stat().st_size > 200:
        STATS["cache_hits"] += 1
        return path.read_text(encoding="utf-8", errors="ignore")
    last = None
    for attempt in range(4):
        try:
            _pace()
            STATS["requests"] += 1
            r = _client.get(url)
            if r.status_code == 200:
                path.write_text(r.text, encoding="utf-8")
                return r.text
            last = RuntimeError(f"HTTP {r.status_code}")
        except Exception as exc:  # noqa: BLE001
            last = exc
        STATS["retries"] += 1
        time.sleep(3.0 * (attempt + 1))
    STATS["errors"] += 1
    print(f"  [warn] {key} 失败: {last}")
    return ""


# ---------------------------------------------------------------- 分类树
# (Wikipedia 顶层分类, 中文默认细分, 级别, 排序优先级, 下钻深度, 子分类展开预算)
CATEGORIES = [
    # ---- 导弹 ----
    ("Category:Surface-to-air missiles", "防空导弹", "missile", 12, 2, 22),
    ("Category:Anti-ship missiles", "反舰导弹", "missile", 12, 2, 22),
    ("Category:Ballistic missiles", "弹道导弹", "missile", 12, 2, 22),
    ("Category:Cruise missiles", "巡航导弹", "missile", 12, 2, 22),
    ("Category:Air-to-air missiles", "空空导弹", "missile", 12, 2, 22),
    ("Category:Anti-tank guided missiles", "反坦克导弹", "missile", 12, 2, 20),
    ("Category:Air-to-surface missiles", "空地导弹", "missile", 10, 2, 16),
    ("Category:Anti-ballistic missiles", "反导拦截弹", "missile", 12, 2, 14),
    ("Category:Intercontinental ballistic missiles", "洲际弹道导弹", "missile", 10, 2, 10),
    ("Category:Man-portable air-defense systems", "便携式防空导弹", "missile", 8, 2, 10),
    ("Category:Naval weapons", None, "missile", 2, 1, 0),  # 占位跳过
    # ---- 飞机 ----
    ("Category:Fighter aircraft", "战斗机", "aircraft", 12, 3, 46),
    ("Category:Bomber aircraft", "轰炸机", "aircraft", 12, 2, 14),
    ("Category:Attack aircraft", "攻击机", "aircraft", 12, 3, 18),
    ("Category:Military transport aircraft", "军用运输机", "aircraft", 10, 2, 16),
    ("Category:Unmanned combat aerial vehicles", "察打一体无人机", "aircraft", 12, 2, 14),
    ("Category:Military helicopters", "军用直升机", "aircraft", 12, 2, 22),
    ("Category:Airborne early warning and control aircraft", "预警机", "aircraft", 8, 2, 6),
    ("Category:Military tanker aircraft", "空中加油机", "aircraft", 6, 2, 6),
    # ---- 舰船 ----
    ("Category:Guided missile destroyers", "导弹驱逐舰", "ship", 14, 2, 22),
    ("Category:Aircraft carriers", "航空母舰", "ship", 12, 2, 16),
    ("Category:Frigates", "护卫舰", "ship", 12, 2, 22),
    ("Category:Submarines", "潜艇", "ship", 11, 2, 22),
    ("Category:Amphibious assault ships", "两栖攻击舰", "ship", 12, 2, 14),
    ("Category:Corvettes", "轻型护卫舰", "ship", 12, 2, 16),
    ("Category:Destroyers by country", "驱逐舰", "ship", 9, 3, 45),
    # ---- 坦克 ----
    ("Category:Main battle tanks", "主战坦克", "tank", 14, 2, 22),
    ("Category:Light tanks", "轻型坦克", "tank", 10, 2, 14),
    ("Category:Infantry fighting vehicles", "步兵战车", "tank", 12, 2, 20),
    ("Category:Self-propelled artillery", "自行火炮", "tank", 10, 2, 14),
    ("Category:Armored personnel carriers", "装甲输送车", "tank", 8, 2, 12),
]

GS_INDEX = [
    ("gs_aircraft", "https://www.globalsecurity.org/military/systems/aircraft/index.html"),
    ("gs_ship", "https://www.globalsecurity.org/military/systems/ship/index.html"),
    ("gs_ground", "https://www.globalsecurity.org/military/systems/ground/index.html"),
    ("gs_munitions", "https://www.globalsecurity.org/military/systems/munitions/index.html"),
    ("gs_wmd", "https://www.globalsecurity.org/wmd/systems/index.html"),
    ("gs_space", "https://www.globalsecurity.org/space/systems/index.html"),
]

SKIP_TITLE = re.compile(
    r"^(List of|Lists of|Outline of|Index of|Timeline of|Glossary|Category:|Template:|Portal:|Draft:|Wikipedia:|Comparison of)"
    r"|disambiguation", re.I)

# 通用概念页，非具体型号
GENERIC = {
    "submarine", "destroyer", "frigate", "corvette", "tank", "main battle tank", "cargo aircraft",
    "military transport aircraft", "guided-missile destroyer", "guided missile destroyer",
    "naval ship", "bomber", "fighter aircraft", "attack aircraft", "helicopter", "missile",
    "cruise missile", "ballistic missile", "surface-to-air missile", "anti-ship missile",
    "air-to-air missile", "anti-tank guided missile", "intercontinental ballistic missile",
    "submarine-launched ballistic missile", "aircraft carrier", "amphibious assault ship",
    "infantry fighting vehicle", "armored personnel carrier", "self-propelled artillery",
    "light tank", "tank destroyer", "military aircraft", "military helicopter", "gunship",
    "air-to-surface missile", "surface-to-surface missile", "anti-ballistic missile",
    "anti-radiation missile", "unmanned combat aerial vehicle", "airborne early warning and control",
    "maritime patrol aircraft", "aerial refueling", "guided missile cruiser", "battle sled",
    "canadian army trophy", "jeune école", "submarine-launched satellite", "advanced medium stol transport",
    "self-propelled howitzer", "armoured fighting vehicle", "armored fighting vehicle",
    "multiple rocket launcher", "shoulder-fired missile", "man-portable air-defense system",
} 

# 纯属概念/大类条目（不含具体型号标识），按词表剔除
GENERIC_WORDS = {
    "a", "an", "the", "of", "and", "for", "in", "by", "to", "with", "type", "class", "general",
    "heavy", "medium", "light", "super", "ultra", "strategic", "tactical", "escort", "dive",
    "torpedo", "jet", "propeller", "piston", "carrier", "carrier-based", "land-based",
    "fighter", "bomber", "interceptor", "attack", "transport", "cargo", "utility", "patrol",
    "reconnaissance", "trainer", "gunship", "aircraft", "airplane", "aeroplane", "helicopter",
    "rotorcraft", "drone", "uav", "ucav", "tank", "missile", "rocket", "artillery", "gun",
    "howitzer", "mortar", "armour", "armor", "armoured", "armored", "vehicle", "carrier",
    "personnel", "fighting", "infantry", "battle", "main", "destroyer", "frigate", "corvette",
    "submarine", "ship", "warship", "boat", "carrier", "amphibious", "assault", "landing",
    "cruiser", "torpedo", "mine", "countermeasure", "anti", "surface", "air", "to", "naval",
    "warfare", "system", "systems", "weapon", "weapons", "guided", "ballistic", "cruise",
    "aircraft", "military", "combat", "support", "logistic", "logistics", "rescue", "search",
    "maritime", "defense", "defence", "airborne", "early", "warning", "control", "tanker",
    "refueling", "refuelling", "self-propelled", "propelled", "self", "multiple", "launcher",
    "rocket", "destroyer", "nuclear", "diesel", "electric", "powered", "hypersonic", "supersonic",
    "subsonic", "long-range", "short-range", "intermediate-range", "range", "man-portable",
    "shoulder-launched", "shoulder", "launched", "air-launched", "surface-launched", "ship-launched",
    "submarine-launched", "land-attack", "anti-ship", "anti-tank", "anti-aircraft", "anti-radiation",
    "anti-ballistic", "air-to-air", "air-to-surface", "surface-to-air", "surface-to-surface",
    "intercontinental", "standoff", "stand-off", "precision", "guided-missile", "battlecruiser",
    "monitor", "sloop", "schooner", "brig", "frigate", "torpedo", "boat", "craft", "vessel",
}


GENERIC_TAIL = {
    "aircraft", "airplane", "aeroplane", "bomber", "fighter", "interceptor", "attack", "transport",
    "helicopter", "gunship", "drone", "uav", "ucav", "missile", "rocket", "artillery", "gun",
    "howitzer", "launcher", "tank", "vehicle", "carrier", "destroyer", "frigate", "corvette",
    "submarine", "ship", "warship", "boat", "vessel", "system", "systems", "weapon", "weapons",
    "phases", "phase", "lock-on", "glide", "warhead", "technology", "design", "comparison",
    "overview", "list", "series", "missiles", "fighters", "bombers", "tanks", "ships",
    "defense", "defence", "architecture", "strategy", "doctrine", "concept", "program",
    "programme", "capability", "integration", "initiative", "effort", "study",
}


CN_GENERIC = {
    "面對空飛彈", "反弹道导弹", "反彈道飛彈", "便携式防空导弹", "便携式防空系统", "反艦飛彈", "反舰导弹",
    "弹道导弹", "巡航导弹", "空空导弹", "防空导弹", "地地导弹", "空地导弹", "反辐射导弹", "反坦克导弹",
    "洲际弹道导弹", "潜射弹道导弹", "高超声速导弹", "反导拦截弹", "中程弹道导弹", "中程彈道飛彈",
    "多目標重返大氣層載具", "重型轟炸機", "護航戰鬥機", "俯冲轰炸机", "战斗机", "轰炸机", "攻击机",
    "运输机", "直升机", "预警机", "主战坦克", "轻型坦克", "步兵战车", "装甲输送车", "自行火炮",
    "坦克歼击车", "多管火箭炮", "航空母舰", "护卫舰", "驱逐舰", "潜艇", "巡洋舰", "两栖攻击舰",
    "雷达锁定", "雷達鎖定",
}


def is_generic_concept(title: str) -> bool:
    """识别概念/大类条目（如 'Heavy bomber'、'Ballistic missile flight phases'）。"""
    raw = (title or "").strip()
    if raw in CN_GENERIC:
        return True
    if not re.search(r"[A-Za-z]", raw):
        return False
    if any(ch.isdigit() for ch in raw):
        return False
    words = [w for w in re.split(r"[^A-Za-z0-9\-]+", raw.lower()) if w]
    if not words:
        return True
    if "class" in words:
        return False
    if all(w in GENERIC_WORDS for w in words):
        return True
    # 除首词外全小写，且末词是通用类别名词 → 概念页
    if len(words) >= 2 and words[-1] in GENERIC_TAIL and all(w == w.lower() for w in words[1:]):
        return True
    return False


# 非型号条目：部队/事件/馆藏/演习页
JUNK_RE = re.compile(
    r"\b(squadron|flotilla|regiment|brigade|division|wing|incident|accident|crash|shootdown|"
    r"museum|memorial|awards?|campaign|scandal|controversy|exercise|testbed|demonstration|"
    r"air show|display team|airlift|decoy|red herring|penetration aid|chaff|flare|"
    r"corps|battalion|academy|convoy|bombing|airstrike|massacre|siege|offensive|invasion|raid|"
    r"pursuit group|escadre|escadron|escadrille|geschwader|staffel|gruppe|flotille|armada)\b", re.I)
JUNK_PHRASE = re.compile(
    r"\b(during|history of|design and|development of|capability of|comparison of|evolution of)\b", re.I)
JUNK_CN = ("事故", "事件", "演习", "丑闻", "博物馆", "纪念馆", "飞行表演队", "中队", "大队",
           "红鲱鱼", "影武者", "诱饵", "袭击", "空袭", "轰炸事件", "战争", "战役", "冲突", "危机")


def is_junk_page(title: str) -> bool:
    t = title or ""
    if JUNK_RE.search(t) or JUNK_PHRASE.search(t):
        return True
    return False


# 单艘舰艇条目（非舰级），排序时降权
INDIVIDUAL_SHIP = re.compile(
    r"^(USS|HMS|JS|INS|HMAS|ROKS|HMNZS|HSwMS|FS|SN|SMS|TCG|ARC|BNS|KD|HTMS|RSS|NRP|PNS|CSS|ARA|BAP|SPS|HNLMS|HDMS|KNM|ORP|SAS|KRI|RFS|K-\d|B-\d|D-\d|F-\d)\b")


def harvest_categories(levels=None):
    """递归下钻分类树，返回 {level: {title: {cats, prio, default_cn}}}"""
    out = {}
    for cat, cn, level, prio, depth, budget in CATEGORIES:
        if cn is None:
            continue
        if levels and level not in levels:
            continue
        pages, queue, seen = [], [(cat, 0)], {cat}
        subcat_budget = max(0, budget)
        while queue:
            node, d = queue.pop(0)
            members, cont = [], None
            for _p in range(2):
                params = {"action": "query", "list": "categorymembers", "cmtitle": node,
                          "cmlimit": 500, "cmtype": "page|subcat", "format": "json",
                          "formatversion": 2, "maxlag": 5}
                if cont:
                    params["cmcontinue"] = cont
                data = cached_json("cat2_" + _slug(node + (cont or "")), EN_API, params)
                if not data:
                    break
                members += (data.get("query") or {}).get("categorymembers") or []
                cont = (data.get("continue") or {}).get("cmcontinue")
                if not cont:
                    break
            for m in members:
                t = m["title"]
                if m.get("ns") == 0:
                    if not SKIP_TITLE.search(t):
                        pages.append(t)
                elif m.get("ns") == 14 and d < depth and subcat_budget > 0:
                    low = t.lower()
                    if any(x in low for x in ("template", "navigational", "list", "articles about", "wikipedia")):
                        continue
                    if t not in seen:
                        seen.add(t)
                        queue.append((t, d + 1))
                        subcat_budget -= 1
        pages = [p for p in pages if p.lower() not in GENERIC]
        out.setdefault(level, {})
        for p in pages:
            rec = out[level].setdefault(p, {"cats": [], "prio": 0, "default_cn": None})
            rec["cats"].append(cat)
            rec["prio"] = max(rec["prio"], prio)
            if rec["default_cn"] is None:
                rec["default_cn"] = cn
        print(f"  {cat:58s} 页 {len(pages):4d}  子分类访问 {len(seen) - 1:3d}  累计 {level}: {len(out[level])}")
    return out


def harvest_pages(titles):
    store = {}
    batch = 20
    total = (len(titles) + batch - 1) // batch
    for i in range(0, len(titles), batch):
        chunk = titles[i:i + batch]
        params = {"action": "query", "prop": "extracts|langlinks|info",
                  "exintro": 1, "explaintext": 1, "exlimit": "max",
                  "lllang": "zh", "lllimit": "max", "inprop": "url",
                  "redirects": 1, "format": "json", "formatversion": 2,
                  "maxlag": 5, "titles": "|".join(chunk)}
        data = cached_json("page_en_" + _slug("\x00".join(chunk)), EN_API, params)
        q = (data or {}).get("query") or {}
        norm = {n["from"]: n["to"] for n in q.get("normalized") or []}
        redir = {r["from"]: r["to"] for r in q.get("redirects") or []}
        pages = {p["title"]: p for p in q.get("pages") or []}
        for t in chunk:
            target = redir.get(norm.get(t, t), norm.get(t, t))
            p = pages.get(target) or pages.get(t)
            if not p or p.get("missing"):
                continue
            store[t] = {
                "title": p.get("title") or target,
                "extract": (p.get("extract") or "").strip(),
                "url": p.get("fullurl") or ("https://en.wikipedia.org/wiki/" + (p.get("title") or target).replace(" ", "_")),
                "zh": (p.get("langlinks") or [{}])[0].get("title") if p.get("langlinks") else None,
            }
        if (i // batch) % 10 == 9 or i + batch >= len(titles):
            print(f"  摘要 {i // batch + 1}/{total}，累计 {len(store)}")
    return store


def harvest_page_categories(titles):
    """批量拉取页面自身分类（50 条/请求），用于国别与类型判定。"""
    out = {}
    batch = 50
    total = (len(titles) + batch - 1) // batch
    for i in range(0, len(titles), batch):
        chunk = titles[i:i + batch]
        params = {"action": "query", "prop": "categories", "cllimit": "max",
                  "clshow": "!hidden", "redirects": 1, "format": "json",
                  "formatversion": 2, "maxlag": 5, "titles": "|".join(chunk)}
        data = cached_json("catof_" + _slug("\x00".join(chunk)), EN_API, params)
        q = (data or {}).get("query") or {}
        norm = {n["from"]: n["to"] for n in q.get("normalized") or []}
        redir = {r["from"]: r["to"] for r in q.get("redirects") or []}
        pages = {pg["title"]: pg for pg in q.get("pages") or []}
        for t in chunk:
            target = redir.get(norm.get(t, t), norm.get(t, t))
            pg = pages.get(target) or pages.get(t)
            if not pg:
                continue
            cats = [c["title"].replace("Category:", "") for c in pg.get("categories") or []]
            out[t] = cats
        if (i // batch) % 10 == 9 or i + batch >= len(titles):
            print(f"  页面分类 {i // batch + 1}/{total}")
    return out


def convert_zh(titles):
    mapping = {}
    titles = list(titles)
    for i in range(0, len(titles), 45):
        chunk = titles[i:i + 45]
        params = {"action": "query", "titles": "|".join(chunk), "prop": "info",
                  "converttitles": 1, "variant": "zh-cn", "redirects": 1,
                  "format": "json", "formatversion": 2, "maxlag": 5}
        data = cached_json("zh_" + _slug("\x00".join(chunk)), ZH_API, params)
        q = (data or {}).get("query") or {}
        norm = {n["from"]: n["to"] for n in q.get("normalized") or []}
        redir = {r["from"]: r["to"] for r in q.get("redirects") or []}
        got = {p["title"] for p in q.get("pages") or [] if not p.get("missing")}
        for t in chunk:
            cand = redir.get(norm.get(t, t), norm.get(t, t))
            if cand in got:
                mapping[t] = cand
            elif t in got:
                mapping[t] = t
    return mapping


def norm_key(text: str) -> str:
    t = text.lower()
    t = re.sub(r"\([^)]*\)", " ", t)
    t = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def harvest_sources():
    out = {"csis": {}, "gs": {}}
    for page in range(1, 6):
        params = {"per_page": 100, "page": page, "_fields": "link,title,slug"}
        data = cached_json(f"csis_p{page}", "https://missilethreat.csis.org/wp-json/wp/v2/missile", params)
        if not isinstance(data, list) or not data:
            break
        for item in data:
            title = (item.get("title") or {}).get("rendered") or ""
            link = item.get("link") or ""
            if title and link:
                out["csis"][norm_key(title)] = link
        if len(data) < 100:
            break
    print(f"  CSIS Missile Threat: {len(out['csis'])} 条")
    for key, url in GS_INDEX:
        html = cached_text(key, url)
        if not html:
            continue
        for href, text in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>([^<]{3,70})</a>', html):
            label = re.sub(r"&nbsp;|\s+", " ", text).strip()
            if not label or not re.search(r"[A-Za-z]{2}", label):
                continue
            low = label.lower()
            if any(x in low for x in ("links", "introduction", "overview", "index", "home", "search",
                                      "contact", "about", "news", "past ", "future ", "policy")):
                continue
            full = href if href.startswith("http") else ("https://www.globalsecurity.org" + (href if href.startswith("/") else "/" + href.lstrip("./")))
            k = norm_key(label)
            if len(k) >= 4:
                out["gs"].setdefault(k, full)
            # 用页面 slug（如 ddg-51、f-16、m1）做辅助匹配键
            slug = re.sub(r"^.*/", "", href).replace(".htm", "").replace(".html", "")
            sk = norm_key(slug)
            if len(sk) >= 4 and re.search(r"\d", sk):
                out.setdefault("gsslug", {}).setdefault(sk, full)
    print(f"  GlobalSecurity: {len(out['gs'])} 条")
    return out


# ---------------------------------------------------------------- 字段解析
COUNTRIES = [
    ("south korean", "韩国"), ("north korean", "朝鲜"), ("south african", "南非"),
    ("new zealand", "新西兰"), ("saudi arabian", "沙特阿拉伯"), ("united arab emirates", "阿联酋"),
    ("united states", "美国"), ("american", "美国"), ("u.s.", "美国"),
    ("soviet", "苏联"), ("russian", "俄罗斯"), ("russia", "俄罗斯"),
    ("chinese", "中国"), ("china", "中国"),
    ("british", "英国"), ("united kingdom", "英国"),
    ("french", "法国"), ("france", "法国"),
    ("west german", "德国"), ("german", "德国"), ("germany", "德国"),
    ("israeli", "以色列"), ("israel", "以色列"),
    ("indian", "印度"), ("india", "印度"),
    ("japanese", "日本"), ("japan", "日本"),
    ("turkish", "土耳其"), ("italian", "意大利"), ("italy", "意大利"),
    ("swedish", "瑞典"), ("sweden", "瑞典"), ("brazilian", "巴西"),
    ("ukrainian", "乌克兰"), ("iranian", "伊朗"), ("iran", "伊朗"),
    ("pakistani", "巴基斯坦"), ("taiwanese", "台湾"), ("australian", "澳大利亚"),
    ("spanish", "西班牙"), ("polish", "波兰"), ("czech", "捷克"),
    ("norwegian", "挪威"), ("dutch", "荷兰"), ("swiss", "瑞士"),
    ("serbian", "塞尔维亚"), ("finnish", "芬兰"), ("canadian", "加拿大"),
    ("argentine", "阿根廷"), ("egyptian", "埃及"), ("vietnamese", "越南"),
    ("belarusian", "白俄罗斯"), ("kazakh", "哈萨克斯坦"), ("singapore", "新加坡"),
    ("indonesian", "印度尼西亚"), ("greek", "希腊"), ("portuguese", "葡萄牙"),
    ("romanian", "罗马尼亚"), ("hungarian", "匈牙利"), ("austrian", "奥地利"),
    ("belgian", "比利时"), ("danish", "丹麦"), ("iraqi", "伊拉克"),
    ("syrian", "叙利亚"), ("yugoslav", "南斯拉夫"), ("croatian", "克罗地亚"),
    ("bulgarian", "保加利亚"), ("slovak", "斯洛伐克"), ("slovenian", "斯洛文尼亚"),
    ("swedish", "瑞典"), ("norwegian", "挪威"), ("dutch", "荷兰"),
]

YEAR_PATTERNS = [
    r"(?:entered|enter|in) service (?:with [^.]{0,80}?)?(?:in|since|during) (?:the )?(\d{4})",
    r"service (?:entry|introduction) (?:in|was|is)? ?(\d{4})",
    r"(?:was |were )?introduced (?:in|into[^.]{0,40}?in) (?:the )?(\d{4})",
    r"(?:first )?commissioned (?:in|on) (?:\d{1,2} \w+ )?(\d{4})",
    r"(?:was |were )?(?:formally )?accepted into service in (\d{4})",
    r"operational (?:in|since) (?:the )?(\d{4})",
    r"deployed in (?:the )?(\d{4})",
    r"(?:in service|serving) from (?:the )?(\d{4})",
    r"entered service (?:in )?(?:the )?(\d{4})",
    r"(?:came|come|comes) into service (?:in )?(?:the )?(\d{4})",
    r"(?:fielded|fielding) (?:in|since) (?:the )?(\d{4})",
    r"(?:became|was declared) operational (?:in )?(?:the )?(\d{4})",
    r"in service (?:with [^.]{0,60}?)?since (?:the )?(\d{4})",
]
YEAR_FALLBACK = [
    r"first flew (?:on|in) (?:\d{1,2} \w+ )?(\d{4})",
    r"maiden flight (?:on|in) (?:\d{1,2} \w+ )?(\d{4})",
    r"(?:was )?launched (?:on|in) (?:\d{1,2} \w+ )?(\d{4})",
]
# 兜底：服役类词汇与年份的邻近匹配
YEAR_PROXIMITY = re.compile(
    r"(?:service|introduced|commissioned|fielded|operational|adopted|deployed|entered|inducted)"
    r"((?:(?!until|retired|withdrawn|decommission)[^.]){0,70}?)\b(19[3-9]\d|20[0-2]\d)\b", re.I)

FEATURES = [
    (r"\bstealth|low[- ]observable|radar[- ]cross", "具备隐身突防能力"),
    (r"hypersonic", "具备高超声速飞行能力"),
    (r"\bsupersonic\b", "可超声速飞行"),
    (r"nuclear[- ]powered", "采用核动力推进"),
    (r"vertical launch|vertical launching|\bVLS\b", "配备垂直发射装置"),
    (r"solid[- ](?:fuel|propellant)", "使用固体火箭发动机"),
    (r"liquid[- ](?:fuel|propellant)", "使用液体火箭发动机"),
    (r"ramjet|scramjet", "采用冲压发动机"),
    (r"terminal guidance|seeker", "具备末制导能力"),
    (r"tandem (?:warhead|charge)", "配用串联战斗部"),
    (r"top attack|overfly", "具备攻顶打击能力"),
    (r"active radar homing", "采用主动雷达导引头"),
    (r"beyond[- ]visual[- ]range|\bBVR\b", "具备超视距交战能力"),
    (r"fly[- ]by[- ]wire", "采用电传操纵"),
    (r"aerial refuel|air[- ]to[- ]air refuelling", "具备空中受油能力"),
    (r"catapult|STOBAR|STOVL|ski[- ]jump", "可短距或弹射起飞"),
    (r"amphibious", "具备两栖投送能力"),
    (r"autoloader|automatic loader", "配自动装弹机"),
    (r"composite armour|composite armor|reactive armour|reactive armor", "采用复合或反应装甲"),
    (r"gas turbine", "采用燃气轮机动力"),
    (r"diesel[- ]electric|air[- ]independent propulsion|\bAIP\b", "采用AIP不依赖空气推进"),
]

GEN_BY_LEVEL = {
    "missile": [(1959, "属第一代导弹"), (1979, "属第二代导弹"), (1999, "属第三代导弹"), (2100, "属新一代导弹")],
    "aircraft": [(1953, "属第一代喷气式飞机"), (1962, "属第二代战机"), (1975, "属第三代战机"),
                 (1995, "属第四代战机"), (2100, "属四代半至五代战机")],
    "ship": [(1960, "属战后第一代舰艇"), (1985, "属冷战高峰期建造批次"), (2005, "属冷战后建造批次"),
             (2100, "属新一代平台")],
    "tank": [(1955, "属第一代坦克"), (1975, "属第二代坦克"), (1995, "属第三代坦克"), (2100, "属新一代坦克")],
}

USE_BY_CAT = {
    "防空导弹": "用于要地与野战防空", "反舰导弹": "用于对水面舰艇实施远程突击",
    "弹道导弹": "用于对固定高价值目标实施远程打击", "巡航导弹": "用于对纵深目标实施精确打击",
    "空空导弹": "用于战斗机夺取制空权", "反坦克导弹": "用于摧毁装甲车辆与坚固工事",
    "地地导弹": "用于战役战术纵深火力打击", "反导拦截弹": "用于拦截来袭弹道导弹",
    "洲际弹道导弹": "用于战略核威慑", "潜射弹道导弹": "用于海基战略核威慑",
    "潜射巡航导弹": "用于水下平台对陆打击",
    "空地导弹": "用于防区外对地精确打击", "反辐射导弹": "用于压制摧毁防空雷达",
    "便携式防空导弹": "用于步兵分队低空防御", "高超声速导弹": "用于高速突防打击时敏目标",
    "战斗机": "用于争夺制空权", "多用途战斗机": "兼顾制空与对面打击",
    "制空战斗机": "专司远距制空作战", "截击机": "用于要地高空高速截击",
    "隐身战斗机": "用于隐身突防与先敌发现", "轰炸机": "用于纵深战役轰炸",
    "战略轰炸机": "用于战略威慑与远程核常打击", "攻击机": "用于近距空中支援",
    "军用运输机": "用于兵力与装备战略投送", "战略运输机": "用于跨洲重型装备投送",
    "战术运输机": "用于战区兵力装备投送", "察打一体无人机": "用于持久侦察与即时打击",
    "武装直升机": "用于低空反装甲与火力支援", "运输直升机": "用于垂直投送与后勤补给",
    "通用直升机": "执行运输救护等多任务", "军用直升机": "执行运输与火力支援任务",
    "预警机": "用于空中预警与指挥引导", "海上巡逻机": "用于反潜与海上监视",
    "空中加油机": "用于延长机群作战半径",
    "导弹驱逐舰": "承担编队防空反潜与对陆打击", "驱逐舰": "承担编队护航与多任务作战",
    "航空母舰": "作为远洋制空制海核心平台", "核动力航空母舰": "作为全球部署的制空制海核心",
    "护卫舰": "承担近海巡逻与编队护航", "轻型护卫舰": "承担近海防御与低强度任务",
    "潜艇": "执行水下隐蔽侦察与突击", "核潜艇": "执行远洋水下作战任务",
    "攻击核潜艇": "执行反舰反潜与对陆打击", "弹道导弹核潜艇": "执行海基战略核威慑巡逻",
    "常规潜艇": "执行近海伏击与情报侦察", "两栖攻击舰": "实施立体登陆与兵力投送",
    "导弹巡洋舰": "承担编队区域防空指挥",
    "主战坦克": "承担地面突击与装甲对抗", "轻型坦克": "适应山地与快速部署作战",
    "步兵战车": "伴随步兵机动作战", "装甲输送车": "输送步兵并支援下车作战",
    "自行火炮": "提供间瞄火力支援", "自行榴弹炮": "提供伴随间瞄火力支援",
    "坦克歼击车": "专司反装甲伏击", "多管火箭炮": "实施面压制火力打击",
}

LEVEL_WEIGHTS = {
    "missile": {"防空导弹": 2.4, "反坦克导弹": 1.6, "空空导弹": 1.6, "巡航导弹": 1.6,
                "反舰导弹": 1.5, "洲际弹道导弹": 0.9, "弹道导弹": 0.8, "潜射弹道导弹": 0.6,
                "反导拦截弹": 0.6, "空地导弹": 1.0, "反辐射导弹": 0.4, "便携式防空导弹": 0.5,
                "高超声速导弹": 0.4, "潜射巡航导弹": 0.3, "地地导弹": 0.6},
    "aircraft": {"战斗机": 5.2, "多用途战斗机": 1.6, "隐身战斗机": 0.8, "制空战斗机": 0.6,
                 "截击机": 0.5, "攻击机": 1.6, "战略轰炸机": 1.0, "轰炸机": 0.7,
                 "军用运输机": 0.8, "战略运输机": 0.4, "战术运输机": 0.6,
                 "察打一体无人机": 0.8, "武装直升机": 1.5, "运输直升机": 0.7,
                 "通用直升机": 0.7, "军用直升机": 1.0, "预警机": 0.5,
                 "海上巡逻机": 0.3, "空中加油机": 0.3},
    "ship": {"航空母舰": 1.5, "核动力航空母舰": 0.4, "导弹驱逐舰": 2.4, "驱逐舰": 0.6,
             "护卫舰": 2.2, "轻型护卫舰": 1.3, "攻击核潜艇": 1.1, "弹道导弹核潜艇": 0.6,
             "核潜艇": 0.5, "常规潜艇": 1.4, "潜艇": 0.6, "两栖攻击舰": 0.9, "导弹巡洋舰": 0.3},
    "tank": {"主战坦克": 2.6, "轻型坦克": 0.9, "步兵战车": 1.6, "装甲输送车": 1.0,
             "自行火炮": 0.9, "自行榴弹炮": 0.7, "坦克歼击车": 0.4, "多管火箭炮": 0.4},
}


def allocate(level: str, need: int, present) -> dict:
    """按权重给各细分品类分配名额（每类至少 1 个）。"""
    w = LEVEL_WEIGHTS.get(level, {})
    present = list(present)
    total = sum(w.get(c, 0.35) for c in present) or 1.0
    alloc = {c: max(1, int(round(need * w.get(c, 0.35) / total))) for c in present}
    while sum(alloc.values()) > need:
        c = max(alloc, key=lambda k: alloc[k] - need * w.get(k, 0.35) / total)
        if alloc[c] <= 1:
            break
        alloc[c] -= 1
    return alloc


EXTRA_POOL = {
    "missile": ["可依托多种发射平台快速部署", "打击精度与反应速度是其关键指标",
                "在区域拒止体系中承担骨干作用", "属公开资料可考的现役或在研型号"],
    "aircraft": ["具备较强的多任务扩展潜力", "机体设计兼顾航程与机动性",
                 "可挂载多型对空对面弹药", "航电系统支持后续升级改装"],
    "ship": ["配备综合指挥控制系统", "具备较好的远洋适航性",
             "可搭载舰载直升机执行多任务", "预留后续改装与升级空间"],
    "tank": ["具备三防与夜战能力", "车族化改进潜力较大",
             "配备数字化火控与观瞄系统", "可加装附加装甲提升生存力"],
}


COUNTRY_PHRASES = [
    ("people's liberation army", "中国"), ("peoples liberation army", "中国"),
    ("plaaf", "中国"), ("pla navy", "中国"), ("pla rocket force", "中国"),
    ("united states navy", "美国"), ("us navy", "美国"), ("u.s. navy", "美国"),
    ("united states air force", "美国"), ("us air force", "美国"),
    ("royal navy", "英国"), ("royal air force", "英国"),
    ("japanese self-defense", "日本"), ("japan self-defense", "日本"),
    ("republic of korea navy", "韩国"), ("south korean navy", "韩国"),
    ("israel defense forces", "以色列"), ("israeli defense forces", "以色列"),
    ("bundeswehr", "德国"), ("russian navy", "俄罗斯"), ("soviet navy", "苏联"),
    ("indian navy", "印度"), ("french navy", "法国"), ("turkish navy", "土耳其"),
    ("australian navy", "澳大利亚"), ("italian navy", "意大利"), ("spanish navy", "西班牙"),
]


CAT_COUNTRY = {
    "united states": "美国", "russia": "俄罗斯", "soviet union": "苏联", "china": "中国",
    "united kingdom": "英国", "france": "法国", "germany": "德国", "west germany": "德国",
    "israel": "以色列", "india": "印度", "japan": "日本", "italy": "意大利",
    "south korea": "韩国", "north korea": "朝鲜", "taiwan": "台湾", "turkey": "土耳其",
    "sweden": "瑞典", "brazil": "巴西", "ukraine": "乌克兰", "iran": "伊朗",
    "pakistan": "巴基斯坦", "australia": "澳大利亚", "spain": "西班牙", "poland": "波兰",
    "czech republic": "捷克", "czechoslovakia": "捷克斯洛伐克", "netherlands": "荷兰",
    "switzerland": "瑞士", "serbia": "塞尔维亚", "yugoslavia": "南斯拉夫", "finland": "芬兰",
    "canada": "加拿大", "argentina": "阿根廷", "egypt": "埃及", "vietnam": "越南",
    "belarus": "白俄罗斯", "kazakhstan": "哈萨克斯坦", "singapore": "新加坡",
    "indonesia": "印度尼西亚", "greece": "希腊", "portugal": "葡萄牙", "romania": "罗马尼亚",
    "hungary": "匈牙利", "austria": "奥地利", "belgium": "比利时", "denmark": "丹麦",
    "iraq": "伊拉克", "syria": "叙利亚", "croatia": "克罗地亚", "bulgaria": "保加利亚",
    "slovakia": "斯洛伐克", "slovenia": "斯洛文尼亚", "norway": "挪威", "south africa": "南非",
    "new zealand": "新西兰", "saudi arabia": "沙特阿拉伯", "united arab emirates": "阿联酋",
    "republic of china": "台湾", "people's republic of china": "中国",
}


def country_from_cats(cats):
    """从 '... of the United States' 之类的分类名推断国别。"""
    for c in cats or []:
        low = c.lower()
        m = re.search(r"\bof (?:the )?(.+)$", low)
        key = (m.group(1) if m else low).strip()
        if key in CAT_COUNTRY:
            return CAT_COUNTRY[key]
    return ""


def detect_country(extract: str) -> str:
    """国别判定：优先序（导语称谓 > 导语形容词 > 全文形容词）。"""
    lead = (extract or "")[:600].lower()
    body = (extract or "")[:2000].lower()
    for token, cn in COUNTRY_PHRASES:
        if token in lead:
            return cn
    best, best_pos = "", 10 ** 9
    for token, cn in COUNTRIES:
        pos = lead.find(token)
        if pos >= 0 and pos < best_pos:
            best, best_pos = cn, pos
    if best:
        return best
    for token, cn in COUNTRIES:
        pos = body.find(token)
        if pos >= 0 and pos < best_pos:
            best, best_pos = cn, pos
    return best


RETIRE_WORDS = re.compile(r"until|retir|withdraw|decommission|phased out|phased-out|"
                            r"replaced by|remained in service", re.I)


def _year_ok(head: str, m) -> bool:
    """排除 'in service until 1991' 之类退役语义。"""
    ctx = head[max(0, m.start() - 90):m.start() + 30]
    return not RETIRE_WORDS.search(ctx)


def detect_year(extract: str):
    head = extract[:1800]
    for pat in YEAR_PATTERNS:
        for m in re.finditer(pat, head, re.I):
            y = int(m.group(1))
            if 1930 <= y <= 2027 and _year_ok(head, m):
                return y, "service"
    for pat in YEAR_FALLBACK:
        for m in re.finditer(pat, head, re.I):
            y = int(m.group(1))
            if 1930 <= y <= 2027 and _year_ok(head, m):
                return y, "first_flight"
    for m in YEAR_PROXIMITY.finditer(head):
        y = int(m.group(2))
        if 1930 <= y <= 2027 and _year_ok(head, m):
            return y, "proximity"
    return None, None


def detect_features(extract: str, limit=2):
    """只取导语窗口内的可核实特征，且做互斥消解（核动力 vs 燃气轮机等）。"""
    lead = extract[:800].lower()
    found = []
    for pat, cn in FEATURES:
        if len(found) >= limit:
            break
        if not re.search(pat, lead, re.I):
            continue
        if cn == "具备高超声速飞行能力":
            if not re.search(r"mach\s*([5-9]|1[0-9])", lead, re.I):
                continue
        if cn == "采用燃气轮机动力" and "采用核动力推进" in found:
            continue
        if cn == "采用核动力推进" and "采用燃气轮机动力" in found:
            found = [f for f in found if f != "采用燃气轮机动力"]
        if cn == "可超声速飞行" and "具备高超声速飞行能力" in found:
            continue
        if cn not in found:
            found.append(cn)
    return found


def fine_category(level: str, default_cn: str, title: str, extract: str) -> str:
    low = (title + " " + extract[:1200]).lower()
    if level == "missile":
        if re.search(r"anti[- ]tank|anti[- ]armou?r", low):
            return "反坦克导弹"
        if re.search(r"man[- ]portable|shoulder[- ]launched", low):
            return "便携式防空导弹"
        if "intercontinental" in low:
            return "洲际弹道导弹"
        if re.search(r"submarine[- ]launched", low):
            return "潜射弹道导弹" if "ballistic" in low else "潜射巡航导弹"
        if re.search(r"anti[- ]radiation", low):
            return "反辐射导弹"
        if "hypersonic" in low and re.search(r"mach\s*([5-9]|1[0-9])", low) \
                and default_cn in ("弹道导弹", "巡航导弹", "地地导弹", "高超声速导弹"):
            return "高超声速导弹"
        if re.search(r"anti[- ]ballistic|exoatmospheric|midcourse intercept", low) and default_cn not in ("防空导弹",):
            return "反导拦截弹"
        return default_cn
    if level == "aircraft":
        if re.search(r"helicopter|rotorcraft", low):
            if re.search(r"attack helicopter|gunship", low):
                return "武装直升机"
            if re.search(r"transport helicopter", low):
                return "运输直升机"
            if re.search(r"utility helicopter", low):
                return "通用直升机"
            return "军用直升机"
        if re.search(r"unmanned combat|\bUCAV\b|combat drone|unmanned aerial vehicle", low):
            return "察打一体无人机"
        if re.search(r"attack aircraft|ground[- ]attack|close air support|counter-?insurgency aircraft", low):
            return "攻击机"
        if re.search(r"bomber", low):
            return "战略轰炸机" if re.search(r"strategic|nuclear", low) else "轰炸机"
        if re.search(r"fighter", low):
            if re.search(r"multi-?role|multirole", low):
                return "多用途战斗机"
            if re.search(r"air superiority", low):
                return "制空战斗机"
            if re.search(r"interceptor", low):
                return "截击机"
            if re.search(r"stealth|low[- ]observable", low):
                return "隐身战斗机"
            return "战斗机"
        if re.search(r"transport", low):
            return "战略运输机" if re.search(r"strategic|heavy transport", low) else "战术运输机"
        return default_cn
    if level == "ship":
        if re.search(r"submarine", low):
            if re.search(r"ballistic missile submarine|\bSSBN\b", low):
                return "弹道导弹核潜艇"
            if re.search(r"attack submarine|\bSSN\b", low):
                return "攻击核潜艇"
            if "nuclear" in low:
                return "核潜艇"
            return "常规潜艇"
        if re.search(r"aircraft carrier", low):
            return "核动力航空母舰" if "nuclear" in low else "航空母舰"
        if re.search(r"amphibious assault|landing helicopter|helicopter carrier", low):
            return "两栖攻击舰"
        if re.search(r"cruiser", low):
            return "导弹巡洋舰"
        if re.search(r"destroyer", low):
            return "导弹驱逐舰"
        if re.search(r"frigate", low):
            return "护卫舰"
        if re.search(r"corvette", low):
            return "轻型护卫舰"
        return default_cn
    if level == "tank":
        if re.search(r"infantry fighting vehicle|\bIFV\b", low):
            return "步兵战车"
        if re.search(r"self[- ]propelled (?:howitzer|artillery|gun)", low):
            return "自行榴弹炮" if "howitzer" in low else "自行火炮"
        if re.search(r"armou?red personnel carrier|\bAPC\b", low):
            return "装甲输送车"
        if re.search(r"tank destroyer", low):
            return "坦克歼击车"
        if re.search(r"multiple rocket|\bMLRS\b", low):
            return "多管火箭炮"
        if re.search(r"main battle tank", low):
            return "主战坦克"
        if re.search(r"light tank", low):
            return "轻型坦克"
        return default_cn
    return default_cn


def gen_phrase(level: str, year) -> str:
    if not year:
        return ""
    for bound, phrase in GEN_BY_LEVEL[level]:
        if year <= bound:
            return phrase
    return ""


DISAMBIG = re.compile(r"\s*[（(](?:导弹|飛彈|飞弹|飞机|飛機|战斗机|坦克|舰|艦|武器|missile|aircraft|tank|ship|weapon|disambiguation)[)）]\s*$", re.I)


def clean_name(text: str) -> str:
    return DISAMBIG.sub("", (text or "").strip()).strip()


def build_summary(level, cat_cn, country, year, extract, facts, seed=""):
    """自撰 40-70 字中文摘要：国别 + 类别 + 服役年 + 代际 + 用途 + 关键特征（按 seed 变体）。"""
    use = USE_BY_CAT.get(cat_cn, "承担相应作战任务")
    head = (country or "") + cat_cn
    clauses = []
    if year:
        clauses.append(f"{year}年服役")
    g = gen_phrase(level, year)
    if g:
        clauses.append(g)
    if int(hashlib.md5((seed or cat_cn).encode("utf-8")).hexdigest(), 16) % 2:
        clauses.append(use)
    else:
        clauses.insert(1 if year else 0, use)
    clauses.extend(facts)
    body = head + "，" + "，".join(clauses) + "。"

    def rebuild(cs):
        return head + "，" + "，".join(cs) + "。"

    pool = list(EXTRA_POOL.get(level, []))
    if pool:
        rot = int(hashlib.md5(seed.encode("utf-8")).hexdigest(), 16) % len(pool)
        pool = pool[rot:] + pool[:rot]
    while len(body) < 40 and pool:
        clauses.append(pool.pop(0))
        body = rebuild(clauses)
    while len(body) > 70 and len(clauses) > 2:
        clauses.pop()
        body = rebuild(clauses)
    if len(body) > 70:
        body = body[:69] + "。"
    return body


def _is_span(hay, needle):
    n = len(needle)
    for i in range(len(hay) - n + 1):
        if hay[i:i + n] == needle:
            return True
    return False


def pick_source(level, title, extract, sources):
    """信源判定：型号名必须作为完整词序列出现，避免子串误配。"""
    k = norm_key(title)
    ktoks = k.split()
    if level == "missile" and ktoks:
        csis = sources.get("csis", {})
        best = []
        for ck, url in csis.items():
            ctoks = ck.split()
            if len(ck) >= 5 and len(ctoks) <= len(ktoks) and _is_span(ktoks, ctoks):
                best.append((ck, url))
        if not best:
            # 定义句扫描（NATO 代号/别名，如 'SS-26 Stone'），限前 220 字且整词匹配
            lead_toks = norm_key(extract[:220]).split()
            for ck, url in csis.items():
                ctoks = ck.split()
                if len(ck) >= 7 and len(ctoks) >= 2 and len(ctoks) <= len(lead_toks)                         and _is_span(lead_toks, ctoks):
                    best.append((ck, url))
        if best:
            best.sort(key=lambda x: -len(x[0]))
            return best[0][1], "high"
    if ktoks:
        gs = []
        for ck, url in sources.get("gs", {}).items():
            if len(ck) < 6:
                continue
            ctoks = ck.split()
            if ck == k:
                gs.append((ck, url))
            elif len(ctoks) >= 2 and len(ctoks) <= len(ktoks) and _is_span(ktoks, ctoks):
                gs.append((ck, url))
        if gs:
            gs.sort(key=lambda x: -len(x[0]))
            return gs[0][1], "high"
    return None, "medium"


# ---------------------------------------------------------------- 主流程
def fetch(levels):
    print("== 1/4 采集分类成员（递归下钻）==")
    cats = harvest_categories(levels)
    print("== 2/4 采集信源索引 ==")
    sources = harvest_sources()
    (CACHE / "_sources.json").write_text(json.dumps(sources, ensure_ascii=False), encoding="utf-8")
    print("== 3/4 采集页面摘要 ==")
    all_titles = sorted({t for _lv, m in cats.items() for t in m})
    print(f"  候选页面 {len(all_titles)}")
    pages = harvest_pages(all_titles)
    page_cats = harvest_page_categories(all_titles)
    for t, cat_list in page_cats.items():
        if t in pages:
            pages[t]["cats"] = cat_list
    (CACHE / "_pages.json").write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
    print("== 4/4 中文标题转简体 ==")
    zh_titles = sorted({p["zh"] for p in pages.values() if p.get("zh")})
    zh_map = convert_zh(zh_titles)
    (CACHE / "_zh.json").write_text(json.dumps(zh_map, ensure_ascii=False), encoding="utf-8")
    (CACHE / "_cats.json").write_text(json.dumps(cats, ensure_ascii=False), encoding="utf-8")
    print(f"完成：{len(all_titles)} 候选，{len(pages)} 有摘要，中文标题 {len(zh_map)}；"
          f"请求 {STATS['requests']}，缓存命中 {STATS['cache_hits']}，429 {STATS['http429']}，"
          f"重试 {STATS['retries']}，失败 {STATS['errors']}")


def load_artifacts():
    def rd(n):
        p = CACHE / n
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return rd("_cats.json"), rd("_pages.json"), rd("_sources.json"), rd("_zh.json")


def build_records(levels, quota):
    cats, pages, sources, zh_map = load_artifacts()
    per_level = {k: [] for k in ("missile", "aircraft", "ship", "tank")}
    for level, members in cats.items():
        if levels and level not in levels:
            continue
        for title, meta in members.items():
            p = pages.get(title)
            if not p:
                continue
            extract = p.get("extract") or ""
            if len(extract) < 90:
                continue
            if is_generic_concept(title) or is_junk_page(title):
                continue
            cat_cn = fine_category(level, meta["default_cn"], title, extract)
            country = country_from_cats(p.get("cats")) or detect_country(extract)
            year, year_src = detect_year(extract)
            facts = detect_features(extract)
            zh_title = t2s(zh_map.get(p["zh"]) or p["zh"]) if p.get("zh") else None
            name = clean_name(zh_title) if zh_title else title
            if not name:
                continue
            if any(k in name for k in JUNK_CN):
                continue
            summary = build_summary(level, cat_cn, country, year, extract, facts, seed=title)
            src_url, src_level = pick_source(level, title, extract, sources)
            score = meta["prio"] * 10
            if "class" in title.lower():
                score += 14
            if level == "ship" and INDIVIDUAL_SHIP.match(title) and "class" not in title.lower():
                score -= 22
            if country:
                score += 8
            if year:
                score += 6
            if zh_title:
                score += 7
            if src_level == "high":
                score += 10
            score += min(len(extract), 1200) / 200.0
            per_level[level].append({
                "name": name, "alias": clean_name(title), "category": cat_cn, "category_level": level,
                "country": country or "未知", "origin": country or "未知", "service_year": year,
                "summary": summary, "source_url": src_url or p["url"],
                "source_level": src_level, "score": score, "extract_len": len(extract),
                "facts": facts, "year_src": year_src, "cats": meta["cats"],
            })
    records = []
    for level, items in per_level.items():
        items.sort(key=lambda r: -r["score"])
        need = quota.get(level, 999)
        alloc = allocate(level, need, {r["category"] for r in items})
        seen, keep, used = set(), [], {}
        leftovers = []
        for r in items:
            key = norm_key(r["alias"])
            if key in seen:
                continue
            seen.add(key)
            if len(keep) < need and used.get(r["category"], 0) < alloc.get(r["category"], 1):
                keep.append(r)
                used[r["category"]] = used.get(r["category"], 0) + 1
            else:
                leftovers.append(r)
        for r in leftovers:
            if len(keep) >= need:
                break
            keep.append(r)
            used[r["category"]] = used.get(r["category"], 0) + 1
        keep.sort(key=lambda r: -r["score"])
        records += keep
        print(f"  {level:9s} 可用 {len(items):4d} → 取 {len(keep)}  分布 "
              + ", ".join(f"{k}{v}" for k, v in sorted(used.items(), key=lambda x: -x[1])[:8]))
    return records


def upsert(records, dry_run=False):
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    existing = [dict(r) for r in conn.execute("SELECT * FROM weapon_models")]
    by_name = {r["name"]: r for r in existing}
    by_alias = {}
    alias_keys = {}
    for r in existing:
        for k in ((r.get("alias") or ""), (r.get("name") or "").split()[0] if r.get("name") else ""):
            if not k:
                continue
            nk = norm_key(k)
            by_alias.setdefault(nk, r)
            if len(nk) >= 4:
                alias_keys.setdefault(nk, r)

    def match_existing(rec):
        hit = by_name.get(rec["name"]) or by_alias.get(norm_key(rec["alias"])) or by_alias.get(norm_key(rec["name"]))
        if hit:
            return hit
        probe = [norm_key(rec["alias"]), norm_key(rec["name"])]
        for nk, row in alias_keys.items():
            toks = nk.split()
            for text in probe:
                tt = text.split()
                if len(toks) <= len(tt) and _is_span(tt, toks):
                    return row
        return None
    created = patched = skipped = 0
    now = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    log = []
    seen_names = set()
    for rec in records:
        if rec["name"] in seen_names:
            skipped += 1
            continue
        seen_names.add(rec["name"])
        target = match_existing(rec)
        if target:
            try:
                mine = json.loads(target.get("meta") or "{}").get("source") == "catalog_scraper"
            except Exception:
                mine = False
            fields = {}
            for f in ("service_year", "summary", "source_url", "source_level", "country",
                      "origin", "category", "alias"):
                cur_v, new_v = target.get(f), rec.get(f)
                if new_v in (None, "", 0):
                    continue
                if mine and cur_v != new_v:
                    fields[f] = new_v
                elif cur_v in (None, ""):
                    fields[f] = new_v
            if mine and target.get("category_level") != rec["category_level"]:
                fields["category_level"] = rec["category_level"]
            elif not mine and target.get("category_level") in (None, ""):
                fields["category_level"] = rec["category_level"]
            if fields and not dry_run:
                sets = ", ".join(f"{k}=?" for k in fields)
                conn.execute(f"UPDATE weapon_models SET {sets} WHERE id=?",
                             list(fields.values()) + [target["id"]])
                patched += 1
                log.append(("patch", target["name"], list(fields)))
            else:
                skipped += 1
            continue
        wid = "wm_" + hashlib.md5(rec["name"].encode("utf-8")).hexdigest()[:12]
        meta = {"kw": rec["alias"], "source": "catalog_scraper", "cats": rec["cats"][:3],
                "facts": rec["facts"], "year_src": rec["year_src"], "src_level": rec["source_level"]}
        if not dry_run:
            conn.execute(
                "INSERT OR IGNORE INTO weapon_models"
                "(id,name,alias,category,country,docs_count,parts_count,meta,created_at,params,"
                "category_level,source_level,source_url,service_year,origin,summary)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (wid, rec["name"], rec["alias"], rec["category"], rec["country"], 0, 0,
                 json.dumps(meta, ensure_ascii=False), now, None, rec["category_level"],
                 rec["source_level"], rec["source_url"], rec["service_year"], rec["origin"],
                 rec["summary"]))
        created += 1
    if not dry_run:
        conn.commit()
    conn.close()
    return created, patched, skipped, log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "load", "report", "prune", "refresh"])
    ap.add_argument("--level", default="")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--quota", default="missile:190,aircraft:185,ship:176,tank:88")
    args = ap.parse_args()
    levels = {x.strip() for x in args.level.split(",") if x.strip()} or None
    quota = {}
    for part in args.quota.split(","):
        k, v = part.split(":")
        quota[k.strip()] = int(v)
    if args.cmd == "fetch":
        fetch(levels)
    elif args.cmd == "load":
        recs = build_records(levels, quota)
        created, patched, skipped, log = upsert(recs, args.dry_run)
        print(f"新增 {created}，补字段 {patched}，已存在跳过 {skipped}")
        for item in log[:25]:
            print("  patch:", item[1], item[2])
    elif args.cmd == "refresh":
        recs = build_records(None, {k: 100000 for k in ("missile", "aircraft", "ship", "tank")})
        by = {}
        for r in recs:
            by.setdefault(r["name"], r)
            by.setdefault("A:" + norm_key(r["alias"]), r)
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        rows = [dict(r) for r in conn.execute("SELECT * FROM weapon_models")]
        n = 0
        for row in rows:
            try:
                src = json.loads(row.get("meta") or "{}")
            except Exception:
                src = {}
            if src.get("source") != "catalog_scraper":
                continue
            rec = by.get(row["name"]) or by.get("A:" + norm_key(row.get("alias") or ""))
            if not rec:
                continue
            fields = {f: rec[f] for f in ("category", "country", "origin", "summary",
                                          "source_url", "source_level", "category_level", "alias")
                      if rec.get(f) not in (None, "") and row.get(f) != rec[f]}
            if rec.get("service_year") != row.get("service_year"):
                fields["service_year"] = rec.get("service_year")
            if fields:
                sets = ", ".join(f"{k}=?" for k in fields)
                conn.execute(f"UPDATE weapon_models SET {sets} WHERE id=?", list(fields.values()) + [row["id"]])
                n += 1
        conn.commit()
        print(f"回填自建行 {n} 条")
        conn.close()
    elif args.cmd == "prune":
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute("SELECT id,name,alias,meta FROM weapon_models").fetchall()
        gone = 0
        for wid, name, alias, meta in rows:
            src = {}
            try:
                src = json.loads(meta or "{}")
            except Exception:
                src = {}
            if src.get("source") != "catalog_scraper":
                continue
            cn_only = not re.search(r"[A-Za-z]", name or "")
            bad = is_generic_concept(alias) or is_junk_page(alias)
            if cn_only and (is_generic_concept(name) or any(k in (name or "") for k in JUNK_CN)):
                bad = True
            if bad:
                conn.execute("DELETE FROM weapon_models WHERE id=?", (wid,))
                gone += 1
                print("  prune:", name)
        conn.commit()
        print(f"清理自建概念页 {gone} 条；剩余 "
              f"{conn.execute('SELECT COUNT(*) FROM weapon_models').fetchone()[0]} 条")
        conn.close()
    else:
        conn = sqlite3.connect(DB_PATH)
        print("总计:", conn.execute("SELECT COUNT(*) FROM weapon_models").fetchone()[0])
        for row in conn.execute("SELECT category_level, COUNT(*) FROM weapon_models GROUP BY 1 ORDER BY 2 DESC"):
            print("  级别", row[0], row[1])
        for row in conn.execute("SELECT source_level, COUNT(*) FROM weapon_models GROUP BY 1"):
            print("  信源", row[0], row[1])


if __name__ == "__main__":
    main()
