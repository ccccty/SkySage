"""命令行入口：doctor / fetch / seed / crawl / serve。

用法（cwd 必须是 sourcing/ 项目根）：
    python -m sourcing.cli doctor
    python -m sourcing.cli fetch 985946916806
    python -m sourcing.cli seed 985946916806
    python -m sourcing.cli crawl xianyu --keyword 美容院护理 --pages 1
    python -m sourcing.cli serve --port 8700
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
import unicodedata
from typing import Any, Sequence

from .adapters import load_adapters
from .core import registry
from .core.config import PROJECT_ROOT, SETTINGS_PATH, db_path, load_settings, raw_dir
from .core.errors import SourcingError
from .core.http import browser_kernel_info, network_summary
from .services import pipeline
from .storage import db

logger = logging.getLogger("sourcing.cli")


def _bootstrap() -> None:
    """Windows 控制台默认 GBK，强制 UTF-8 才能正常打印中文。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass


def _dump(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _pad(text: str, width: int) -> str:
    return text + " " * max(width - _width(text), 0)


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    cells = [[str(value) for value in row] for row in rows]
    widths = [
        max([_width(headers[i])] + [_width(row[i]) for row in cells] if cells else [_width(headers[i])])
        for i in range(len(headers))
    ]
    lines = ["  ".join(_pad(headers[i], widths[i]) for i in range(len(headers)))]
    lines.append("  ".join("-" * widths[i] for i in range(len(headers))))
    for row in cells:
        lines.append("  ".join(_pad(row[i], widths[i]) for i in range(len(row))))
    return "\n".join(lines)


# ---------------------------------------------------------------- doctor
def cmd_doctor(args: argparse.Namespace) -> int:
    settings = load_settings()
    print("== 运行时 ==")
    print(f"python      : {sys.executable}")
    print(f"version     : {sys.version.split()[0]}")
    print(f"project_root: {PROJECT_ROOT}")
    print(f"settings    : {SETTINGS_PATH} ({'已加载' if settings else '缺失'})")
    print(f"raw_dir     : {raw_dir()}")
    try:
        import importlib.metadata as metadata

        print(f"scrapling   : {metadata.version('scrapling')}")
        print(f"starlette   : {metadata.version('starlette')}")
        print(f"uvicorn     : {metadata.version('uvicorn')}")
    except Exception as exc:  # 版本号拿不到不影响 doctor
        print(f"依赖版本    : 读取失败（{exc}）")

    print("\n== 网络 profile（来源 config/settings.toml）==")
    print(
        _table(
            ["platform", "profile", "proxy", "timeout", "retries", "rps"],
            [
                [row["platform"], row["profile"], row["proxy"], row["timeout"], row["retries"], row["rps"]]
                for row in network_summary(registry.names())
            ],
        )
    )

    print("\n== 浏览器内核 ==")
    kernel = browser_kernel_info()
    print(f"PLAYWRIGHT_BROWSERS_PATH: {kernel['path']}")
    print(f"exists                  : {kernel['exists']}")
    print(f"kernels                 : {', '.join(kernel['kernels']) or '（空）'}")

    print("\n== 存储 ==")
    path = db_path()
    print(f"db_path: {path}")
    print(f"exists : {path.exists()}")
    counts = db.platform_counts()
    rows = [[platform, info["items"], info["sellers"]] for platform, info in sorted(counts.items())]
    rows.append(["合计", db.count_items(), db.count_sellers()])
    print(_table(["platform", "items", "sellers"], rows))

    print("\n== 平台能力 ==")
    print(
        _table(
            ["name", "label", "item", "search", "seller", "note"],
            [[m["name"], m["label"], m["item"], m["search"], m["seller"], m["note"]] for m in registry.platforms_meta()],
        )
    )
    return 0


# ---------------------------------------------------------------- fetch / seed
def cmd_fetch(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    result = pipeline.fetch_one(args.item_id, args.platform, via_mtop=getattr(args, "via_mtop", False))
    elapsed = time.perf_counter() - started
    item = result["item"] or {}
    print(f"平台      : {result['platform']}")
    print(f"通道      : {'mtop' if getattr(args, 'via_mtop', False) else 'browser'}")
    print(f"耗时      : {elapsed:.2f}s")
    print(f"run_id    : {result['run_id']}")
    print(f"入库 item : {item.get('item_id')} {item.get('title')}")
    print(f"stats     : {json.dumps(result['stats'], ensure_ascii=False)}")
    print(f"items 行数: {db.count_items(result['platform'])}  sellers 行数: {db.count_sellers(result['platform'])}")
    print("\n== item（契约字段）==")
    _dump(result["item"])
    print("\n== seller（契约字段）==")
    _dump(result["seller"])
    return 0


def cmd_seed(args: argparse.Namespace) -> int:
    result = pipeline.seed(args.item_id, args.platform)
    print(f"平台      : {result['platform']}")
    print(f"种子      : {result['seed']}")
    print(f"run_id    : {result['run_id']}")
    print(f"stats     : {json.dumps(result['stats'], ensure_ascii=False)}")
    print(f"items 行数: {result['items_total']}  sellers 行数: {result['sellers_total']}")
    return 0


def cmd_crawl(args: argparse.Namespace) -> int:
    keywords = [word.strip() for word in str(args.keywords or "").split(",") if word.strip()]
    if args.platform == "xianyu" and (args.via_search or keywords):
        targets = keywords or [word.strip() for word in str(args.keyword or "护理").split(",") if word.strip()]
        run_id = pipeline.crawl_xianyu_search(targets, args.pages, args.size)
    else:
        run_id = pipeline.crawl(args.platform, args.keyword, args.pages)
    record = db.get_run(run_id) or {}
    print(f"run_id    : {run_id}")
    print(f"status    : {record.get('status')}")
    print(f"keyword   : {record.get('keyword')}")
    print(f"seen/新增 : {record.get('items_seen')} / {record.get('items_upserted')}")
    if record.get("note"):
        print(f"note      : {record['note']}")
    if record.get("error"):
        print(f"error     : {record['error']}")
    print(f"items 行数: {db.count_items(args.platform)}  sellers 行数: {db.count_sellers(args.platform)}")
    return 0 if record.get("status") == "success" else 2


def cmd_enrich(args: argparse.Namespace) -> int:
    result = pipeline.enrich(args.limit, args.platform)
    print(f"平台        : {result['platform']}")
    print(f"run_id      : {result['run_id']}")
    print(f"待补全/成功 : {result['requested']} / {result['enriched']}（失败 {result['failed']}）")
    print(f"卖家行数    : {result['sellers_total']}  items 行数: {result.get('items_total', db.count_items(result['platform']))}")
    if result["errors"]:
        print("失败样例    :")
        for line in result["errors"][:5]:
            print(f"  - {line}")
    return 0 if result["enriched"] > 0 or result["requested"] == 0 else 2


def cmd_login(args: argparse.Namespace) -> int:
    """唯一需要人工的入口：打开有头浏览器，等扫码登录，落盘 cookie。"""
    adapter = registry.get(args.platform)
    if not hasattr(adapter, "login_interactive"):
        print(f"{args.platform} 不支持登录命令", file=sys.stderr)
        return 2
    print(f"即将打开浏览器窗口（{args.platform}），请在窗口里扫码登录；最多等待 {args.timeout}s")
    cookies = adapter.login_interactive(timeout=args.timeout, poll=args.poll, headless=args.headless)
    if not cookies:
        print("未检测到登录成功（超时退出），浏览器已关闭。重试：python -m sourcing.cli login --platform xianyu", file=sys.stderr)
        return 2
    from .core.mtop import MTopClient

    client = MTopClient(cookies)
    path = client.save_cookies()
    print(f"登录成功：{len(cookies)} 个 cookie")
    print(f"_m_h5_tk : {'有' if client.token else '无'}")
    print(f"已保存    : {path}")
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    from .services.scheduler import WatchScheduler

    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s] %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        force=True,
    )
    keywords = [word.strip() for word in (args.keywords or "").split(",") if word.strip()]
    scheduler = WatchScheduler(
        interval=args.interval,
        platform=args.platform,
        limit=args.limit,
        keywords=keywords or None,
    )
    print(
        f"watch 启动：platform={args.platform} interval={args.interval}s "
        f"limit={args.limit} rounds={args.rounds or '∞'} keywords={keywords or '全部'}"
    )
    results = scheduler.run_forever(rounds=args.rounds)
    for result in results:
        print(
            f"round {result.round_index}: candidates={result.candidates} ok={result.refreshed} "
            f"off={result.offlined} failed={result.failed} changed={result.price_changed} "
            f"drop={result.price_dropped} snapshots={result.snapshots}"
        )
    print(f"price_history 行数: {db.price_snapshot_count(args.platform)}")
    return 0


def _start_intel_loop(interval: int) -> None:
    """后台定时情报采集：默认 30 分钟一轮，SOURCING_INTEL_INTERVAL=0 可关掉。"""
    import os
    import threading
    import time

    from .services import intel

    if interval <= 0:
        return

    def loop() -> None:
        time.sleep(90)  # 等 RSS 预热的浏览器任务先跑完
        while True:
            try:
                report = intel.collect(per_platform=15)
                logger.info("情报定时采集完成: %s 条", report.get("items"))
            except Exception as exc:  # 定时任务不能把进程搞崩
                logger.warning("情报定时采集失败: %s", exc)
            time.sleep(interval)

    threading.Thread(target=loop, name="intel-collect", daemon=True).start()
    logger.info("情报定时采集已启动，间隔 %ss", interval)


def cmd_serve(args: argparse.Namespace) -> int:
    import os

    import uvicorn

    from .api.app import create_app

    _start_intel_loop(int(os.environ.get("SOURCING_INTEL_INTERVAL", "1800") or 0))
    print(f"serving on http://{args.host}:{args.port}  (db={db_path()})")
    print(f"hub (中转站): http://{args.host}:{args.port}/")
    print(f"intel board: http://{args.host}:{args.port}/intel")
    print(f"hot board  : http://{args.host}:{args.port}/hot")
    uvicorn.run(create_app(), host=args.host, port=args.port, log_level=args.log_level)
    return 0


# ---------------------------------------------------------------- 入口
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sourcing", description="多平台货源采集与决策系统")
    sub = parser.add_subparsers(dest="command", required=True)

    doctor = sub.add_parser("doctor", help="打印运行时/网络/浏览器/DB/能力概况")
    doctor.set_defaults(func=cmd_doctor)

    fetch = sub.add_parser("fetch", help="抓单条详情并入库存")
    fetch.add_argument("item_id")
    fetch.add_argument("--platform", default="xianyu")
    fetch.add_argument("--via-mtop", action="store_true", help="走 mtop 接口（需先 login）")
    fetch.set_defaults(func=cmd_fetch)

    seed = sub.add_parser("seed", help="从种子商品的推荐流批量入库")
    seed.add_argument("item_id")
    seed.add_argument("--platform", default="xianyu")
    seed.set_defaults(func=cmd_seed)

    crawl = sub.add_parser("crawl", help="按平台采集（闲鱼走种子推荐流）")
    crawl.add_argument("platform", choices=["xianyu", "baidu"])
    crawl.add_argument("--keyword", default=None)
    crawl.add_argument("--pages", type=int, default=1)
    crawl.add_argument("--keywords", default=None, help="逗号分隔的多个关键词（走搜索接口，需登录态）")
    crawl.add_argument("--via-search", action="store_true", help="闲鱼按关键词走 mtop 搜索采集")
    crawl.add_argument("--size", type=int, default=30, help="每页条数（搜索）")
    crawl.set_defaults(func=cmd_crawl)

    enrich = sub.add_parser("enrich", help="补全 seller_id 为空的商品（逐条渲染详情页）")
    enrich.add_argument("--limit", type=int, default=40)
    enrich.add_argument("--platform", default="xianyu")
    enrich.set_defaults(func=cmd_enrich)

    login = sub.add_parser("login", help="扫码登录闲鱼并保存 cookie（唯一需要人工的命令）")
    login.add_argument("--platform", default="xianyu")
    login.add_argument("--timeout", type=int, default=300, help="等待扫码的秒数")
    login.add_argument("--poll", type=float, default=3.0, help="轮询间隔（秒）")
    login.add_argument("--headless", action="store_true", help="无头模式（仅自测超时用）")
    login.set_defaults(func=cmd_login)

    watch = sub.add_parser("watch", help="定时复检价格与下架")
    watch.add_argument("--interval", type=int, default=1800)
    watch.add_argument("--limit", type=int, default=30)
    watch.add_argument("--keywords", default="")
    watch.add_argument("--platform", default="xianyu")
    watch.add_argument("--rounds", type=int, default=None, help="跑几轮后退出（默认一直跑）")
    watch.set_defaults(func=cmd_watch)

    serve = sub.add_parser("serve", help="启动 HTTP 服务")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8700)
    serve.add_argument("--log-level", default="info")
    serve.set_defaults(func=cmd_serve)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    _bootstrap()
    load_adapters()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        db.init_db()
        return int(args.func(args) or 0)
    except SourcingError as exc:
        print(f"[{exc.code}] {exc.message}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("已中断", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
