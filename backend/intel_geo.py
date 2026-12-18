# -*- coding: utf-8 -*-
"""全球地图地理词典：国家/地区 -> 经纬度锚点 + 多语言别名抽取。

只做两件事：
1. countries(text) -> list[str]：从标题/正文按别名命中，返回规范中文名（词典顺序）；
2. point(name) -> dict | None：规范中文名 -> {country, en, iso2, lat, lng}。

纯规则、零外部依赖，匹配口径与 intel_taxonomy 一致（ASCII 字母/数字前后断言，
兼容 U.S. / F/A-18 这类带标点写法）。本词典只服务于「情报全球地图」的打点与
在线检索结果的地理定位，不参与资料库标签落库（标签仍由 intel_taxonomy /
8700 enrich 负责），避免改变既有 enrich 的验收口径。
"""
from __future__ import annotations

import re

# 中文规范名 -> (英文名, ISO 3166-1 alpha-2, 纬度, 经度, 别名元组)
_COUNTRIES: dict[str, tuple[str, str, float, float, tuple[str, ...]]] = {
    "美国": ("United States", "US", 38.90, -77.04, ("united states", "us", "u.s.", "u.s.a.", "usa", "pentagon", "america", "washington")),
    "俄罗斯": ("Russia", "RU", 55.75, 37.62, ("russia", "russian", "moscow", "kremlin")),
    "中国": ("China", "CN", 39.90, 116.40, ("china", "chinese", "beijing", "pla", "prc")),
    "乌克兰": ("Ukraine", "UA", 50.45, 30.52, ("ukraine", "ukrainian", "kyiv", "kiev")),
    "以色列": ("Israel", "IL", 31.78, 35.22, ("israel", "israeli", "idf", "jerusalem", "tel aviv")),
    "伊朗": ("Iran", "IR", 35.69, 51.39, ("iran", "iranian", "tehran", "irgc")),
    "朝鲜": ("North Korea", "KP", 39.03, 125.75, ("north korea", "dprk", "pyongyang")),
    "北约": ("NATO", "NATO", 50.85, 4.35, ("nato",)),
    "日本": ("Japan", "JP", 35.68, 139.69, ("japan", "tokyo", "jsdf")),
    "印度": ("India", "IN", 28.61, 77.21, ("india", "indian", "new delhi")),
    "台湾": ("Taiwan", "TW", 25.03, 121.56, ("taiwan", "taipei")),
    "欧洲": ("Europe", "EU", 50.00, 10.00, ("europe", "european", "european union")),
    "英国": ("United Kingdom", "GB", 51.51, -0.13, ("united kingdom", "britain", "british", "london", "england", "uk")),
    "法国": ("France", "FR", 48.86, 2.35, ("france", "french", "paris")),
    "德国": ("Germany", "DE", 52.52, 13.40, ("germany", "german", "berlin")),
    "韩国": ("South Korea", "KR", 37.57, 126.98, ("south korea", "seoul")),
    "澳大利亚": ("Australia", "AU", -35.28, 149.13, ("australia", "australian", "canberra")),
    "土耳其": ("Turkey", "TR", 39.93, 32.86, ("turkey", "turkish", "ankara", "turkiye")),
    "波兰": ("Poland", "PL", 52.23, 21.01, ("poland", "polish", "warsaw")),
    "叙利亚": ("Syria", "SY", 33.51, 36.29, ("syria", "syrian", "damascus")),
    "伊拉克": ("Iraq", "IQ", 33.31, 44.36, ("iraq", "iraqi", "baghdad")),
    "沙特阿拉伯": ("Saudi Arabia", "SA", 24.71, 46.68, ("saudi arabia", "saudi", "riyadh")),
    "也门": ("Yemen", "YE", 15.35, 44.21, ("yemen", "houthi", "sanaa")),
    "巴基斯坦": ("Pakistan", "PK", 33.69, 73.06, ("pakistan", "pakistani", "islamabad")),
    "阿富汗": ("Afghanistan", "AF", 34.56, 69.21, ("afghanistan", "afghan", "kabul", "taliban")),
    "埃及": ("Egypt", "EG", 30.04, 31.24, ("egypt", "egyptian", "cairo")),
    "利比亚": ("Libya", "LY", 32.89, 13.19, ("libya", "libyan", "tripoli")),
    "苏丹": ("Sudan", "SD", 15.55, 32.53, ("sudan", "sudanese", "khartoum")),
    "埃塞俄比亚": ("Ethiopia", "ET", 9.02, 38.75, ("ethiopia", "ethiopian", "addis ababa")),
    "索马里": ("Somalia", "SO", 2.05, 45.32, ("somalia", "somali", "mogadishu")),
    "白俄罗斯": ("Belarus", "BY", 53.90, 27.57, ("belarus", "belarusian", "minsk")),
    "哈萨克斯坦": ("Kazakhstan", "KZ", 51.16, 71.47, ("kazakhstan", "astana")),
    "委内瑞拉": ("Venezuela", "VE", 10.48, -66.90, ("venezuela", "venezuelan", "caracas")),
    "古巴": ("Cuba", "CU", 23.11, -82.37, ("cuba", "cuban", "havana")),
    "缅甸": ("Myanmar", "MM", 16.87, 96.20, ("myanmar", "burma", "naypyidaw")),
    "菲律宾": ("Philippines", "PH", 14.60, 120.98, ("philippines", "filipino", "manila")),
    "越南": ("Vietnam", "VN", 21.03, 105.85, ("vietnam", "vietnamese", "hanoi")),
    "印度尼西亚": ("Indonesia", "ID", -6.21, 106.85, ("indonesia", "indonesian", "jakarta")),
    "马来西亚": ("Malaysia", "MY", 3.14, 101.69, ("malaysia", "malaysian", "kuala lumpur")),
    "新加坡": ("Singapore", "SG", 1.35, 103.82, ("singapore",)),
    "泰国": ("Thailand", "TH", 13.76, 100.50, ("thailand", "thai", "bangkok")),
    "瑞典": ("Sweden", "SE", 59.33, 18.07, ("sweden", "swedish", "stockholm")),
    "芬兰": ("Finland", "FI", 60.17, 24.94, ("finland", "finnish", "helsinki")),
    "挪威": ("Norway", "NO", 59.91, 10.75, ("norway", "norwegian", "oslo")),
    "荷兰": ("Netherlands", "NL", 52.37, 4.90, ("netherlands", "dutch", "amsterdam")),
    "意大利": ("Italy", "IT", 41.90, 12.50, ("italy", "italian", "rome")),
    "西班牙": ("Spain", "ES", 40.42, -3.70, ("spain", "spanish", "madrid")),
    "希腊": ("Greece", "GR", 37.98, 23.73, ("greece", "greek", "athens")),
    "南非": ("South Africa", "ZA", -25.75, 28.19, ("south africa", "pretoria")),
    "尼日利亚": ("Nigeria", "NG", 9.08, 7.40, ("nigeria", "nigerian", "abuja")),
    "巴西": ("Brazil", "BR", -15.79, -47.88, ("brazil", "brazilian", "brasilia")),
    "阿根廷": ("Argentina", "AR", -34.60, -58.38, ("argentina", "argentine", "buenos aires")),
    "墨西哥": ("Mexico", "MX", 19.43, -99.13, ("mexico", "mexican", "mexico city")),
    "加拿大": ("Canada", "CA", 45.42, -75.70, ("canada", "canadian", "ottawa")),
    "格鲁吉亚": ("Georgia", "GE", 41.72, 44.78, ("georgia", "tbilisi")),
    "塞尔维亚": ("Serbia", "RS", 44.79, 20.45, ("serbia", "serbian", "belgrade")),
    "罗马尼亚": ("Romania", "RO", 44.43, 26.10, ("romania", "romanian", "bucharest")),
    "保加利亚": ("Bulgaria", "BG", 42.70, 23.32, ("bulgaria", "bulgarian", "sofia")),
    "匈牙利": ("Hungary", "HU", 47.50, 19.04, ("hungary", "hungarian", "budapest")),
    "捷克": ("Czechia", "CZ", 50.08, 14.44, ("czech", "czechia", "prague")),
    "立陶宛": ("Lithuania", "LT", 54.69, 25.28, ("lithuania", "vilnius")),
    "拉脱维亚": ("Latvia", "LV", 56.95, 24.11, ("latvia", "riga")),
    "爱沙尼亚": ("Estonia", "EE", 59.44, 24.75, ("estonia", "tallinn")),
}


def _alias_pattern(alias: str) -> "re.Pattern[str]":
    """ASCII 字母/数字前后断言：不把 F-350 认成 F-35，也不让 isr 命中 Israel。"""
    return re.compile(r"(?<![0-9A-Za-z])" + re.escape(alias.strip()) + r"(?![0-9A-Za-z])", re.I)


_PATTERNS: dict[str, tuple["re.Pattern[str]", ...]] = {
    name: tuple(_alias_pattern(alias) for alias in (name,) + info[4])
    for name, info in _COUNTRIES.items()
}


def countries(text: str) -> list[str]:
    """按词典顺序返回命中的规范中文名（同一国家多个别名只计一次）。"""
    value = text or ""
    return [name for name, patterns in _PATTERNS.items()
            if any(pattern.search(value) for pattern in patterns)]


def point(name: str) -> dict | None:
    """规范中文名 -> {country, en, iso2, lat, lng}；未收录返回 None。"""
    info = _COUNTRIES.get(name)
    if not info:
        return None
    return {"country": name, "en": info[0], "iso2": info[1], "lat": info[2], "lng": info[3]}


def points(names) -> list[dict]:
    """批量取锚点，过滤掉词典未收录的名字。"""
    out = []
    for name in names:
        p = point(name)
        if p:
            out.append(p)
    return out


def extract(text: str) -> tuple[list[str], list[dict]]:
    """一次抽取 (规范中文名列表, 锚点对象列表)。"""
    names = countries(text)
    return names, points(names)
