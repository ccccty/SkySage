"""打开有头浏览器到闲鱼搜索页，等用户过风控滑块，然后保存 cookie。

用法：python scripts/verify_session.py [--seconds 180]
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sourcing.core.http import open_browser  # noqa: E402

PROFILE = ROOT / "data" / "state" / "profile_xianyu"
STATE = ROOT / "data" / "state" / "xianyu_cookies.json"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=180)
    ap.add_argument("--url", default="https://www.goofish.com/search?q=%E6%8A%A4%E7%90%86")
    args = ap.parse_args()

    PROFILE.mkdir(parents=True, exist_ok=True)
    print("打开浏览器…请在窗口里完成验证（滑块/短信），完成后等待倒计时结束即可")
    with open_browser("xianyu", headless=False, user_data_dir=str(PROFILE)) as session:
        session.fetch(args.url, wait=4000)
        for i in range(args.seconds, 0, -10):
            cookies = {c["name"]: c["value"] for c in session.context.cookies()}
            print(f"  剩余 {i}s | cookie={len(cookies)} | _m_h5_tk={'有' if '_m_h5_tk' in cookies else '无'}", flush=True)
            time.sleep(min(10, i))
        cookies = {c["name"]: c["value"] for c in session.context.cookies()}
    import json

    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(
        json.dumps({"cookies": cookies, "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "source": "verify_session"},
                   ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(f"已保存 {len(cookies)} 个 cookie -> {STATE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
