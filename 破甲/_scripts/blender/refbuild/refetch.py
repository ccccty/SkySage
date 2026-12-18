# -*- coding: utf-8 -*-
"""refetch.py — 参考图抓取（Wikimedia Commons，经本地代理），幂等

用法:
  python refetch.py --search            # 只列出候选，不下载
  python refetch.py [code ...]          # 下载 SPEC 里指定的参考图 + 重写 _sources.md

产物: 破甲/_ref/<code>/<slug>.<ext>  + 破甲/_ref/<code>/manifest.json  + 破甲/_ref/_sources.md
"""
import json, os, re, sys, time, urllib.parse, urllib.request

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

PROXY = "http://127.0.0.1:7897"
UA = "TianqiongPojiaRefBuild/1.0 (local defense-intel 3D rebuild; python-urllib)"
API = "https://commons.wikimedia.org/w/api.php"
BASE = r"D:\work\天穹谋断\破甲"
REF = os.path.join(BASE, "_ref")

OPENER = urllib.request.build_opener(
    urllib.request.ProxyHandler({"http": PROXY, "https": PROXY}))

# ------------------------------------------------------------------ SPEC
SPEC = {
    "f35a": {"need": "side+top", "queries": [
        ("Lockheed Martin F-35A Lightning II 3-view drawing", None),
        ("F-35A Lightning II three-view", None),
        ("F-35A side view", None)]},
    "ab_flight3": {"need": "side", "queries": [
        ("Arleigh Burke class destroyer Flight 1 line drawing", None),
        ("Arleigh Burke class destroyer line drawing", None),
        ("Arleigh Burke class destroyer side view", None)]},
    "m1a2": {"need": "side",
             "titles": ["File:M1 Abrams noBG.jpg",
                        "File:Side view of Australian M1A1 Abrams turret during Exercise Hamel 2015.jpg"],
             "queries": []},
    "b21": {"need": "top+side", "queries": [("B-21 Raider Drawing", None)]},
    "t90m": {"need": "side", "queries": [("T-90 Burlak", None)]},
    "ford_cvn": {"need": "side", "queries": [
        ("Gerald R. Ford class aircraft carrier line drawing", None)]},
}

OK_EXT = (".png", ".jpg", ".jpeg")
THUMB_W = 2400


_LAST = [0.0]


def _throttle(gap=1.1):
    dt = time.time() - _LAST[0]
    if dt < gap:
        time.sleep(gap - dt)
    _LAST[0] = time.time()


def api(params, tries=6):
    q = dict(params); q.setdefault("format", "json")
    url = API + "?" + urllib.parse.urlencode(q)
    last = None
    for i in range(tries):
        try:
            _throttle()
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with OPENER.open(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            last = e
            wait = 8.0 if "429" in repr(e) else 1.5
            time.sleep(wait * (i + 1) * 0.6)
    raise RuntimeError("api failed %s: %r" % (url, last))


def search(term, limit=10):
    d = api({"action": "query", "list": "search", "srsearch": term,
             "srnamespace": 6, "srlimit": limit})
    return [x["title"] for x in d.get("query", {}).get("search", [])]


def info(title):
    d = api({"action": "query", "titles": title, "prop": "imageinfo",
             "iiprop": "url|size|extmetadata|mime", "iiurlwidth": THUMB_W})
    pages = d.get("query", {}).get("pages", {})
    for _, p in pages.items():
        ii = (p.get("imageinfo") or [None])[0]
        if not ii:
            return None
        em = ii.get("extmetadata") or {}

        def g(k):
            v = em.get(k, {}).get("value", "")
            v = re.sub(r"<[^>]+>", "", str(v))
            return re.sub(r"\s+", " ", v).strip()

        return {"title": p["title"], "url": ii["url"],
                "thumburl": ii.get("thumburl") or ii["url"],
                "w": ii["width"], "h": ii["height"], "mime": ii.get("mime", ""),
                "author": g("Artist") or "unknown",
                "license": g("LicenseShortName") or "unknown",
                "page": "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(
                    p["title"].replace(" ", "_"))}
    return None


def download(url, path, tries=6):
    if os.path.exists(path) and os.path.getsize(path) > 4096:
        return os.path.getsize(path)
    tmp = path + ".part"
    last = None
    for i in range(tries):
        try:
            _throttle(2.0)
            req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                       "Accept": "image/*,*/*"})
            with OPENER.open(req, timeout=240) as r, open(tmp, "wb") as f:
                f.write(r.read())
            os.replace(tmp, path)
            return os.path.getsize(path)
        except Exception as e:
            last = e
            time.sleep((14.0 if "429" in repr(e) else 2.0) * (i + 1) * 0.5)
    raise RuntimeError("download failed %s: %r" % (url, last))


def do_code(code, dry=False):
    spec = SPEC[code]
    picked, seen = [], set()
    for t in spec.get("titles") or ():
        seen.add(t)
        picked.append(("explicit", t))
    for (term, _pref) in spec["queries"]:
        if len(picked) >= 2:
            break
        try:
            titles = search(term, 10)
        except Exception as e:
            print("  search fail %r" % (e,)); continue
        for t in titles:
            low = t.lower()
            if low.endswith(".svg") or t in seen or not low.endswith(OK_EXT):
                continue
            if not re.search(r"(drawing|line|diagram|schematic|view|plan|sheet|blueprint|3-view|3view)", low):
                continue
            seen.add(t)
            picked.append((term, t))
            break
    print("[%s] candidates:" % code)
    rows = []
    for term, t in picked:
        try:
            it = info(t)
        except Exception as e:
            print("   info fail", t, e); continue
        if not it:
            continue
        rows.append(it)
        print("   %.0f x %.0f  %-4s %s" % (it["w"], it["h"], it["mime"].split("/")[-1], it["title"]))
        print("        %s | %s" % (it["license"], it["author"][:60]))
    if dry or not rows:
        return rows
    d = os.path.join(REF, code)
    os.makedirs(d, exist_ok=True)
    man = []
    for i, it in enumerate(rows[:2]):
        ext = {"image/png": "png", "image/jpeg": "jpg"}.get(it["mime"], "png")
        slug = re.sub(r"[^a-z0-9]+", "_", it["title"].split(":")[-1].lower()
                      .rsplit(".", 1)[0])[:44].strip("_")
        fn = "%s_%d_%s.%s" % (code, i + 1, slug, ext)
        path = os.path.join(d, fn)
        n = download(it.get("thumburl") or it["url"], path)
        print("   saved %s (%.1f KB)" % (fn, n / 1024.0))
        it = dict(it); it["file"] = fn; it["bytes"] = n
        man.append(it)
    with open(os.path.join(d, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, indent=2)
    return man


def write_sources():
    lines = ["# 参考图来源 / Reference sources", "",
             "全部参考图取自 Wikimedia Commons，经本地代理 http://127.0.0.1:7897 下载，",
             "仅用于本机三维建模比例量测（非再发布）。原始页面链接给出可核对许可。", "",
             "| 型号 | 文件名 | 尺寸(px) | 许可 | 作者 | Commons 页面 |",
             "|---|---|---|---|---|---|"]
    if os.path.isdir(REF):
        for code in sorted(os.listdir(REF)):
            mj = os.path.join(REF, code, "manifest.json")
            if not os.path.isfile(mj):
                continue
            with open(mj, encoding="utf-8") as f:
                man = json.load(f)
            for it in man:
                lines.append("| %s | %s | %dx%d | %s | %s | [%s](%s) |" % (
                    code, it["file"], it["w"], it["h"], it["license"],
                    it["author"].replace("|", "/")[:70], it["title"], it["page"]))
    lines += ["", "> 许可/作者字段来自 Commons extmetadata 原样解析。", ""]
    os.makedirs(REF, exist_ok=True)
    with open(os.path.join(REF, "_sources.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("wrote", os.path.join(REF, "_sources.md"))


if __name__ == "__main__":
    argv = sys.argv[1:]
    dry = "--search" in argv
    codes = [a for a in argv if not a.startswith("--")] or ["f35a", "m1a2", "ab_flight3"]
    for c in codes:
        try:
            do_code(c, dry=dry)
        except Exception as e:
            print("[%s] FAIL %r" % (c, e))
    if not dry:
        write_sources()
