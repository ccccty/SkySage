"""FastAPI 形态的 HTTP 服务层（严格对齐 docs/API_CONTRACT.md）。

注意：本机 venv 实测未安装 fastapi（只有 starlette 1.10 + uvicorn），
所以直接用 starlette 实现同一套语义：路由、查询参数、CORS、
错误体 {"detail": {"code", "message", "request_id"}}、X-Request-ID 头。
端点函数都是纯函数式 handler，装回 fastapi 后可原样迁移。

所有 GET 端点都是同步函数，由 starlette 放到线程池执行，避免阻塞事件循环
（item 端点的兜底抓取最长十几秒，更不能占事件循环）。
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, Callable

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse
from starlette.responses import JSONResponse as _StarletteJSONResponse
from starlette.responses import Response
from starlette.routing import Route


class JSONResponse(_StarletteJSONResponse):
    """统一 UTF-8 charset：Windows 的 Invoke-WebRequest / 老客户端不带 charset 会按
    ISO-8859-1 解码，导致「江苏」变乱码（字节本身是对的，纯粹是客户端解码问题）。"""

    media_type = "application/json; charset=utf-8"

from ..adapters import load_adapters
from ..core import registry
from ..core.config import PROJECT_ROOT
from ..core.errors import BadRequest, NotFound, PlatformNotSupported, RateLimited, SourcingError
from ..services import analytics, hub, intel, pipeline
from ..storage import db

STATIC_DIR = PROJECT_ROOT / "static"

logger = logging.getLogger("sourcing.api")

load_adapters()

MAX_PAGE_SIZE = 200
ITEM_SORTS = {"price_asc", "price_desc", "newest", "margin_desc"}
ITEM_STATUS = {"on", "off", "all"}
SELLER_SORTS = {"item_count_desc", "avg_price_desc", "good_rate_desc"}
CRAWLABLE = {"xianyu", "baidu"}


# ---------------------------------------------------------------- 参数解析
def _query(request: Request, name: str, default: Any = None) -> Any:
    value = request.query_params.get(name)
    return default if value is None or value == "" else value


def _int_query(request: Request, name: str, default: int, *, minimum: int | None = None, maximum: int | None = None) -> int:
    raw = _query(request, name, None)
    if raw is None:
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise BadRequest(f"参数 {name} 必须是整数: {raw!r}")
    if minimum is not None and value < minimum:
        raise BadRequest(f"参数 {name} 不能小于 {minimum}")
    if maximum is not None:
        value = min(value, maximum)
    return value


def _float_query(request: Request, name: str, default: float | None = None) -> float | None:
    raw = _query(request, name, None)
    if raw is None:
        return default
    try:
        return float(raw)
    except (TypeError, ValueError):
        raise BadRequest(f"参数 {name} 必须是数字: {raw!r}")


def _enum_query(request: Request, name: str, default: str, allowed: set[str]) -> str:
    value = _query(request, name, default)
    if value not in allowed:
        raise BadRequest(f"参数 {name} 只能是 {sorted(allowed)} 之一")
    return value


def _adapter(name: str | None) -> Any:
    """取适配器；未注册平台由 registry 抛 501。"""
    if not name:
        raise BadRequest("缺少平台参数")
    return registry.get(name)


# ---------------------------------------------------------------- 端点
def platforms_endpoint(request: Request) -> JSONResponse:
    return JSONResponse(registry.platforms_meta())


def item_endpoint(request: Request) -> JSONResponse:
    platform = request.path_params["platform"]
    item_id = request.path_params["item_id"]
    adapter = _adapter(platform)
    if not adapter.supports_item:
        raise PlatformNotSupported(f"{adapter.label or platform} 不支持单条详情接口")
    item = db.get_item(platform, item_id)
    if item is not None:
        return JSONResponse(item.to_dict())
    # 库里没有：支持详情的平台现场抓一次；?live=0 可关掉，避免前端误触发抓取
    live = str(_query(request, "live", "1")).lower() not in ("0", "false", "no")
    if not live:
        raise NotFound(f"{platform} 没有 item {item_id} 的记录，请先 CLI fetch 或 POST /crawl")
    pipeline.fetch_one(item_id, platform)
    item = db.get_item(platform, item_id)
    if item is None:
        raise NotFound(f"{platform} 抓取后仍无 item {item_id}")
    return JSONResponse(item.to_dict())


def search_endpoint(request: Request) -> JSONResponse:
    platform = request.path_params["platform"]
    adapter = _adapter(platform)
    keyword = _query(request, "keyword", None)
    page = _int_query(request, "page", 1, minimum=1)
    size = _int_query(request, "size", 20, minimum=1, maximum=MAX_PAGE_SIZE)
    result = adapter.search(keyword, page, size)
    return JSONResponse(result.to_dict())


def seller_endpoint(request: Request) -> JSONResponse:
    platform = request.path_params["platform"]
    seller_id = request.path_params["seller_id"]
    adapter = _adapter(platform)
    if not adapter.supports_seller:
        raise PlatformNotSupported(f"{adapter.label or platform} 不支持卖家接口")
    seller = db.get_seller(platform, seller_id)
    if seller is None:
        raise NotFound(f"{platform} 没有 seller {seller_id} 的记录")
    payload = seller.to_dict()
    # 契约写「卖家与其在售」：Seller 字段平铺，追加 items 数组
    payload["items"] = [item.to_dict() for item in db.items_by_seller(platform, seller_id)]
    return JSONResponse(payload)


def overview_endpoint(request: Request) -> JSONResponse:
    platform = _query(request, "platform", "xianyu")
    _adapter(platform)
    days = _int_query(request, "days", 7, minimum=1, maximum=365)
    return JSONResponse(analytics.overview(platform, days).to_dict())


def items_endpoint(request: Request) -> JSONResponse:
    platform = _query(request, "platform", "xianyu")
    _adapter(platform)
    sort = _enum_query(request, "sort", "newest", ITEM_SORTS)
    status = _enum_query(request, "status", "on", ITEM_STATUS)
    page = _int_query(request, "page", 1, minimum=1)
    size = _int_query(request, "size", 20, minimum=1, maximum=MAX_PAGE_SIZE)
    total, items = db.list_items(
        platform=platform,
        keyword=_query(request, "keyword", None),
        prov=_query(request, "prov", None),
        city=_query(request, "city", None),
        min_price=_float_query(request, "min_price"),
        max_price=_float_query(request, "max_price"),
        sort=sort,
        page=page,
        size=size,
        status=status,
    )
    return JSONResponse(
        {"total": total, "page": page, "size": size, "items": [item.to_dict() for item in items]}
    )


def sellers_endpoint(request: Request) -> JSONResponse:
    platform = _query(request, "platform", "xianyu")
    _adapter(platform)
    sort = _enum_query(request, "sort", "item_count_desc", SELLER_SORTS)
    page = _int_query(request, "page", 1, minimum=1)
    size = _int_query(request, "size", 20, minimum=1, maximum=MAX_PAGE_SIZE)
    total, sellers = db.list_sellers(
        platform=platform, prov=_query(request, "prov", None), sort=sort, page=page, size=size
    )
    return JSONResponse(
        {"total": total, "page": page, "size": size, "sellers": [seller.to_dict() for seller in sellers]}
    )


def opportunities_endpoint(request: Request) -> JSONResponse:
    platform = _query(request, "platform", "xianyu")
    _adapter(platform)
    limit = _int_query(request, "limit", 20, minimum=1, maximum=MAX_PAGE_SIZE)
    return JSONResponse([row.to_dict() for row in analytics.opportunities(platform, limit)])


def runs_endpoint(request: Request) -> JSONResponse:
    limit = _int_query(request, "limit", 20, minimum=1, maximum=200)
    return JSONResponse(db.list_runs(limit))


def health_endpoint(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "items": db.count_items(), "sellers": db.count_sellers()})


async def crawl_endpoint(request: Request) -> JSONResponse:
    """触发采集：立刻返回 run_id，真正的抓取在后台线程跑。"""
    platform = request.path_params["platform"]
    _adapter(platform)
    if platform not in CRAWLABLE:
        raise PlatformNotSupported(f"{platform} 未接入，暂不支持采集")
    try:
        body = await request.json()
    except Exception:
        body = {}
    if body is None:
        body = {}
    if not isinstance(body, dict):
        raise BadRequest("请求体必须是 JSON 对象")
    keyword = body.get("keyword") or None
    try:
        pages = int(body.get("pages", 1) or 1)
    except (TypeError, ValueError):
        raise BadRequest("pages 必须是整数")
    if not 1 <= pages <= 10:
        raise BadRequest("pages 取值 1~10")

    # 同平台已有采集在跑就 429，避免并发轰炸上游
    if db.running_runs(platform):
        raise RateLimited(f"{platform} 已有采集任务在运行，请稍后再试")

    run_id = pipeline.crawl_async(platform, keyword, pages)
    return JSONResponse({"run_id": run_id, "platform": platform, "status": "running"})


# ---------------------------------------------------------------- 情报流
def intel_feed_endpoint(request: Request) -> JSONResponse:
    hours = _int_query(request, "hours", 72, minimum=1, maximum=720)
    limit = _int_query(request, "limit", 60, minimum=1, maximum=200)
    grouped = str(_query(request, "grouped", "1")).lower() not in ("0", "false", "no")
    return JSONResponse(intel.feed(
        hours=hours,
        category=_query(request, "category") or None,
        topic=_query(request, "topic") or None,
        section=_query(request, "section") or None,
        keyword=_query(request, "keyword") or None,
        limit=limit,
        grouped=grouped,
        include_leads=_query(request, "include_leads") == "1",
    ))


def intel_stats_endpoint(request: Request) -> JSONResponse:
    hours = _int_query(request, "hours", 72, minimum=1, maximum=720)
    return JSONResponse(intel.stats(hours))


def intel_sources_endpoint(request: Request) -> JSONResponse:
    return JSONResponse(intel.sources())


def intel_feeds_endpoint(request: Request) -> JSONResponse:
    return JSONResponse(intel.feeds())


def intel_collect_endpoint(request: Request) -> JSONResponse:
    per = _int_query(request, "per", 15, minimum=1, maximum=40)
    return JSONResponse(intel.collect(per_platform=per))


def intel_page_endpoint(request: Request) -> FileResponse:
    return FileResponse(STATIC_DIR / "intel.html", media_type="text/html; charset=utf-8")


# ---------------------------------------------------------------- 中转站
def hub_endpoint(request: Request) -> JSONResponse:
    return JSONResponse(hub.snapshot())


def hub_page_endpoint(request: Request) -> FileResponse:
    return FileResponse(STATIC_DIR / "hub.html", media_type="text/html; charset=utf-8")


def hot_page_endpoint(request: Request) -> FileResponse:
    return FileResponse(STATIC_DIR / "hot.html", media_type="text/html; charset=utf-8")


# ---------------------------------------------------------------- 中间件与错误
class RequestIdMiddleware(BaseHTTPMiddleware):
    """给每个请求一个 request_id：响应头 X-Request-ID + 错误体字段。"""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        request_id = uuid.uuid4().hex[:16]
        request.state.request_id = request_id
        try:
            response = await call_next(request)
        except SourcingError as exc:  # 兜底，正常情况下 ExceptionMiddleware 已处理
            response = JSONResponse(exc.to_dict(request_id), status_code=exc.status_code)
        response.headers["X-Request-ID"] = request_id
        return response


def _error_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    if isinstance(exc, SourcingError):
        return JSONResponse(exc.to_dict(request_id), status_code=exc.status_code)
    if isinstance(exc, ValueError):
        return JSONResponse(
            {"detail": {"code": "bad_request", "message": str(exc), "request_id": request_id}},
            status_code=400,
        )
    logger.exception("未处理异常: %s", exc)
    return JSONResponse(
        {"detail": {"code": "internal_error", "message": f"{type(exc).__name__}: {exc}", "request_id": request_id}},
        status_code=500,
    )


def create_app() -> Starlette:
    """组装 app（测试可重复创建，不依赖模块级单例）。"""
    routes = [
        Route("/healthz", health_endpoint),
        Route("/api/v1/platforms", platforms_endpoint),
        Route("/api/v1/board/overview", overview_endpoint),
        Route("/api/v1/items", items_endpoint),
        Route("/api/v1/sellers", sellers_endpoint),
        Route("/api/v1/opportunities", opportunities_endpoint),
        Route("/api/v1/runs", runs_endpoint),
        Route("/api/v1/intel/feed", intel_feed_endpoint),
        Route("/api/v1/intel/stats", intel_stats_endpoint),
        Route("/api/v1/intel/sources", intel_sources_endpoint),
        Route("/api/v1/intel/feeds", intel_feeds_endpoint),
        Route("/api/v1/intel/collect", intel_collect_endpoint, methods=["POST"]),
        Route("/api/v1/hub", hub_endpoint),
        Route("/", hub_page_endpoint),
        Route("/hub", hub_page_endpoint),
        Route("/intel", intel_page_endpoint),
        Route("/hot", hot_page_endpoint),
        Route("/api/v1/crawl/{platform}", crawl_endpoint, methods=["POST"]),
        Route("/api/v1/{platform}/item/{item_id}", item_endpoint),
        Route("/api/v1/{platform}/search", search_endpoint),
        Route("/api/v1/{platform}/seller/{seller_id}", seller_endpoint),
    ]
    middleware = [
        Middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_methods=["*"],
            allow_headers=["*"],
            allow_credentials=False,
        ),
        Middleware(RequestIdMiddleware),
    ]
    app = Starlette(routes=routes, middleware=middleware)
    app.add_exception_handler(SourcingError, _error_handler)
    app.add_exception_handler(ValueError, _error_handler)
    app.add_exception_handler(Exception, _error_handler)
    return app


app = create_app()
