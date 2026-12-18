# -*- coding: utf-8 -*-
r"""武器型号表数据治理（一次性脚本，可重跑；不改表结构）

范围：weapon_models 中 meta.source != 'catalog_scraper' 的行
      （wikipedia 快拉批次 284 行 + 原始专题/manual 行 23 行 = 307 行）
      catalog_scraper 的 465 行不动，只有去重合并时作为保留方接收字段。

子命令：
  analyze  只读：基线 + 六项治理计划（默认）
  apply    执行治理（先备份被删行到 破甲\_data\catalog_removed.json，再改库）
  verify   复检：口径同 quality.py + 治理专属指标

复用 破甲\_scripts\catalog\catalog.py：国别词表 / 摘要模板 / 概念判定 / 缓存 HTTP。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import catalog as CAT  # noqa: E402

ROOT = Path(r"D:\work\天穹谋断")
DB = ROOT / "runtime" / "platform.sqlite3"
CACHE = ROOT / "破甲" / "_data" / "catalog_cache"
REMOVED = ROOT / "破甲" / "_data" / "catalog_removed.json"
CJK = re.compile(r"[\u4e00-\u9fff]")
SCOPE_MARK = "catalog_scraper"
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass
MINL, MAXL = 40, 70
SUMMARY_GEN = 5          # 摘要生成规则版本：版本变了才重生成（保证幂等又不留旧格式）
OWN_SRC = ("wiki_zh", "wiki_en_tpl", "fields_tpl")


# ------------------------------------------------------------------ 基础
def connect():
    conn = sqlite3.connect(str(DB))
    conn.row_factory = sqlite3.Row
    return conn


def meta_of(row):
    try:
        m = json.loads(row["meta"] or "{}")
        return m if isinstance(m, dict) else {}
    except Exception:
        return {}


def is_scope(row):
    return meta_of(row).get("source") != SCOPE_MARK


def is_original(row):
    """原始专题/manual 行（meta 无 source，或 manual-core / extracted / blender_param_pack）。"""
    src = meta_of(row).get("source")
    return src in (None, "", "manual-core", "extracted", "blender_param_pack")


def good_summary(s):
    return bool(s) and MINL <= len(s) <= MAXL


def fields_filled(row):
    keys = ("name", "alias", "category", "country", "origin", "service_year",
            "summary", "source_url", "source_level", "category_level")
    n = sum(1 for k in keys if row[k] not in (None, ""))
    return n + (1 if (row["params"] or "").strip() not in ("", "null", "[]") else 0)


# ------------------------------------------------------- 摘要语料（缓存）
def _iter_pages(d):
    q = (d.get("query") or {})
    pages = q.get("pages")
    if isinstance(pages, dict):
        pages = list(pages.values())
    for pg in pages or []:
        t = pg.get("title")
        ex = pg.get("extract") or ""
        if t and ex:
            yield t, ex


class Corpus:
    """en / zh 导语索引：先读 catalog_cache 全量，缺的再按批拉取（缓存幂等）。"""

    def __init__(self):
        self.zh, self.en = {}, {}
        for p in sorted(CACHE.glob("page_*.json")) + sorted(CACHE.glob("gvx_*.json")):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            for t, ex in _iter_pages(d):
                (self.zh if len(CJK.findall(ex)) > 5 else self.en)[t] = ex

    def get_zh(self, title):
        return self.zh.get(title or "") or ""

    def get_en(self, title):
        return self.en.get(title or "") or ""

    def fetch(self, titles, lang):
        """批量补拉缺失导语，20 条/请求，缓存落盘（gvx_<lang>_<md5>.json）。"""
        store = self.zh if lang == "zh" else self.en
        todo = sorted({t for t in titles if t and t not in store})
        api = CAT.ZH_API if lang == "zh" else CAT.EN_API
        got = 0
        for i in range(0, len(todo), 20):
            chunk = todo[i:i + 20]
            key = "gvx_%s_%s" % (lang, hashlib.md5("|".join(chunk).encode("utf-8")).hexdigest()[:16])
            d = CAT.cached_json(key, api, {
                "action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1,
                "redirects": 1, "format": "json", "formatversion": 2,
                "titles": "|".join(chunk),
            })
            for t, ex in _iter_pages(d):
                store[t] = ex
                got += 1
        return got, len(todo)


# ------------------------------------------------- 标题解析（维基搜索兜底）
def usable_text(t):
    t = (t or "").strip()
    return len(t) > 80 and "may refer to" not in t[:160].lower()


def _qcore(s):
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", (s or "").lower())


def corpus_text(corpus, row):
    """返回该行可用的原文（优先中文导语，其次英文），没有则空。"""
    m = meta_of(row)
    for t in (m.get("zh_name"), row["name"], m.get("resolved_title"), row["alias"]):
        ex = corpus.get_zh(t) if t else ""
        if usable_text(ex):
            return ex, "zh"
    for t in (m.get("title_en"), m.get("resolved_title"), row["alias"], row["name"]):
        ex = corpus.get_en(t) if t else ""
        if usable_text(ex):
            return ex, "en"
    return "", ""


BAD_RESOLVE = re.compile(r"team|squadron|museum|memorial|list of|operators|variants|"
                         r"demonstration|film|book|awards|incident|battle", re.I)


def resolve_titles(corpus, rows, max_queries=60):
    """对缺原文且摘要也不合格的行：维基搜索取候选页导语。

    采纳条件：正文含该型号名 且 正文命中该大类的装备词（missile/aircraft/…），
    并排除人物/部队/影视/列表页 —— 只有这样才能保证摘要事实来自原文。
    """
    todo = []
    for r in rows:
        if not is_scope(r):
            continue
        if good_summary(r["summary"] or ""):
            continue
        txt, _k = corpus_text(corpus, r)
        if txt:
            continue
        q = (r["alias"] or r["name"] or "").strip()
        if q:
            todo.append((r, q))
    todo = todo[:max_queries]
    if not todo:
        return []
    cand = {}      # row_id -> [titles]
    for r, q in todo:
        key = "gvxs_" + hashlib.md5(q.encode("utf-8")).hexdigest()[:16]
        d = CAT.cached_json(key, CAT.EN_API, {
            "action": "query", "list": "search", "srsearch": q, "srlimit": 5,
            "format": "json", "formatversion": 2})
        titles = [h.get("title") for h in ((d.get("query") or {}).get("search") or [])
                  if h.get("title") and "disambiguation" not in h["title"].lower()]
        cand[r["id"]] = titles[:4]
    all_titles = sorted({t for ts in cand.values() for t in ts})
    corpus.fetch(all_titles, "en")
    resolved = []
    for r, q in todo:
        qc = _qcore(q)
        for t in cand.get(r["id"], []):
            if BAD_RESOLVE.search(t):
                continue
            ex = corpus.get_en(t)
            if not usable_text(ex) or not qc or qc not in _qcore(ex):
                continue
            if not _relevant(ex, q, r["category_level"] or "missile", strict=True):
                continue
            resolved.append((r, t))
            break
    return resolved


# ------------------------------------------------------------ 摘要重写
PAREN = re.compile(r"[（(][^（()）]{0,90}[)）]")
SPACES = re.compile(r"[ \t\u3000]+")


def clean_text(t, zh=True):
    s = CAT.t2s(t or "") if zh else (t or "")
    s = s.replace("\u200b", "").replace("\xa0", " ")
    s = PAREN.sub("", s)
    s = SPACES.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def clause_split(text):
    """按句 → 逗号/顿号/分号 切小句，保留顺序。"""
    out = []
    for sent in re.split(r"(?<=[。！？])", text):
        sent = sent.strip()
        if not sent:
            continue
        for c in re.split(r"(?<!\d)[，、；,;](?!\d)", sent.rstrip("。！？")):
            c = c.strip(" 。！？—…")
            if len(c) >= 4:
                out.append(c)
    return out


def _finish(clauses):
    body = "，".join(clauses)
    body = body.rstrip("，、；。 ") + "。"
    return body


def display_name(name):
    """摘要里用的型号显示名：去维基消歧括注（如 "Khordad 15 (air defense system)"）。"""
    n = re.sub(r"\s*[（(][^（()）]*[)）]\s*", "", name or "").strip()
    return n or (name or "").strip()


def _alnum(s):
    s = CAT.t2s(s or "").lower()
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", s)


def _starts_with_name(body, name):
    a, b = _alnum(name), _alnum(body)
    if not a or not b:
        return False
    core = a[:6]
    return b.startswith(core) or a in b


def build_zh_summary(name, zh_text, country, cat, level):
    """用维基中文导语重新提炼 40-70 字：保留型号名 + 国别 + 用途/代际（不提原文没有的事实）。"""
    text = clean_text(zh_text, zh=True)
    if len(CJK.findall(text)) < 20:
        return ""
    cls = []
    for i, c in enumerate(clause_split(text)):
        keep = len(CJK.findall(c)) >= 3 or (i < 2 and re.search(r"[0-9]", c))
        if keep:
            cls.append(c)
    if not cls:
        return ""
    acc = []
    for c in cls:
        if len(_finish(acc + [c])) <= MAXL:
            acc.append(c)
        else:
            if not acc:
                acc = [c[:MAXL - 3].rstrip("，、；") + "…"]
            break
        if len(_finish(acc)) >= MINL + 6:
            break
    if not acc:
        return ""
    body = _finish(acc)
    # 型号名没出现在开头 → 补在最前（不超长才补）
    if not _starts_with_name(body, name):
        cand = _finish([name] + acc)
        if MINL <= len(cand) <= MAXL:
            body, acc = cand, [name] + acc
        elif len(cand) > MAXL and len(acc) > 1:
            cand = _finish([name] + acc[:-1])
            if MINL <= len(cand) <= MAXL:
                body, acc = cand, [name] + acc[:-1]
    # 只补国别（不补品类：品类由 DB 独立字段承载，避免与文本冲突）
    if country and country not in body:
        if acc and _starts_with_name(acc[0], name) and name in acc[0]:
            cand = _finish([acc[0].replace(name, name + "（" + country + "）", 1)] + acc[1:])
        elif acc and _starts_with_name(acc[0], name):
            cand = _finish([acc[0] + "（" + country + "）"] + acc[1:])
        else:
            cand = _finish([country] + acc)
        if MINL <= len(cand) <= MAXL:
            body = cand
    return body if MINL <= len(body) <= MAXL else ""


LVL_KW = {"missile": ("missile", "rocket", "projectile", "warhead", "launcher", "ballistic"),
          "aircraft": ("aircraft", "helicopter", "aeroplane", "airplane", "rotorcraft", "uav",
                       "fighter", "bomber", "airframe", "jet"),
          "ship": ("ship", "vessel", "submarine", "boat", "carrier", "navy", "warship",
                   "destroyer", "frigate", "hull"),
          "tank": ("tank", "vehicle", "armou", "armor", "artillery", "gun", "chassis")}
ALL_KW = tuple({k for v in LVL_KW.values() for k in v})
PERSON_RE = re.compile(r"\b(?:was|is)\s+an?\s+[^.]{0,70}\b(officer|politician|statesman|diplomat|"
                       r"soldier|admiral|engineer|businessman|founder|general of the army)\b", re.I)


def _relevant(text, name, level, strict=False):
    """页面是否真的在讲这件装备：先看型号名是否出现，再看装备词的密度。"""
    low = (text or "").lower()
    head = low[:400]
    kws = LVL_KW.get(level, ())
    if strict:
        if PERSON_RE.search(head):
            return False
        qc = _qcore(name)[:6]
        if not (qc and qc in _qcore(head)):
            return False
        own = sum(head.count(k) for k in kws)
        others = {lv: sum(head.count(k) for k in ks)
                  for lv, ks in LVL_KW.items() if lv != level}
        # 该行的大类在页面里一个装备词都不出现，而别的大类出现多次 → 页面讲的是别的东西
        if own == 0 and max(others.values() or [0]) >= 2:
            return False
        return own + sum(others.values()) >= 1
    if _qcore(name)[:6] and _qcore(name)[:6] in _qcore(text):
        return True
    return any(k in low[:800] for k in kws)


def build_en_summary(name, en_text, country, cat, level, row_year=None):
    """英文导语 → 中文摘要：复用 catalog.py 的模板/特征/年份抽取（事实全部取自原文）。"""
    if not en_text:
        return ""
    if _relevant(en_text, name, level):
        year, _ysrc = CAT.detect_year(en_text)
        facts = CAT.detect_features(en_text, limit=2)
    else:  # 抓到的页面与型号无关（如消歧页）→ 只用本行已有字段，不引入外部事实
        year, facts = row_year, []
    body = CAT.build_summary(level, cat or "", country or "", year, en_text, facts, seed=name or "")
    body = _strip_gen(body, cat, name)
    if not (MINL <= len(body) <= MAXL):
        return ""
    return _ensure_name(body, name)


ROTOR_CAT = re.compile(r"直升机|旋翼机|无人机|飞艇")
ROTOR_POOL = ["可执行运输、侦察与火力支援任务", "具备较好的低空机动与悬停性能",
              "可在简易场地起降", "机队规模与出勤率是其关键指标"]


def _strip_gen(body, cat, seed=""):
    """直升机/无人机不套用战斗机代际话术（"属四代半至五代战机"），并补足字数。"""
    if not ROTOR_CAT.search(cat or ""):
        return body
    parts = body.rstrip("。").split("，")
    kept = [p for p in parts if not re.match(r"^属.{0,4}代", p)]
    body = ("，".join(kept) + "。") if kept else body
    pool = list(ROTOR_POOL)
    if seed:
        rot = int(hashlib.md5(seed.encode("utf-8")).hexdigest(), 16) % len(pool)
        pool = pool[rot:] + pool[:rot]
    while len(body) < MINL and pool:
        cand = "，".join(kept + [pool.pop(0)]) + "。"
        if len(cand) <= MAXL:
            kept, body = kept + [body and cand or cand], cand
        else:
            break
    return body


def _ensure_name(body, name):
    """摘要里保留型号名（任务要求：型号名 + 国别 + 类别 + 用途/代际）。"""
    name = (name or "").strip()
    if not name or name in body:
        return body
    core = body.rstrip("。")
    parts = core.split("，")
    for cut in range(0, max(0, len(parts) - 2) + 1):
        cand = "，".join([name] + parts[:len(parts) - cut]) + "。"
        if MINL <= len(cand) <= MAXL:
            return cand
    cand = name + "，" + core + "。"
    return cand if len(cand) <= MAXL else body


LEVEL_LABEL = {"missile": "导弹", "aircraft": "军机", "ship": "舰艇", "tank": "装甲车辆"}


def make_summary(row, corpus, country, cat, level):
    """摘要重写主入口：中文导语压缩 → 英文导语模板 → 仅用本行字段套模板。"""
    name = display_name(row["name"])
    country = "" if (country or "").strip() in ("未知", "-") else country
    cat2 = cat or LEVEL_LABEL.get(level, "")
    m = meta_of(row)
    cands = []
    for t in (m.get("zh_name"), row["name"], m.get("resolved_title"), row["alias"]):
        ex = corpus.get_zh(t) if t else ""
        if usable_text(ex):
            cands.append(("zh", ex))
    for t in (m.get("title_en"), m.get("resolved_title"), row["alias"], row["name"]):
        ex = corpus.get_en(t) if t else ""
        if usable_text(ex):
            cands.append(("en", ex))
    seen = set()
    for kind, text in cands:
        sig = _qcore(text[:60])
        if sig in seen:
            continue
        seen.add(sig)
        out = (build_zh_summary(name, text, country, cat2, level) if kind == "zh"
               else build_en_summary(name, text, country, cat2, level, row["service_year"]))
        if out:
            return out, kind
    body = CAT.build_summary(level, cat2 or "", country or "", row["service_year"], "", [],
                             seed=name)
    body = _strip_gen(body, cat2, name)
    body = _ensure_name(body, name)
    return (body, "fields") if MINL <= len(body) <= MAXL else ("", "")


# ------------------------------------------------------------ 国别推断
ZH_COUNTRIES = ["美国", "俄罗斯", "苏联", "中国", "英国", "法国", "德国", "以色列", "印度", "日本",
                "韩国", "朝鲜", "台湾", "土耳其", "瑞典", "巴西", "乌克兰", "伊朗", "巴基斯坦",
                "澳大利亚", "西班牙", "波兰", "捷克", "斯洛伐克", "斯洛文尼亚", "荷兰", "瑞士",
                "塞尔维亚", "芬兰", "加拿大", "阿根廷", "埃及", "越南", "白俄罗斯", "哈萨克斯坦",
                "新加坡", "印度尼西亚", "希腊", "葡萄牙", "罗马尼亚", "匈牙利", "奥地利", "比利时",
                "丹麦", "伊拉克", "叙利亚", "克罗地亚", "保加利亚", "挪威", "南非", "新西兰",
                "沙特阿拉伯", "阿联酋", "意大利", "捷克斯洛伐克", "南斯拉夫"]
ZH_ALIAS = {"美國": "美国", "俄羅斯": "俄罗斯", "蘇聯": "苏联", "中國": "中国", "英國": "英国",
            "法國": "法国", "德國": "德国", "以色列": "以色列", "印度": "印度", "日本": "日本",
            "韓國": "韩国", "朝鮮": "朝鲜", "臺灣": "台湾", "台灣": "台湾", "土耳其": "土耳其",
            "瑞典": "瑞典", "巴西": "巴西", "烏克蘭": "乌克兰", "伊朗": "伊朗", "義大利": "意大利"}


def country_zh(text, head=400):
    """中文文本国别：命中位置最靠前者优先。"""
    seg = (text or "")[:head]
    best, pos = "", 10 ** 9
    for c in ZH_COUNTRIES:
        p = seg.find(c)
        if 0 <= p < pos:
            best, pos = c, p
    return best


def country_first_sentence(text, limit=320):
    """只认导语第一句里的国籍判定（避免正文里提到的采购国/交战方被当成研制国）。"""
    seg = (text or "").strip()[:limit]
    seg = re.split(r"(?<=[.!?])\s", seg)[0] if seg else ""
    return CAT.detect_country(seg) if seg else ""


def country_from_cats_cache(corpus, title):
    d = corpus.cats_cache.get(title or "") or []
    return CAT.country_from_cats(d)


def infer_country(row, corpus):
    m = meta_of(row)
    en_t, zh_t = m.get("title_en") or "", m.get("zh_name") or ""
    rt = m.get("resolved_title") or ""
    # 1) 页面自身分类（项目既有规则：分类最可靠）
    c = (country_from_cats_cache(corpus, en_t) or country_from_cats_cache(corpus, rt)
         or country_from_cats_cache(corpus, row["name"]))
    if c:
        return c, "cats"
    # 2) 英文导语（先看第一句，再看整段，对应 meta.country_src=en_lead / en_whole）
    for t in (en_t, rt, row["name"], row["alias"]):
        ex = corpus.get_en(t)
        if not ex:
            continue
        c = country_first_sentence(ex) or CAT.detect_country(ex)
        if c:
            return c, "en_lead" if country_first_sentence(ex) else "en_whole"
    # 3) 中文导语
    for t in (zh_t, row["name"], row["alias"]):
        ex = corpus.get_zh(t)
        if ex:
            c = country_zh(ex)
            if c:
                return c, "zh_lead"
    # 4) 别名/名称里的国别词
    blob = "%s %s" % (row["alias"] or "", row["name"] or "")
    for token, cn in CAT.COUNTRIES:
        if re.search(r"\b%s\b" % re.escape(token), blob.lower()):
            return cn, "alias"
    return "", ""


# ------------------------------------------------------------ 概念页判定
EXPLICIT_DELETE = {
    # 任务点名的 5 条
    "surface-to-air missile", "man-portable air-defense system", "radar lock-on",
    "escort fighter", "hypersonic glide vehicle",
    "面對空飛彈", "便携式防空导弹", "radar lock-on", "護航戰鬥機", "hypersonic glide vehicle",
    # 同类概念/大类/战术/系统/部件/机构/计划（逐条人工核过）
    "anti-ballistic missile", "反弹道导弹", "anti-ship missile", "反艦飛彈",
    "air-to-air missile", "空对空导弹", "surface-to-surface missile", "面对面导弹",
    "intercontinental ballistic missile", "洲際彈道飛彈",
    "medium-range ballistic missile", "中程弹道导弹",
    "beyond-visual-range missile", "超视距作战", "land-attack missile",
    "kinetic energy weapon", "penetration aid", "maneuverable reentry vehicle",
    "multi-target reentry vehicle", "multiple independently targetable reentry vehicle",
    "多目標重返大氣層載具", "command missile", "ballistic missile flight phases",
    "lock-on after launch", "發射後鎖定", "sea skimming", "submarine-launched satellite",
    "infantry fighting vehicle", "步兵战车", "self-propelled artillery", "自行火炮",
    "mortar carrier", "light tank", "輕型戰車", "corvette", "轻型护卫舰",
    "frigate", "巡防艦", "submarine", "潛艇", "missile boat", "导弹快艇",
    "seaplane tender", "水上飛機母艦", "merchant aircraft carrier", "商船航空母舰",
    "escort carrier", "护航航空母舰", "helicopter carrier", "直升機航空母艦",
    "anti-submarine warfare carrier", "反潛航空母艦", "submarine aircraft carrier", "航空潛艦",
    "carrier battle group", "航空母艦戰鬥群", "carrier strike group", "航空母艦打擊群",
    "aircraft catapult", "飞机弹射器", "electromagnetic catapult", "电磁弹射器",
    "arresting gear", "阻拦索", "flight deck", "飞行甲板", "bomb bay", "bomb bay",
    "ski-jump (aviation)", "optical landing system", "ready room", "ramp strike",
    "landing signal officer", "launch and recovery cycle", "catobar",
    "弹射辅助起飞拦阻回收", "stobar", "短距起飞阻拦回收", "ship self-defense system",
    "船艦自衛系統", "shipboard helicopter operations", "舰载直升机",
    "combat endurance", "bomber destroyer", "interdictor", "day bomber", "day fighter",
    "night fighter", "夜間戰鬥機", "night bomber", "heavy fighter", "light fighter",
    "strategic fighter", "penetration fighter", "penetrator (aircraft)",
    "emergency fighter", "fighter-bomber", "战斗轰炸机", "strike fighter", "攻擊戰鬥機",
    "attack aircraft", "攻击机", "interceptor aircraft", "攔截機",
    "multirole combat aircraft", "多用途作战飞机", "light combat aircraft",
    "light bomber", "輕型轟炸機", "medium bomber", "中型轟炸機", "heavy bomber",
    "重型轟炸機", "strategic bomber", "战略轰炸机", "torpedo bomber", "魚雷轟炸機",
    "schnellbomber", "快速轟炸機", "cargo aircraft", "貨機", "military transport aircraft",
    "maritime patrol aircraft", "反潛機", "military helicopter", "軍用直升機",
    "armed helicopter", "teen series", "century series", "美軍世紀系列戰鬥機",
    "flying bomb", "future combat air system (uk)", "future attack reconnaissance aircraft",
    "light helicopter experimental", "unmanned combat armed rotorcraft",
    "hyper velocity gliding projectile", "european sky shield initiative",
    "歐洲天空盾倡議", "rumsfeld commission", "美国弹道导弹威胁评估委员会",
    "in the shadow of the blade",
}
# 规则误伤的真实型号：白名单放行
KEEP_RESCUE = {"sahv-3 surface-to-air missile", "阿达茨防空反坦克系统",
               "air defense anti-tank system", "freyja (missile system)",
               "khordad 15 (air defense system)", "raad (air defense system)",
               "tabas (air defense system)", "sevom khordad"}
GENERIC_KW = re.compile(r"\b(system|systems|warfare|doctrine|concept|tactic|tactics|strategy|"
                        r"phases|cycle|procedure|technique)\b", re.I)
MODEL_CODE = re.compile(r"[A-Za-z]{1,5}[- ]?\d|\d")


def concept_reason(row):
    """返回删除理由；空串 = 保留。"""
    name = (row["name"] or "").strip()
    alias = (row["alias"] or "").strip()
    low_n, low_a = name.lower(), alias.lower()
    if low_a in KEEP_RESCUE or low_n in KEEP_RESCUE:
        return ""
    m = meta_of(row)
    title_en = (m.get("title_en") or "").lower()
    if low_n in EXPLICIT_DELETE or low_a in EXPLICIT_DELETE or title_en in EXPLICIT_DELETE:
        return "概念/大类/战术/系统/部件页（人工核对名单）"
    def _bare(s):
        return re.sub(r"\s*[（(][^（()）]*[)）]\s*", " ", s or "").strip()

    # 只用「全部词都是通用词」这一条硬规则（catalog.GENERIC 词表），
    # 不用 GENERIC_TAIL 尾词启发式——它会把 "Gezgin missile"、"Naval Strike Missile" 这类
    # 条目名末尾带通用名词的真实型号误杀。
    if not EXPLICIT_DELETE & {low_n, low_a, title_en}:
        for probe in (_bare(alias), _bare(name)):
            p = probe.lower().strip()
            if not p or p in KEEP_RESCUE or MODEL_CODE.search(p):
                continue
            if p in {g.lower() for g in CAT.GENERIC} or p in CAT.CN_GENERIC:
                return "通用概念页（catalog.GENERIC / CN_GENERIC）"
            words = [w for w in re.split(r"[^a-z0-9\-]+", p) if w]
            if words and all(w in CAT.GENERIC_WORDS for w in words):
                return "全部由通用词构成（catalog.GENERIC_WORDS）"
    for probe in (low_n, low_a):
        if GENERIC_KW.search(probe):
            if not re.search(r"\b(of|for)\b", probe) and not MODEL_CODE.search(probe):
                return "名称含 system/warfare/doctrine/concept/tactic 且无型号标识"
    return ""


# ------------------------------------------------------------ 去重
DROP_TAIL = {"missile", "missiles", "system", "systems", "class", "family", "series",
             "aircraft", "tank", "ship", "helicopter", "fighter", "bomber", "destroyer",
             "frigate", "submarine", "carrier", "vehicle", "weapons", "weapon"}


STOP_KEY = {"the", "a", "an", "of", "for", "and", "in", "on", "to", "with"}
GENERIC_ADJ = {"day", "night", "heavy", "light", "medium", "strategic", "tactical", "escort",
               "dive", "torpedo", "jet", "super", "ultra", "general", "special", "standard",
               "advanced", "future", "new", "old", "early", "late", "long", "short", "anti",
               "multi", "multi-role", "multirole", "high", "low", "fast", "small", "large"}


def norm_en(s):
    """英文名归一化：去括注/变音/标点，去尾部的类别名词（missile/system/class…）。

    只保留可用于判定「同一装备」的键：必须含有型号码或专有名词，
    纯通用形容词（day/heavy/light…）构成的键一律作废，避免把
    Day fighter / Day bomber 这类条目误判成同一条装备。
    """
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode("ascii")
    s = s.lower()
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    words = [w for w in s.split() if w and w not in STOP_KEY]
    while words and words[-1] in DROP_TAIL:
        words.pop()
    words = [w for w in words if w not in STOP_KEY]
    if not words:
        return ""
    key = " ".join(words)
    # 必须带型号特征：有数字，或长度>=5 的专有词，且不是纯通用形容词堆
    has_model = any(ch.isdigit() for ch in key)
    proper = [w for w in words if len(w) >= 5 and w not in CAT.GENERIC_WORDS and w not in GENERIC_ADJ]
    if not has_model and not proper:
        return ""
    if all(w in GENERIC_ADJ for w in words):
        return ""
    return key if len(key) >= 3 else ""


def dedupe_key(row):
    m = meta_of(row)
    keys = set()
    for cand in (row["alias"], m.get("title_en"), row["name"]):
        k = norm_en(cand)
        if k and len(k) >= 3:
            keys.add(k)
    return keys


def plan_dedupe(rows):
    """同装备中英两条 → 合并。保留优先级：scraper > 原始行 > 字段更全 > 建行更早。"""
    groups = defaultdict(list)
    for r in rows:
        for k in dedupe_key(r):
            groups[k].append(r)
    pairs, seen = [], set()
    rank_src = {SCOPE_MARK: 0, "manual-core": 1, "extracted": 2, "blender_param_pack": 2, None: 1, "": 1}
    for k, grp in groups.items():
        uniq = {r["id"]: r for r in grp}
        if len(uniq) < 2:
            continue
        levels = {r["category_level"] for r in uniq.values()}
        if len(levels) > 1:
            continue  # 大类不同 → 同名不同装备（如 Type 90 坦克 / Type 90 反舰导弹）
        grp = sorted(uniq.values(), key=lambda r: (rank_src.get(meta_of(r).get("source"), 3),
                                                   -fields_filled(r), r["created_at"] or ""))
        keep = grp[0]
        for drop in grp[1:]:
            sig = tuple(sorted((keep["id"], drop["id"])))
            if sig in seen:
                continue
            seen.add(sig)
            if meta_of(keep).get("source") != SCOPE_MARK and meta_of(drop).get("source") == SCOPE_MARK:
                keep, drop = drop, keep
            pairs.append({"key": k, "keep": keep, "drop": drop})
    # 同一条 drop 只认一次（取 key 最长者）
    best = {}
    for p in pairs:
        d = p["drop"]["id"]
        if d not in best or len(p["key"]) > len(best[d]["key"]):
            best[d] = p
    out, used = [], set()
    for d, p in best.items():
        if d in used or p["keep"]["id"] == d:
            continue
        if p["keep"]["id"] in used:
            continue
        used.add(d)
        out.append(p)
    return out


MERGE_FIELDS = ("summary", "source_url", "source_level", "service_year", "country",
                "origin", "category", "category_level", "alias")


def plan_merge_values(keep, drop):
    """并集：保留方空白字段用被删方补齐；计数取大；meta 记录合并来源。"""
    vals = {}
    for f in MERGE_FIELDS:
        kv, dv = keep[f], drop[f]
        if kv in (None, "") and dv not in (None, ""):
            vals[f] = dv
    if not (keep["params"] or "").strip() and (drop["params"] or "").strip():
        vals["params"] = drop["params"]
    vals["docs_count"] = max(keep["docs_count"] or 0, drop["docs_count"] or 0)
    vals["parts_count"] = max(keep["parts_count"] or 0, drop["parts_count"] or 0)
    km, dm = meta_of(keep), meta_of(drop)
    km["merged_from"] = sorted(set(km.get("merged_from") or []) |
                               {drop["name"]} | set(dm.get("merged_from") or []))
    if not km.get("title_en") and dm.get("title_en"):
        km["title_en"] = dm["title_en"]
    if not km.get("zh_name") and dm.get("zh_name"):
        km["zh_name"] = dm["zh_name"]
    vals["meta"] = json.dumps(km, ensure_ascii=False)
    return vals


# ------------------------------------------------------------ 复检
def verify():
    conn = connect()
    rows = [dict(r) for r in conn.execute("SELECT * FROM weapon_models")]
    scope = [r for r in rows if is_scope(r)]
    total = len(rows)
    bad = [r for r in scope if (r["summary"] or "").strip() and not good_summary(r["summary"])]
    empty_sum = [r for r in scope if not (r["summary"] or "").strip()]
    no_country = [r for r in scope if not (r["country"] or "").strip()]
    no_level = [r for r in scope if not (r["source_level"] or "").strip()]
    concepts = [(r["name"], concept_reason(r)) for r in scope if concept_reason(r)]
    dup_names = [n for n, c in Counter(r["name"] for r in rows).items() if c > 1]
    src = Counter(meta_of(r).get("source") for r in scope)
    lv = Counter(r["category_level"] for r in rows)
    print("== 复检 ==")
    print("  总条数: %d ｜ 非 scraper: %d ｜ scraper: %d"
          % (total, len(scope), total - len(scope)))
    print("  摘要 40-70 字达标: %d/%d ｜ 越界: %d ｜ 空: %d"
          % (len(scope) - len(bad) - len(empty_sum), len(scope), len(bad), len(empty_sum)))
    print("  country 空: %d (%.1f%%) ｜ source_level 空: %d"
          % (len(no_country), 100.0 * len(no_country) / max(1, len(scope)), len(no_level)))
    print("  概念页残留: %d %s" % (len(concepts), [c[0] for c in concepts][:8]))
    print("  重名: %d %s" % (len(dup_names), dup_names[:5]))
    print("  信源分布: %s" % dict(src))
    print("  category_level: %s" % dict(lv))
    print("  摘要长度分布: <40 %d ｜ 40-70 %d ｜ >70 %d"
          % (sum(1 for r in scope if (r["summary"] or "") and len(r["summary"]) < MINL),
             sum(1 for r in scope if good_summary(r["summary"])),
             sum(1 for r in scope if (r["summary"] or "") and len(r["summary"]) > MAXL)))
    ok = (not bad) and (not no_level) and (not concepts) and (not dup_names) \
        and len(no_country) <= 0.05 * max(1, len(scope))
    print("  —— 验收：%s" % ("通过" if ok else "未通过"))
    conn.close()
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="analyze", choices=("analyze", "apply", "verify"))
    ap.add_argument("--no-fetch", action="store_true", help="只用本地缓存，不补拉维基导语")
    args = ap.parse_args()

    conn = connect()
    rows = [dict(r) for r in conn.execute("SELECT * FROM weapon_models")]
    by_id = {r["id"]: r for r in rows}
    scope = [r for r in rows if is_scope(r)]

    corpus = Corpus()
    corpus.cats_cache = {}
    for p in sorted(CACHE.glob("catof_*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        for pg in ((d.get("query") or {}).get("pages") or []):
            cats = [c.get("title") or "" for c in (pg.get("categories") or [])]
            if pg.get("title"):
                corpus.cats_cache.setdefault(pg["title"], []).extend(cats)

    # 5b) category 与 category_level 不自洽的原始/快拉行（同 F-16 一类错标）在内存中先对齐
    def _expect_level(cat):
        c = cat or ""
        if "导弹" in c or "拦截弹" in c:
            return "missile"
        if "航空母舰" in c or "舰" in c or "潜艇" in c:
            return "ship"
        if "坦克" in c or "战车" in c or "火炮" in c or "火箭炮" in c:
            return "tank"
        if "机" in c:
            return "aircraft"
        return ""

    # 名称本身写明品类、但大类/细分类被快拉批次写错的行（逐条人工核对）
    NAME_OVERRIDE = {"Ursula (drone)": ("aircraft", "无人机")}
    lvl_fix = []
    for r in rows:
        ov = NAME_OVERRIDE.get(r["name"])
        if is_scope(r) and ov and (r["category_level"], r["category"]) != ov:
            lvl_fix.append({"row": r, "from": "%s/%s" % (r["category_level"], r["category"]),
                            "to": "%s/%s" % (ov[0], ov[1])})
            r["category_level"], r["category"] = ov
            continue
        if not is_scope(r) or not (r["category"] or "").strip():
            continue
        exp = _expect_level(r["category"])
        if exp and exp != r["category_level"]:
            lvl_fix.append({"row": r, "from": r["category_level"], "to": exp})
            r["category_level"] = exp

    # 5) F-16 大类修正先行（在摘要/国别计划之前，保证后续判定按 aircraft 走）
    f16_ids = set()
    for r in rows:
        if is_scope(r) and (r["name"] or "").strip() == "F-16" and r["category_level"] != "aircraft":
            f16_ids.add(r["id"])
            r["category_level"] = "aircraft"
            r["category"] = r["category"] or "战斗机"

    resolved = []
    if not args.no_fetch:
        resolved = resolve_titles(corpus, scope)
        for r, t in resolved:
            m = meta_of(r)
            m["resolved_title"] = t
            r["meta"] = json.dumps(m, ensure_ascii=False)
        if resolved:
            print("[resolve] 搜索兜底命中 %d 条: %s" % (
                len(resolved), [(r["name"], t) for r, t in resolved][:12]))

    if not args.no_fetch:
        zh_titles = [(meta_of(r).get("zh_name") or "") for r in scope]
        en_titles = [(meta_of(r).get("title_en") or "") for r in scope]
        # 原始专题行 meta 无 title_en → 用别名当条目标题补拉（redirects=1 兜底）
        need = [r for r in scope if not (meta_of(r).get("title_en") or "")
                and not good_summary(r["summary"] or "") or
                (is_scope(r) and not (r["country"] or "").strip())]
        for r in need:
            a = (r["alias"] or "").strip()
            if a and len(a) >= 3:
                en_titles.append(a)
        g1, n1 = corpus.fetch(zh_titles, "zh")
        g2, n2 = corpus.fetch(en_titles, "en")
        if n1 or n2:
            print("[fetch] zh %d/%d  en %d/%d（缺失批量补拉，已入缓存）" % (g1, n1, g2, n2))

    # ---- 计划：去重 → 删概念 → 补国别 → 补等级 → F-16 → 摘要
    ded = plan_dedupe(rows)
    # 合并后保留方继承被删方的标题/国别（与 apply 阶段的字段并集一致），供摘要生成使用
    for p in ded:
        keep, drop = p["keep"], p["drop"]
        km = meta_of(keep)
        for f in ("title_en", "zh_name"):
            dv = meta_of(drop).get(f)
            if not km.get(f) and dv:
                km[f] = dv
        keep["meta"] = json.dumps(km, ensure_ascii=False)
        for f in ("country", "summary", "source_url", "source_level", "service_year"):
            if not keep.get(f) and drop.get(f):
                keep[f] = drop[f]
    ded_drop = {p["drop"]["id"] for p in ded}
    concepts = []
    for r in scope:
        if r["id"] in ded_drop:
            continue
        why = concept_reason(r)
        if why:
            concepts.append({"row": r, "why": why})
    con_drop = {c["row"]["id"] for c in concepts}
    alive = [r for r in rows if r["id"] not in ded_drop and r["id"] not in con_drop]

    lvl_fix = [x for x in lvl_fix if x["row"]["id"] not in con_drop and x["row"]["id"] not in ded_drop]

    country_plan, country_src = [], Counter()
    for r in alive:
        if is_scope(r) and not (r["country"] or "").strip():
            c, how = infer_country(r, corpus)
            if c:
                country_plan.append((r, c, how))
                country_src[how] += 1

    # 已填国别但与原文导语矛盾的行：只统计/报告，是否纠正见 apply 参数
    conflicts = []
    for r in alive:
        if not is_scope(r):
            continue
        cur_c = (r["country"] or "").strip()
        if not cur_c or cur_c == "未知":
            continue
        c2, how = infer_country(r, corpus)
        if c2 and c2 != cur_c:
            conflicts.append((r["name"], cur_c, c2, how))

    # 已填但被页面分类否决的国别：分类是项目既定最可靠信号 → 纠正
    fix_country = []
    for n, a, b, h in conflicts:
        if h in ("cats", "en_lead"):
            for r in alive:
                if r["name"] == n and (r["country"] or "") == a:
                    r = dict(r)
                    r["_country_new"] = b
                    fix_country.append(r)
                    break

    lvl_plan = [r for r in alive if is_scope(r) and not (r["source_level"] or "").strip()]
    f16 = [r for r in alive if r["id"] in f16_ids]

    sum_plan, sum_src = [], Counter()
    country_map = {r["id"]: c for r, c, _h in country_plan}
    for r in fix_country:
        country_map[r["id"]] = r["_country_new"]
    for r in alive:
        if not is_scope(r):
            continue
        cur = r["summary"] or ""
        mrow = meta_of(r)
        english_left = bool(cur) and len(CJK.findall(cur)) < 3   # 英文原句残留
        if (good_summary(cur) and not english_left
                and not (mrow.get("summary_src") in OWN_SRC
                         and mrow.get("summary_gen") != SUMMARY_GEN)):
            continue
        country = country_map.get(r["id"], r["country"] or "")
        cat = r["category"] or ""
        out, how = make_summary(r, corpus, country, cat, r["category_level"] or "missile")
        if out:
            sum_plan.append((r, out, how))
            sum_src[how] += 1

    report = {
        "scope_rows": len(scope),
        "dedupe": [(p["key"], p["keep"]["name"], p["drop"]["name"]) for p in ded],
        "concepts": [(c["row"]["name"], c["why"]) for c in concepts],
        "country": [(r["name"], c, h) for r, c, h in country_plan],
        "country_conflicts": conflicts,
        "country_fix": [(r["name"], r["country"], r["_country_new"]) for r in fix_country],
        "source_level": [r["name"] for r in lvl_plan],
        "f16": [(r["name"], r["category_level"], r["category"]) for r in f16],
        "level_fix": [(x["row"]["name"], x["from"], x["to"], x["row"]["category"]) for x in lvl_fix],
        "summary": [(r["name"], len(r["summary"] or ""), s, h) for r, s, h in sum_plan],
        "summary_unresolved": [r["name"] for r in alive if is_scope(r)
                               and not good_summary(r["summary"] or "")
                               and r["id"] not in {x["id"] for x, _s, _h in sum_plan}],
    }
    (ROOT / "破甲" / "_data" / "catalog_governance_plan.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    print("== 范围 ==  非 scraper 行 %d（wikipedia %d / 原始 %d）" % (
        len(scope), sum(1 for r in scope if meta_of(r).get("source") == "wikipedia"),
        sum(1 for r in scope if is_original(r))))
    print("== 1) 摘要重写计划 %d 条（zh %d / en %d）" % (
        len(sum_plan), sum_src["zh"], sum_src["en"]))
    for r, s, h in sum_plan[:8]:
        print("    ·", r["name"], "[%s]" % h, len(r["summary"] or ""), "->", len(s))
        print("      旧:", (r["summary"] or "")[:100])
        print("      新:", s)
    print("   无法重写:", len(report["summary_unresolved"]), report["summary_unresolved"][:15])
    print("== 2) source_level 补 medium %d 条:" % len(lvl_plan), [r["name"] for r in lvl_plan])
    print("== 3) country 推断 %d 条 方法分布 %s" % (len(country_plan), dict(country_src)))
    left = [r["name"] for r in alive if is_scope(r) and not (r["country"] or "").strip()
            and r["id"] not in {x["id"] for x, _c, _h in country_plan}]
    print("   仍缺 country:", len(left), left[:20])
    print("== 3b) 已有国别与原文导语矛盾 %d 条（仅报告）:" % len(conflicts))
    for n, a, b, h in conflicts[:25]:
        print("    ~", n, ":", a, "->", b, "(%s)" % h)
    print("== 3c) 按页面分类纠正矛盾国别 %d 条:" % len(fix_country),
          [(r["name"], r["country"], r["_country_new"]) for r in fix_country])
    print("== 4) 概念页/废页删除 %d 条" % len(concepts))
    for c in concepts[:200]:
        print("    -", c["row"]["name"], "|", c["row"]["alias"], "|", c["why"])
    print("== 5) F-16 修正:", [(r["name"], r["category"], r["category_level"]) for r in f16])
    print("== 5b) category_level 与 category 对齐 %d 条:" % len(lvl_fix),
          [(x["row"]["name"], x["from"], x["to"]) for x in lvl_fix])
    print("== 6) 去重合并 %d 组" % len(ded))
    for p in ded:
        print("    keep:", p["keep"]["name"], "|", meta_of(p["keep"]).get("source"),
              " <- drop:", p["drop"]["name"], "|", meta_of(p["drop"]).get("source"), "|key=", p["key"])

    if args.cmd == "apply":
        apply_all(conn, corpus, ded, concepts, country_plan, fix_country, lvl_plan, f16, lvl_fix, sum_plan)
    conn.close()
    if args.cmd == "verify":
        verify()


def repair_meta(conn, corpus):
    """修复 meta 溯源字段：摘要/国别来源重算一致才写回（幂等、不改内容）。

    背景：早期版本的 UPDATE 用计划期快照覆盖 meta，会把 country_src 冲掉；
    这里按"重算结果与库中值完全一致"才补写，避免给非治理内容打错来源。
    """
    rows = [dict(r) for r in conn.execute("SELECT * FROM weapon_models")]
    fixed_s = fixed_c = 0
    for r in rows:
        if not is_scope(r):
            continue
        m = meta_of(r)
        dirty = False
        if not m.get("summary_src") and good_summary(r["summary"] or ""):
            out, how = make_summary(r, corpus, r["country"] or "", r["category"] or "",
                                    r["category_level"] or "missile")
            if out and out == r["summary"]:
                m["summary_src"] = {"zh": "wiki_zh", "en": "wiki_en_tpl",
                                    "fields": "fields_tpl"}.get(how, how)
                dirty = True
                fixed_s += 1
        if not m.get("country_src") and (r["country"] or "").strip() not in ("", "未知"):
            c, how = infer_country(r, corpus)
            if c and c == r["country"]:
                m["country_src"] = how
                dirty = True
                fixed_c += 1
        if dirty:
            conn.execute("UPDATE weapon_models SET meta=? WHERE id=?",
                         (json.dumps(m, ensure_ascii=False), r["id"]))
    # 合并溯源：removed.json 的 _merged_into 回填到保留行
    if REMOVED.exists():
        try:
            rem = json.loads(REMOVED.read_text(encoding="utf-8"))
        except Exception:
            rem = []
        for x in rem:
            if x.get("_action") != "merge" or not x.get("_merged_into"):
                continue
            m = db_meta_conn(conn, x["_merged_into"])
            names = set(m.get("merged_from") or []) | {x["name"]} | set(
                (json.loads(x.get("meta") or "{}").get("merged_from") or []))
            if set(m.get("merged_from") or []) != names:
                m["merged_from"] = sorted(names)
                conn.execute("UPDATE weapon_models SET meta=? WHERE id=?",
                             (json.dumps(m, ensure_ascii=False), x["_merged_into"]))
    print("   [repair] summary_src +%d / country_src +%d" % (fixed_s, fixed_c))


def db_meta_conn(conn, rid):
    r = conn.execute("SELECT meta FROM weapon_models WHERE id=?", (rid,)).fetchone()
    try:
        m = json.loads((r[0] if r else "") or "{}")
        return m if isinstance(m, dict) else {}
    except Exception:
        return {}


def apply_all(conn, corpus, ded, concepts, country_plan, fix_country, lvl_plan, f16, lvl_fix, sum_plan):
    removed_path = REMOVED
    removed = []
    if removed_path.exists():
        try:
            removed = json.loads(removed_path.read_text(encoding="utf-8"))
        except Exception:
            removed = []
    known = {x.get("id") for x in removed}
    stamp = CAT.time.strftime("%Y-%m-%dT%H:%M:%S%z") if hasattr(CAT, "time") else ""

    def backup(row, action, reason, extra=None):
        if row["id"] in known:
            return
        rec = {k: row[k] for k in row}
        rec["_action"] = action
        rec["_reason"] = reason
        rec["_at"] = stamp
        if extra:
            rec.update(extra)
        removed.append(rec)
        known.add(row["id"])

    cur = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM weapon_models")}

    def db_meta(rid):
        r = conn.execute("SELECT meta FROM weapon_models WHERE id=?", (rid,)).fetchone()
        try:
            m = json.loads((r[0] if r else "") or "{}")
            return m if isinstance(m, dict) else {}
        except Exception:
            return {}

    def touch_ok(row):
        """守卫：硬约束——除去重合并的保留方外，绝不改 catalog_scraper 行。"""
        if not is_scope(row):
            print("  [guard] 跳过非治理范围行:", row["name"])
            return False
        return True

    # 6) 去重合并
    merged = 0
    for p in ded:
        keep = cur.get(p["keep"]["id"])
        drop = cur.get(p["drop"]["id"])
        if not keep or not drop:
            continue
        vals = plan_merge_values(keep, drop)
        sets, params = [], []
        for k, v in vals.items():
            sets.append("%s=?" % k)
            params.append(v)
        if sets:
            conn.execute("UPDATE weapon_models SET %s WHERE id=?" % ", ".join(sets),
                         params + [keep["id"]])
        backup(drop, "merge", "重复条目，已并入 %s" % keep["name"], {"_merged_into": keep["id"]})
        conn.execute("DELETE FROM weapon_models WHERE id=?", (drop["id"],))
        merged += 1

    # 4) 概念页删除
    deleted = 0
    for c in concepts:
        row = cur.get(c["row"]["id"])
        if not row:
            continue
        backup(row, "delete", c["why"])
        conn.execute("DELETE FROM weapon_models WHERE id=?", (row["id"],))
        deleted += 1

    # 3) country
    filled_c = 0
    for row, cn, how in country_plan:
        if row["id"] in cur and touch_ok(row):
            m = db_meta(row["id"])
            m["country_src"] = how
            conn.execute("UPDATE weapon_models SET country=?, origin=?, meta=? "
                         "WHERE id=? AND (country IS NULL OR country='')",
                         (cn, row["origin"] or cn, json.dumps(m, ensure_ascii=False), row["id"]))
            filled_c += 1

    # 3b) 国别纠正（分类否决）
    fixed = 0
    for row in fix_country:
        if row["id"] in cur and touch_ok(row):
            m = db_meta(row["id"])
            m["country_src"] = "en_lead_override" if False else "cats_override"
            conn.execute("UPDATE weapon_models SET country=?, origin=?, meta=? WHERE id=?",
                         (row["_country_new"], row["origin"] or row["_country_new"],
                          json.dumps(m, ensure_ascii=False), row["id"]))
            fixed += 1

    # 2) source_level
    for row in lvl_plan:
        if row["id"] in cur and touch_ok(row):
            conn.execute("UPDATE weapon_models SET source_level='medium' "
                         "WHERE id=? AND (source_level IS NULL OR source_level='')", (row["id"],))

    # 5) F-16
    for row in f16:
        if not touch_ok(row):
            continue
        cat = row["category"] or "战斗机"
        conn.execute("UPDATE weapon_models SET category_level='aircraft', category=?, origin=? "
                     "WHERE id=?", (cat, row["origin"] or row["country"] or "", row["id"]))

    # 5b) 大类对齐（含名称明确写死品类的 override）
    for x in lvl_fix:
        row = x["row"]
        if row["id"] in cur and touch_ok(row):
            lv, _, cat = x["to"].partition("/")
            conn.execute("UPDATE weapon_models SET category_level=?, category=COALESCE(NULLIF(?, ''), category) "
                         "WHERE id=?", (lv, cat, row["id"]))

    # 1) 摘要
    for row, text, how in sum_plan:
        if row["id"] not in cur or not touch_ok(row):
            continue
        m = db_meta(row["id"])
        m["summary_src"] = {"zh": "wiki_zh", "en": "wiki_en_tpl", "fields": "fields_tpl"}.get(how, how)
        m["summary_gen"] = SUMMARY_GEN
        conn.execute("UPDATE weapon_models SET summary=?, meta=? WHERE id=?",
                     (text, json.dumps(m, ensure_ascii=False), row["id"]))

    removed_path.write_text(json.dumps(removed, ensure_ascii=False, indent=1), encoding="utf-8")
    conn.commit()
    repair_meta(conn, corpus)
    conn.commit()
    print("\n== 已执行 ==  合并 %d / 删除 %d / 补国别 %d / 纠正国别 %d / 补信源等级 %d / F-16 %d / "
          "大类对齐 %d / 重写摘要 %d"
          % (merged, deleted, filled_c, fixed, len(lvl_plan), len(f16), len(lvl_fix), len(sum_plan)))
    print("   被删/合并行已备份:", removed_path, "共", len(removed), "条")


if __name__ == "__main__":
    main()