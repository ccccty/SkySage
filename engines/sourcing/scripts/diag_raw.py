import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / "browsers"))
from patchright.sync_api import sync_playwright

PROFILE = str(ROOT / "data" / "state" / "profile_xianyu")
SHOT = str(ROOT / "data" / "state" / "verify_shot.png")
URL = "https://www.goofish.com/search?q=%E6%8A%A4%E7%90%86"

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(PROFILE, headless=False, viewport={"width": 1400, "height": 900})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(URL, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(9000)
    page.screenshot(path=SHOT)
    print("TITLE:", page.title()[:80])
    print("URL:", page.url[:110])
    print("TEXT:", page.inner_text("body")[:300].replace(chr(10), " "))
    print("SHOT:", SHOT)
    ctx.close()
