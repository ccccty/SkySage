"""采集管道：抓取 -> 解析 -> 落库 -> 写 runs 记录。

当前实现：
- crawl_xianyu：从种子商品的 recommend 列表批量抓，落库并写 runs；
- seed：单次种子采集（CLI seed 用）；
- fetch_one：单条详情采集（CLI fetch / API 兜底用）。
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from ..adapters.base import FetchOutcome
from ..core import registry
from ..core.config import load_keywords
from ..core.errors import PlatformNotSupported, SourcingError
from ..core.types import Item, Seller
from ..storage import db

logger = logging.getLogger("sourcing.pipeline")

# 库里还没有种子商品时，用这条已验证可用的闲鱼商品兜底
DEFAULT_SEED_IDS = ["985946916806"]


def _dedupe(items: list[Item]) -> list[Item]:
    """同一次抓取里可能有重复 item_id（推荐流 + 详情），保序去重。"""
    seen: set[str] = set()
    out: list[Item] = []
    for item in items:
        if item.item_id in seen:
            continue
        seen.add(item.item_id)
        out.append(item)
    return out


def _matches_keyword(item: Item, keyword: str | None) -> bool:
    if not keyword:
        return True
    needle = keyword.strip().lower()
    haystack = " ".join(filter(None, [item.title, item.desc, " ".join(item.keywords or [])])).lower()
    return needle in haystack


def _is_excluded(item: Item, terms: list[str]) -> bool:
    """关键词表里的 exclude（收购/求购/招代理/代下单）直接丢掉。"""
    if not terms:
        return False
    haystack = f"{item.title or ''} {item.desc or ''}"
    return any(term and term in haystack for term in terms)


def persist_outcome(
    outcome: FetchOutcome,
    *,
    keyword: str | None = None,
    apply_exclude: bool = False,
    record_prices: bool = True,
) -> dict[str, Any]:
    """把一次抓取结果写库（items / sellers / price_history / raw_payloads）。"""
    items = _dedupe(outcome.items)
    filtered = [item for item in items if _matches_keyword(item, keyword)]
    skipped_keyword = len(items) - len(filtered)
    if apply_exclude:
        terms = load_keywords().get("exclude_keywords", [])
        before = len(filtered)
        filtered = [item for item in filtered if not _is_excluded(item, terms)]
        skipped_keyword += before - len(filtered)

    counters = db.write_batch(filtered, outcome.sellers, record_prices=record_prices)

    for raw in outcome.raw:
        try:
            db.save_raw_payload(raw.platform, raw.item_id, raw.kind, raw.body)
        except OSError as exc:  # 落盘失败不应打断入库
            logger.warning("原始响应落盘失败 %s/%s: %s", raw.platform, raw.item_id, exc)

    return {
        "items_seen": len(items),
        "items_kept": len(filtered),
        "items_created": counters["created"],
        "items_updated": counters["updated"],
        "prices_recorded": counters["prices"],
        "sellers": counters["sellers"],
        "raw_payloads": len(outcome.raw),
        "note": outcome.note,
    }


def fetch_one(item_id: str, platform: str = "xianyu", *, via_mtop: bool = False) -> dict[str, Any]:
    """单条详情采集（CLI fetch）。via_mtop=True 走 mtop 接口（需登录 cookie）。"""
    adapter = registry.get(platform)
    run_id = db.create_run(platform, "fetch")
    if via_mtop:
        if not hasattr(adapter, "fetch_item_mtop"):
            raise PlatformNotSupported(f"{platform} 不支持 mtop 通道")
        outcome = adapter.fetch_item_mtop(item_id)
    else:
        outcome = adapter.fetch_item(item_id)
    stats = persist_outcome(outcome)
    db.finish_run(run_id, "success", items_seen=stats["items_seen"], items_upserted=stats["items_created"], note=stats["note"])
    item = db.get_item(platform, str(item_id))
    seller = db.get_seller(platform, item.seller_id) if item and item.seller_id else None
    return {
        "run_id": run_id,
        "platform": platform,
        "item": item.to_dict() if item else None,
        "seller": seller.to_dict() if seller else None,
        "stats": stats,
    }


def seed(item_id: str, platform: str = "xianyu") -> dict[str, Any]:
    """从推荐流批量采集（CLI seed）。"""
    adapter = registry.get(platform)
    run_id = db.create_run(platform, "seed")
    try:
        outcome = adapter.seed_from_recommend(item_id)
        stats = persist_outcome(outcome)
        db.finish_run(
            run_id,
            "success",
            items_seen=stats["items_seen"],
            items_upserted=stats["items_created"],
            note=stats["note"],
        )
    except SourcingError as exc:
        db.finish_run(run_id, "failed", error=str(exc))
        raise
    except Exception as exc:
        db.finish_run(run_id, "failed", error=f"{type(exc).__name__}: {exc}")
        raise
    return {
        "run_id": run_id,
        "platform": platform,
        "seed": str(item_id),
        "stats": stats,
        "items_total": db.count_items(platform),
        "sellers_total": db.count_sellers(platform),
    }


# 下架/不存在的上游提示词（mtop ret 或解析错误里出现即判定下架）
OFFLINE_HINTS = (
    "已下架",
    "不存在",
    "ITEM_NOT_EXIST",
    "ITEM_DELETE",
    "ITEM_OFFLINE",
    "宝贝已删除",
    "item not found",
)


def _looks_offline(error: Exception | str) -> bool:
    text = str(error)
    return any(hint in text for hint in OFFLINE_HINTS)


def refresh_item(item_id: str, platform: str = "xianyu") -> dict[str, Any]:
    """价格复检一条商品：优先 mtop，失败退回浏览器；顺带做下架检测。

    返回 {"status": ok|offline|failed, "price", "old_price", "flag", "error"}
    """
    adapter = registry.get(platform)
    outcome = None
    last_error: Exception | None = None

    # 有 _m_h5_tk 就能走 mtop（detail 免登录），比浏览器快一个数量级
    prefer_mtop = hasattr(adapter, "fetch_item_mtop") and bool(
        getattr(adapter, "login_ready", lambda: False)()
    )
    if prefer_mtop:
        try:
            outcome = adapter.fetch_item_mtop(item_id)
        except SourcingError as exc:
            last_error = exc
            logger.warning("mtop 复检失败 %s: %s（退回浏览器）", item_id, exc)
    if outcome is None:
        try:
            outcome = adapter.fetch_item(item_id)
        except SourcingError as exc:
            last_error = exc
            if _looks_offline(exc):
                db.set_item_status(platform, item_id, "off")
                logger.info("判定下架: %s（%s）", item_id, exc)
                return {"item_id": item_id, "status": "offline", "error": str(exc)}
            return {"item_id": item_id, "status": "failed", "error": str(exc)}

    if outcome.items and _looks_offline(outcome.note or ""):
        db.set_item_status(platform, item_id, "off")
        return {"item_id": item_id, "status": "offline", "error": outcome.note}

    old = db.get_item(platform, item_id)
    old_price = old.price if old else None
    stats = persist_outcome(outcome, record_prices=False)
    new_price = outcome.items[0].price if outcome.items else None

    flag = None
    if old_price and new_price:
        if new_price < old_price - 1e-9:
            flag = "price_drop"
        elif new_price > old_price + 1e-9:
            flag = "price_up"
    if new_price:
        db.record_price(platform, item_id, new_price, force=True, flag=flag)
    db.set_item_status(platform, item_id, "on")
    return {
        "item_id": item_id,
        "status": "ok",
        "price": new_price,
        "old_price": old_price,
        "flag": flag,
        "changed": flag is not None,
        "stats": stats,
    }


def enrich(limit: int = 40, platform: str = "xianyu") -> dict[str, Any]:
    """补全卖家信息：对 seller_id 为空的商品逐条渲染详情页。

    顺便回填 browse_cnt / category_id / prov（详情比推荐卡字段全），
    但地区若已有值就保留（卡片地区更贴近「货源所在地」）。
    """
    adapter = registry.get(platform)
    candidates = db.items_missing_seller(platform, limit)
    existing = {item.item_id: item for item in candidates}
    run_id = db.create_run(platform, "enrich", pages=len(candidates))
    enriched = 0
    failed = 0
    updated = 0
    errors: list[str] = []
    if not candidates:
        db.finish_run(run_id, "success", note="没有待补全的商品")
        return {
            "run_id": run_id,
            "platform": platform,
            "requested": 0,
            "enriched": 0,
            "failed": 0,
            "items_updated": 0,
            "sellers_total": db.count_sellers(platform),
            "errors": [],
            "note": "没有待补全的商品",
        }

    try:
        results = adapter.enrich_many([item.item_id for item in candidates])
    except SourcingError as exc:
        db.finish_run(run_id, "failed", error=str(exc))
        raise
    except Exception as exc:
        db.finish_run(run_id, "failed", error=f"{type(exc).__name__}: {exc}")
        raise

    for item_id, outcome, error in results:
        if outcome is None:
            failed += 1
            errors.append(f"{item_id}: {error}")
            logger.warning("补全失败 %s: %s", item_id, error)
            continue
        for item in outcome.items:
            old = existing.get(item.item_id)
            if old is not None:
                if old.prov:
                    item.prov = old.prov
                if old.city:
                    item.city = old.city
        stats = persist_outcome(outcome)
        enriched += 1
        updated += stats["items_updated"]

    note = f"补全 {enriched}/{len(candidates)} 条，失败 {failed} 条"
    db.finish_run(
        run_id,
        "success" if enriched else "failed",
        items_seen=len(candidates),
        items_upserted=updated,
        note=note,
        error="；".join(errors[:5]) or None,
    )
    return {
        "run_id": run_id,
        "platform": platform,
        "requested": len(candidates),
        "enriched": enriched,
        "failed": failed,
        "items_updated": updated,
        "sellers_total": db.count_sellers(platform),
        "items_total": db.count_items(platform),
        "errors": errors[:10],
        "note": note,
    }


def _seed_item_ids(pages: int) -> list[str]:
    """选种子商品：优先库里浏览数高的（有 seller_id 说明抓过详情）。"""
    limit = max(pages, 1)
    with db.session() as conn:
        rows = conn.execute(
            "SELECT item_id FROM items WHERE platform = 'xianyu' AND seller_id IS NOT NULL "
            "ORDER BY browse_cnt IS NULL, browse_cnt DESC LIMIT ?",
            (limit * 2,),
        ).fetchall()
    seeds = [str(row["item_id"]) for row in rows]
    for fallback in DEFAULT_SEED_IDS:
        if len(seeds) >= limit:
            break
        if fallback not in seeds:
            seeds.append(fallback)
    return seeds[:limit]


def crawl_xianyu(keyword: str | None = None, pages: int = 1, *, run_id: str | None = None) -> str:
    """闲鱼采集：种子商品的推荐流 + 落库 + runs 记录，返回 run_id。

    当前闲鱼搜索要登录态，所以「按关键词采集」的实现是：
    从种子商品抓推荐流，再用 keyword 过滤标题/描述/关键词。
    """
    pages = max(int(pages or 1), 1)
    run_id = run_id or db.create_run("xianyu", "crawl", keyword=keyword, pages=pages)
    try:
        adapter = registry.get("xianyu")
        total_seen = 0
        total_created = 0
        notes: list[str] = []
        for seed_id in _seed_item_ids(pages):
            outcome = adapter.seed_from_recommend(seed_id)
            stats = persist_outcome(outcome, keyword=keyword, apply_exclude=True)
            total_seen += stats["items_seen"]
            total_created += stats["items_created"]
            notes.append(f"seed {seed_id}: 抓 {stats['items_seen']} 条，留 {stats['items_kept']}，新增 {stats['items_created']}")
        if total_created == 0 and keyword:
            notes.append(f"关键词 {keyword} 未命中，建议换词或先 seed 扩大样本")
        db.finish_run(run_id, "success", items_seen=total_seen, items_upserted=total_created, note="；".join(notes))
    except SourcingError as exc:
        db.finish_run(run_id, "failed", error=str(exc))
        logger.warning("闲鱼采集失败: %s", exc)
    except Exception as exc:
        db.finish_run(run_id, "failed", error=f"{type(exc).__name__}: {exc}")
        logger.exception("闲鱼采集异常")
    return run_id


def crawl_xianyu_search(
    keywords: list[str], pages: int = 1, size: int = 30, *, run_id: str | None = None
) -> str:
    """按关键词走 mtop 搜索批量采集（需要登录态）。

    与 crawl_xianyu（推荐流种子）互补：种子拿的是"相关推荐"，搜索拿的是"关键词命中"，
    后者才是按类目铺量的入口。登录态缺失时 adapter.search 抛 LoginRequired，这里落成 failed run。
    """
    pages = max(int(pages or 1), 1)
    size = max(int(size or 30), 1)
    keywords = [word for word in (keywords or []) if word and word.strip()]
    if not keywords:
        raise PlatformNotSupported("搜索采集需要至少一个关键词")
    run_id = run_id or db.create_run("xianyu", "crawl_search", keyword=",".join(keywords), pages=pages)
    total_seen = 0
    total_created = 0
    notes: list[str] = []
    try:
        adapter = registry.get("xianyu")
        for keyword in keywords:
            for page in range(1, pages + 1):
                result = adapter.search(keyword, page=page, size=size)
                outcome = FetchOutcome(items=list(result.items), note=result.note)
                stats = persist_outcome(outcome, keyword=keyword)
                total_seen += stats["items_seen"]
                total_created += stats["items_created"]
                notes.append(
                    f"{keyword} p{page}: {len(result.items)} 条，新增 {stats['items_created']}，"
                    f"总命中 {result.total}"
                )
                if not result.items:
                    break
        db.finish_run(
            run_id, "success", items_seen=total_seen, items_upserted=total_created, note="；".join(notes)
        )
    except SourcingError as exc:
        db.finish_run(run_id, "failed", error=str(exc))
        logger.warning("闲鱼搜索采集失败: %s", exc)
    except Exception as exc:  # 兜底，避免把异常抛给 CLI
        db.finish_run(run_id, "failed", error=f"{type(exc).__name__}: {exc}")
        logger.exception("闲鱼搜索采集异常")
    return run_id


def _crawl_baidu(keyword: str | None = None, pages: int = 1, *, run_id: str | None = None) -> str:
    """百度热搜采集：抓实时榜 -> 按关键词过滤 -> 落库。"""
    run_id = run_id or db.create_run("baidu", "crawl", keyword=keyword, pages=pages)
    try:
        adapter = registry.get("baidu")
        result = adapter.search(keyword or "", page=1, size=200)
        outcome = FetchOutcome(items=list(result.items), note=result.note)
        stats = persist_outcome(outcome, keyword=keyword)
        db.finish_run(run_id, "success", items_seen=stats["items_seen"], items_upserted=stats["items_created"], note=result.note)
    except SourcingError as exc:
        db.finish_run(run_id, "failed", error=str(exc))
        logger.warning("百度热搜采集失败: %s", exc)
    except Exception as exc:
        db.finish_run(run_id, "failed", error=f"{type(exc).__name__}: {exc}")
        logger.exception("百度热搜采集异常")
    return run_id


def crawl(platform: str, keyword: str | None = None, pages: int = 1, *, run_id: str | None = None) -> str:
    """统一采集入口（API POST /crawl/{platform} 用）。"""
    if platform == "xianyu":
        return crawl_xianyu(keyword, pages, run_id=run_id)
    if platform == "baidu":
        return _crawl_baidu(keyword, pages, run_id=run_id)
    raise PlatformNotSupported(f"{platform} 未接入，暂不支持采集")


def crawl_async(platform: str, keyword: str | None = None, pages: int = 1) -> str:
    """后台线程跑采集，立刻返回 run_id（HTTP 端点不阻塞十几秒）。"""
    run_id = db.create_run(platform, "crawl", keyword=keyword, pages=max(int(pages or 1), 1))
    thread = threading.Thread(
        target=crawl,
        args=(platform, keyword, pages),
        kwargs={"run_id": run_id},
        name=f"crawl-{platform}-{run_id}",
        daemon=True,
    )
    thread.start()
    return run_id
