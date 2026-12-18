# -*- coding: utf-8 -*-
"""防务情报标签词典：国家 / 装备型号（纯规则，不依赖外部仓库与模型）。

COUNTRIES / MODELS 数据复制自 sourcing 的 core/taxonomy.py（只复制数据，不 import 外部包），
在其上补了两点工程化处理：
1. 国家键本身也作为别名参与匹配，中文标题「俄罗斯试射」可直接命中；
2. 匹配用 ASCII 数字/字母前后断言而非词边界转义，兼容「U.S.」「F/A-18」「Type 055」这类带标点的写法。

对外只暴露三个函数：
- countries(text) -> list[str]：命中即按词典顺序返回国家/组织名；
- models(text) -> list[str]：白名单正则命中，归一化到标准型号写法，最多 8 个；
- extract(text) -> (list[str], list[str])：一次拿国家与型号。
"""
from __future__ import annotations

import re

# 国家/组织 -> 别名元组（英文原文为主，键本身在编译时追加为中文别名）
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

MODEL_LIMIT = 8

def _alias_pattern(alias: str) -> re.Pattern[str]:
    """ASCII 字母/数字前后断言：不把 F-350 认成 F-35，也不让 isr 命中 Israel。"""
    return re.compile(r"(?<![0-9A-Za-z])" + re.escape(alias.strip()) + r"(?![0-9A-Za-z])", re.I)

_COUNTRY_PATTERNS = {
    name: tuple(_alias_pattern(alias) for alias in (name,) + aliases)
    for name, aliases in COUNTRIES.items()
}
_MODEL_PATTERNS = tuple((name, re.compile(pattern, re.I)) for name, pattern in MODELS.items())

def countries(text: str) -> list[str]:
    """按词典顺序返回命中的国家/组织（同一国家多个别名只计一次）。"""
    value = text or ""
    return [name for name, patterns in _COUNTRY_PATTERNS.items()
            if any(pattern.search(value) for pattern in patterns)]

def models(text: str) -> list[str]:
    """白名单型号，命中即归一化，结果排序后最多 8 个。"""
    value = text or ""
    return sorted({name for name, pattern in _MODEL_PATTERNS if pattern.search(value)})[:MODEL_LIMIT]

def extract(text: str) -> tuple[list[str], list[str]]:
    """一次抽取 (countries, models)；空文本返回两个空列表。"""
    value = text or ""
    return countries(value), models(value)
