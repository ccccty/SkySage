"""定时复检调度：只用标准库 threading + time（环境里没有 APScheduler，也不许装）。

每个 interval 秒跑一轮：
1. 取 last_seen 超过 interval*2 的在售商品（默认 30 条上限）；
2. 逐条复检价格（优先 mtop，失败退回浏览器）；
3. 价格有变写入 price_history 并打 price_drop / price_up 标记；
4. 详情提示「已下架/不存在」时把 items.status 置 off（下架检测）。
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from ..core.types import Item, iso_now
from ..storage import db

logger = logging.getLogger("sourcing.scheduler")

RefreshFn = Callable[[str, str], dict[str, Any]]


@dataclass
class RoundResult:
    """一轮复检的统计。"""

    round_index: int
    ran_at: str
    interval: int
    candidates: int = 0
    refreshed: int = 0
    failed: int = 0
    offlined: int = 0
    price_changed: int = 0
    price_dropped: int = 0
    snapshots: int = 0
    aborted: bool = False
    details: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "round": self.round_index,
            "ran_at": self.ran_at,
            "interval": self.interval,
            "candidates": self.candidates,
            "refreshed": self.refreshed,
            "failed": self.failed,
            "offlined": self.offlined,
            "price_changed": self.price_changed,
            "price_dropped": self.price_dropped,
            "snapshots": self.snapshots,
            "aborted": self.aborted,
        }


class WatchScheduler:
    """轮询式复检器。refresh_fn 可注入，便于测试替身。"""

    def __init__(
        self,
        *,
        interval: int = 1800,
        platform: str = "xianyu",
        limit: int = 30,
        keywords: Iterable[str] | None = None,
        refresh_fn: RefreshFn | None = None,
    ) -> None:
        self.interval = max(int(interval or 1800), 10)
        self.platform = platform
        self.limit = max(int(limit or 30), 1)
        self.keywords = [str(word).strip() for word in (keywords or []) if str(word).strip()]
        if refresh_fn is None:
            from .pipeline import refresh_item  # 延迟导入，避免循环

            refresh_fn = refresh_item
        self.refresh_fn: RefreshFn = refresh_fn
        self.max_consecutive_failures = 3  # 连续失败这么多条就熔断（多半是登录态/限流）
        self._stop = threading.Event()
        self._rounds = 0

    # ---------------------------------------------------------------- 候选
    def _matches(self, item: Item) -> bool:
        if not self.keywords:
            return True
        haystack = f"{item.title or ''} {' '.join(item.keywords or [])}"
        return any(word in haystack for word in self.keywords)

    def candidates(self) -> list[Item]:
        stale = db.items_stale(self.platform, self.interval * 2, self.limit)
        if not self.keywords:
            return stale
        matched = [item for item in stale if self._matches(item)]
        if matched or not stale:
            return matched
        # 关键词过滤后为空就退回全部 stale，避免 watch 空转
        logger.info("关键词 %s 未命中任何 stale 商品，本轮改为全量复检", self.keywords)
        return stale

    # ---------------------------------------------------------------- 一轮
    def run_round(self) -> RoundResult:
        result = RoundResult(round_index=self._rounds + 1, ran_at=iso_now(), interval=self.interval)
        todo = self.candidates()
        result.candidates = len(todo)
        before = db.price_snapshot_count(self.platform)
        consecutive = 0
        for item in todo:
            try:
                detail = self.refresh_fn(item.item_id, self.platform)
            except Exception as exc:  # 单条异常不能中断整轮
                result.failed += 1
                logger.warning("[复检异常] %s: %s", item.item_id, exc)
                result.details.append({"item_id": item.item_id, "status": "failed", "error": str(exc)})
                continue
            result.details.append(detail)
            status = detail.get("status")
            if status == "ok":
                result.refreshed += 1
                flag = detail.get("flag")
                if flag:
                    result.price_changed += 1
                    if flag == "price_drop":
                        result.price_dropped += 1
                logger.info(
                    "[复检] %s 价格 %s -> %s%s",
                    item.item_id,
                    detail.get("old_price"),
                    detail.get("price"),
                    f"（{flag}）" if flag else "（无变化）",
                )
            elif status == "offline":
                result.offlined += 1
                logger.info("[下架] %s %s", item.item_id, detail.get("error") or "")
            else:
                result.failed += 1
                logger.warning("[失败] %s %s", item.item_id, detail.get("error") or "")
            consecutive = consecutive + 1 if status != "ok" else 0
            if consecutive >= self.max_consecutive_failures:
                result.aborted = True
                logger.error(
                    "[熔断] 连续 %s 条失败，判定上游要求登录态/被限流，结束本轮；"
                    "请先 python -m sourcing.cli login --platform xianyu",
                    consecutive,
                )
                break
        result.snapshots = max(db.price_snapshot_count(self.platform) - before, 0)
        self._rounds += 1
        logger.info(
            "[本轮] #%s 候选=%s 成功=%s 下架=%s 失败=%s 变价=%s(降 %s) 快照=%s",
            result.round_index,
            result.candidates,
            result.refreshed,
            result.offlined,
            result.failed,
            result.price_changed,
            result.price_dropped,
            result.snapshots,
        )
        return result

    # ---------------------------------------------------------------- 循环
    def run_forever(self, rounds: int | None = None) -> list[RoundResult]:
        """循环执行；rounds 给定时跑完指定轮数退出（测试/验收用）。"""
        results: list[RoundResult] = []
        while not self._stop.is_set():
            results.append(self.run_round())
            if rounds is not None and len(results) >= max(int(rounds), 1):
                break
            if self._stop.wait(self.interval):
                break
        return results

    def stop(self) -> None:
        self._stop.set()
