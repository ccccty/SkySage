# -*- coding: utf-8 -*-
"""航展现场图片情报采集：抓官方媒体图集/报道页正文图片，落盘并记元数据。

只取公开页面里的正文配图，供研报「图片情报」栏使用；
每张图保留来源页面、发布方、时间与原始地址，图注与出处由图注生成时引用。

用法：
    .venv\Scripts\python.exe -X utf8 scripts\airshow_images.py --pages pages.txt
    .venv\Scripts\python.exe -X utf8 scripts\airshow_images.py --url https://... --slug xinhua_01
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import retrieval  # noqa: E402

OUT = ROOT / "audit" / "airshow-images"
IMG_RE = re.compile(r'<img[^>]+?(?:data-src|data-original|src)\s*=\s*["\']([^"\']+)["\'][^>]*>', re.I)
ALT_RE = re.compile(r'alt\s*=\s*["\']([^"\']*)["\']', re.I)
SKIP = re.compile(r"logo|icon|qrcode|qr_|advert|banner|/ad/|share|weixin|weibo|avatar|pixel|blank|spacer|loading|"
                  r"\.gif($|\?)|\.svg|\.ico", re.I)


def text_of(page):
    title = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", title.group(1))).strip() if title else ""


def grab(url, slug, limit, min_bytes):
    raw, media, entry = retrieval.get_public(url, max_bytes=6_000_000, timeout=12, max_seconds=25)
    if "html" not in media.lower():
        return []
    page = raw.decode("utf-8", "ignore")
    if page.count("\ufffd") > 200:
        page = raw.decode("gbk", "ignore")
    base = entry
    title = text_of(page)
    found, seen, rows = [], set(), []
    for match in IMG_RE.finditer(page):
        tag = match.group(0)
        src = match.group(1).strip()
        if not src or src.startswith("data:"):
            continue
        absolute = urljoin(base, src)
        if SKIP.search(absolute):
            continue
        if not re.search(r"\.(jpe?g|png|webp)(\?|$)", absolute, re.I):
            continue
        key = hashlib.md5(absolute.encode()).hexdigest()[:10]
        if key in seen:
            continue
        seen.add(key)
        alt = ALT_RE.search(tag)
        try:
            blob, ctype, _ = retrieval.get_public(absolute, max_bytes=8_000_000, timeout=12, max_seconds=25)
        except Exception:
            continue
        if not blob or len(blob) < min_bytes:
            continue
        if "image" not in (ctype or "").lower():
            continue
        folder = OUT / slug
        folder.mkdir(parents=True, exist_ok=True)
        ext = ".jpg"
        if "png" in ctype.lower():
            ext = ".png"
        elif "webp" in ctype.lower():
            ext = ".webp"
        path = folder / (key + ext)
        path.write_bytes(blob)
        rows.append({"page": url, "page_title": title, "image_url": absolute,
                     "file": str(path.relative_to(ROOT)), "bytes": len(blob),
                     "alt": (alt.group(1).strip() if alt else ""), "slug": slug})
        if len(rows) >= limit:
            break
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description="航展现场图片采集")
    parser.add_argument("--url", action="append", default=[])
    parser.add_argument("--pages", default="")
    parser.add_argument("--slug", default="")
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--min-bytes", type=int, default=25_000)
    args = parser.parse_args(argv)

    jobs = []
    for url in args.url:
        jobs.append((url, args.slug or re.sub(r"[^a-z0-9]+", "_", urlsplit(url).netloc.lower())[:24]))
    if args.pages:
        for line in Path(args.pages).read_text("utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("|")
            url = parts[0].strip()
            slug = parts[1].strip() if len(parts) > 1 else re.sub(r"[^a-z0-9]+", "_", urlsplit(url).netloc.lower())[:24]
            jobs.append((url, slug))

    manifest = []
    OUT.mkdir(parents=True, exist_ok=True)
    for url, slug in jobs:
        try:
            rows = grab(url, slug, args.limit, args.min_bytes)
        except Exception as exc:  # noqa: BLE001
            print("失败 %s：%s" % (url, str(exc)[:160]))
            continue
        print("%-60s %d 张" % (url[:60], len(rows)))
        manifest.extend(rows)
    path = OUT / "manifest.json"
    old = json.loads(path.read_text("utf-8")) if path.exists() else []
    known = {(r.get("image_url") or "") for r in old}
    merged = old + [r for r in manifest if r["image_url"] not in known]
    path.write_text(json.dumps(merged, ensure_ascii=False, indent=1), encoding="utf-8")
    print("合计 %d 张，新增 %d 张，清单 %s" % (len(merged), len(merged) - len(old), path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
