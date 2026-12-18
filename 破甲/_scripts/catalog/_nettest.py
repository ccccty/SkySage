# -*- coding: utf-8 -*-
import sys, json, time
sys.stdout.reconfigure(encoding="utf-8")
try:
    import httpx
except Exception as e:
    print("no httpx", e); raise SystemExit
t0 = time.time()
try:
    r = httpx.get("https://en.wikipedia.org/w/api.php",
                  params={"action":"query","prop":"extracts","exintro":1,"explaintext":1,
                          "format":"json","formatversion":"2","titles":"FGM-148 Javelin"},
                  proxy="http://127.0.0.1:7897", timeout=25.0,
                  headers={"User-Agent":"TianqiongCatalog/1.0 (research)"})
    d = r.json()
    pg = d["query"]["pages"][0]
    print("OK", r.status_code, round(time.time()-t0, 1), "s")
    print("title:", pg.get("title"))
    print("extract:", (pg.get("extract") or "")[:200])
except Exception as exc:
    print("FAIL", type(exc).__name__, exc)
