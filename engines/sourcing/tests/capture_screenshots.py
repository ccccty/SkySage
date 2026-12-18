import os, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / "browsers"))
from playwright.sync_api import sync_playwright

OUT = str(ROOT / "docs" / "shots")
os.makedirs(OUT, exist_ok=True)
BASE = "http://127.0.0.1:5666"
pages = [
    ("board", "/sourcing/board"),
    ("items", "/sourcing/items"),
    ("sellers", "/sourcing/sellers"),
    ("opportunities", "/sourcing/opportunities"),
]
with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    ctx = b.new_context(viewport={"width": 1600, "height": 1000}, locale="zh-CN")
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:120]))
    pg.on("console", lambda m: errs.append("console:" + m.text[:100]) if m.type == "error" else None)
    for name, path in pages:
        pg.goto(BASE + path, wait_until="domcontentloaded", timeout=45000)
        pg.wait_for_timeout(6000)
        pg.screenshot(path=os.path.join(OUT, name + ".png"))
        print(f"[ok] {name} url={pg.url[:70]} errors={len(errs)}")
        for e in errs[:3]:
            print("   ", e)
        errs.clear()
    b.close()
