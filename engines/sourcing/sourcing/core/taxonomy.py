# -*- coding: utf-8 -*-
"""防务情报分类词典：一级/二级分类 + 实体抽取。

参考 HT-8Y.xlsx 的「分类字典」（军事领域/航天领域/... 三级体系），
裁成情报流可用的两级：一级 = 领域，二级 = 主题。
纯规则匹配，不依赖模型，便于逐条解释"为什么归到这一类"。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# (一级, 二级, 关键词元组)；顺序即优先级，命中多者胜，同分取靠前
RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("冲突与作战", "打击与交火", (
        "airstrike", "air strike", "strike", "shelling", "offensive", "assault", "ambush",
        "casualties", "killed", "frontline", "front line", "ceasefire", "incursion",
        "drone strike", "missile strike", "counteroffensive",
    )),
    ("军事领域", "装备与武器系统", (
        "missile", "hypersonic", "drone", "uav", "fighter jet", "bomber", "submarine",
        "destroyer", "frigate", "aircraft carrier", "tank", "artillery", "radar",
        "air defense", "air-defence", "loitering munition", "rocket artillery", "howitzer",
        "stealth", "munition", "warhead", "torpedo", "frigate", "corvette",
    )),
    ("军事领域", "战略与核力量", (
        "nuclear", "deterrence", "doctrine", "strategic", "icbm", "slbm", "warhead",
        "arms control", "new start", "second strike", "triad", "nuclear posture",
    )),
    ("军事领域", "演习与部署", (
        "exercise", "drill", "maneuver", "manoeuvre", "deployment", "wargame", "war game",
        "live fire", "rotation", "garrison", "mobilization", "build-up", "buildup",
    )),
    ("军事领域", "军贸与国防工业", (
        "contract", "procurement", "arms sale", "arms export", "defense industry",
        "shipyard", "production line", "supplier", "order", "acquisition", "budget request",
    )),
    ("军事领域", "政策与预算", (
        "budget", "appropriation", "congress", "pentagon", "ministry of defense",
        "defense minister", "sanction", "policy", "strategy document", "white paper",
    )),
    ("航天领域", "发射与在轨", (
        "launch", "orbit", "satellite", "spacecraft", "rocket", "spacex", "arianespace",
        "liftoff", "payload fairing", "constellation", "space station",
    )),
    ("航天领域", "导弹防御与预警", (
        "missile defense", "missile defence", "interceptor", "thaad", "aegis", "patriot",
        "early warning", "hypersonic defense", "iron dome", "david's sling", "arrow-3",
    )),
    ("航天领域", "太空态势", (
        "space domain", "space force", "asat", "anti-satellite", "orbital debris",
        "space debris", "counterspace", "space situational",
    )),
    ("情报与安全", "网络与电磁", (
        "cyber", "hacking", "hacker", "electronic warfare", "jamming", "gps spoofing",
        "malware", "ransomware", "zero-day", "signal intelligence", "sigint",
    )),
    ("情报与安全", "侦察与监视", (
        "isr", "reconnaissance", "surveillance", "satellite imagery", "osint",
        "drone footage", "geolocation", "signals intelligence", "spy",
    )),
    ("情报与安全", "非国家武装", (
        "terror", "insurgent", "militia", "houthi", "hezbollah", "hamas", "taliban",
        "wagner", "jihadist", "rebels",
    )),
)

COUNTRIES: dict[str, tuple[str, ...]] = {
    "美国": ("united states", "u.s.", " us ", "pentagon", "america", "washington"),
    "俄罗斯": ("russia", "russian", "moscow", "kremlin"),
    "中国": ("china", "chinese", "beijing", "pla "),
    "乌克兰": ("ukraine", "ukrainian", "kyiv", "kiev"),
    "以色列": ("israel", "israeli", "idf"),
    "伊朗": ("iran", "iranian", "tehran", "irgc"),
    "朝鲜": ("north korea", "dprk", "pyongyang"),
    "北约": ("nato", "alliance"),
    "日本": ("japan", "tokyo", "jsdf"),
    "印度": ("india", "indian", "delhi"),
    "台湾": ("taiwan", "taipei"),
    "欧洲": ("europe", "eu ", "germany", "france", "britain", "uk "),
}

# 装备型号：只认白名单，避免把年份、编号（NG-25、CRS-2）当型号
MODELS: dict[str, str] = {
    "F-35": r"\bF-?35\b", "F-22": r"\bF-?22\b", "F-16": r"\bF-?16\b", "F-15": r"\bF-?15\b",
    "F/A-18": r"\bF/?A-?18\b", "B-21": r"\bB-?21\b", "B-2": r"\bB-?2\b", "B-52": r"\bB-?52\b",
    "A-10": r"\bA-?10\b", "C-17": r"\bC-?17\b", "KC-46": r"\bKC-?46\b", "E-7": r"\bE-?7\b",
    "P-8": r"\bP-?8\b", "MQ-9": r"\bMQ-?9\b", "RQ-4": r"\bRQ-?4\b", "MQ-25": r"\bMQ-?25\b",
    "V-22": r"\bV-?22\b", "AH-64": r"\bAH-?64\b", "CH-47": r"\bCH-?47\b", "UH-60": r"\bUH-?60\b",
    "Su-57": r"\bSu-?57\b", "Su-35": r"\bSu-?35\b", "Su-34": r"\bSu-?34\b", "MiG-31": r"\bMiG-?31\b",
    "Tu-160": r"\bTu-?160\b", "Tu-95": r"\bTu-?95\b", "Ka-52": r"\bKa-?52\b", "Mi-28": r"\bMi-?28\b",
    "S-400": r"\bS-?400\b", "S-500": r"\bS-?500\b", "S-300": r"\bS-?300\b",
    "Iskander": r"\bIskander\b", "Kinzhal": r"\bKinzhal\b", "Kalibr": r"\bKalibr\b",
    "Zircon": r"\bZircon\b", "Avangard": r"\bAvangard\b", "Sarmat": r"\bSarmat\b",
    "Poseidon": r"\bPoseidon\b", "Burevestnik": r"\bBurevestnik\b",
    "Lancet": r"\bLancet\b", "Shahed": r"\bShahed\b", "Geran": r"\bGeran\b",
    "J-20": r"\bJ-?20\b", "J-35": r"\bJ-?35\b", "J-16": r"\bJ-?16\b", "H-6": r"\bH-?6\b",
    "DF-21": r"\bDF-?21\b", "DF-26": r"\bDF-?26\b", "DF-41": r"\bDF-?41\b", "DF-17": r"\bDF-?17\b",
    "YJ-21": r"\bYJ-?21\b", "HQ-9": r"\bHQ-?9\b", "Type 055": r"\bType[ -]?055\b",
    "Type 052D": r"\bType[ -]?052D?\b", "Type 076": r"\bType[ -]?076\b", "Type 003": r"\bType[ -]?003\b",
    "THAAD": r"\bTHAAD\b", "Patriot": r"\bPatriot\b", "HIMARS": r"\bHIMARS\b", "ATACMS": r"\bATACMS\b",
    "Javelin": r"\bJavelin\b", "GMLRS": r"\bGMLRS\b", "JDAM": r"\bJDAM\b",
    "Storm Shadow": r"\bStorm[ -]?Shadow\b", "Taurus": r"\bTaurus\b", "Harpoon": r"\bHarpoon\b",
    "Tomahawk": r"\bTomahawk\b", "Iron Dome": r"\bIron[ -]Dome\b", "Arrow-3": r"\bArrow-?3\b",
    "Bayraktar": r"\bBayraktar\b", "Neptune": r"\bNeptune\b",
    "Arleigh Burke": r"\bArleigh[ -]Burke\b", "Virginia-class": r"\bVirginia[ -]?class\b",
    "Gerald R. Ford": r"\bGerald[ -]R\.?[ -]Ford\b", "Kuznetsov": r"\bKuznetsov\b",
}
_MODEL_PATTERNS = tuple((name, re.compile(pat, re.I)) for name, pat in MODELS.items())

# 二级分类全不命中时的兜底
GENERIC: tuple[str, ...] = (
    "military", "defense", "defence", "army", "navy", "air force", "troops", "soldier",
    "weapons", "combat", "forces", "war", "conflict", "security",
)


@dataclass(frozen=True)
class Tag:
    category: str
    topic: str
    score: int
    hits: tuple[str, ...]


def _compile(words: tuple[str, ...]) -> tuple[tuple[str, re.Pattern[str]], ...]:
    """整词边界匹配：避免 isr 命中 Israel、war 命中 software 这类子串误判。"""
    return tuple((w, re.compile(r"\b" + re.escape(w) + r"\b", re.I)) for w in words)


_RULES_RE = tuple((c, t, _compile(w)) for c, t, w in RULES)
_GENERIC_RE = _compile(GENERIC)
_COUNTRY_RE = {name: _compile(words) for name, words in COUNTRIES.items()}


def classify(text: str) -> Tag:
    """按关键词命中数归类；专项规则全不命中时退到兜底，再不然归「综合情报」。"""
    best = Tag("综合情报", "其他", 0, ())
    for category, topic, patterns in _RULES_RE:
        hits = tuple(word for word, pat in patterns if pat.search(text))
        if len(hits) > best.score:
            best = Tag(category, topic, len(hits), hits)
    if best.score:
        return best
    generic = tuple(word for word, pat in _GENERIC_RE if pat.search(text))
    if generic:
        return Tag("军事领域", "综合军事", len(generic), generic)
    return best


def countries(text: str) -> list[str]:
    return [name for name, patterns in _COUNTRY_RE.items() if any(p.search(text) for _, p in patterns)]


def entities(text: str) -> list[str]:
    """装备型号：走白名单匹配，命中即归一化到标准写法。"""
    text = text or ""
    return sorted({name for name, pat in _MODEL_PATTERNS if pat.search(text)})[:8]


def tag_item(title: str | None, desc: str | None) -> dict[str, object]:
    """一条情报的完整标签：分类 + 国家 + 型号。"""
    text = f"{title or ''} {desc or ''}"
    tag = classify(text)
    return {
        "category": tag.category,
        "topic": tag.topic,
        "countries": countries(text),
        "models": entities(text),
        "hits": list(tag.hits[:6]),
    }
