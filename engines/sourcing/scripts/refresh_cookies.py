"""用持久化 profile 刷新 cookie（无需扫码），写回 state/xianyu_cookies.json。"""
import json, os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / "browsers"))
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
from sourcing.core.http import open_browser

PROFILE = ROOT / "data" / "state" / "profile_xianyu"
STATE = ROOT / "data" / "state" / "xianyu_cookies.json"

with open_browser("xianyu", headless=True, user_data_dir=str(PROFILE)) as s:
    s.fetch("https://www.goofish.com/", wait=5000)
    cookies = {c["name"]: c["value"] for c in s.context.cookies()}
    print("cookies:", len(cookies), "| _m_h5_tk:", "_m_h5_tk" in cookies)
    STATE.write_text(json.dumps({"cookies": cookies, "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                 "source": "refresh"}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved ->", STATE)
