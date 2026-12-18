"""闲鱼适配器：SPA 页面 + mtop XHR 抓取（免登录）。

已实测事实（不再重新论证）：
- 商品页是 SPA，裸 HTTP 只有 10KB 空壳，必须用 StealthySession 渲染；
- 结构化数据在 XHR 响应里：mtop.taobao.idle.pc.detail（约 30KB，含 itemDO/sellerDO）；
- 推荐流 mtop.taobao.idle.item.web.recommend.list（约 160KB，含 cardList）免登录，
  是当前唯一稳定的批量数据来源（搜索需要登录态）。
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

from ..core.config import PROJECT_ROOT, extract_keywords
from ..core.errors import BadRequest, FetchFailed, LoginRequired, ParseFailed, SourcingError
from ..core.geo import infer_prov
from ..core.http import open_browser, throttle
from ..core.registry import register
from ..core.types import (
    Item,
    SearchResult,
    Seller,
    as_float,
    as_int,
    iso_from_ms,
    iso_from_text,
    iso_now,
)
from .base import BaseAdapter, FetchOutcome, RawPayload

logger = logging.getLogger("sourcing.xianyu")

ITEM_URL = "https://www.goofish.com/item?id={item_id}"
SELLER_URL = "https://www.goofish.com/personal?userId={seller_id}"
DETAIL_API = "idle.pc.detail"
RECOMMEND_API = "idle.item.web.recommend.list"
RENDER_WAIT_MS = 4000
ITEM_CARD_TYPE = 100005
# detail 接口实测必须带 spm_cnt，否则风控 RGV587（跳登录页）
DETAIL_EXTRA_PARAMS = {"spm_cnt": "a21ybx.item.0.0"}
# 一次浏览器刷新救不回登录态时，冷静期内的 mtop 调用直接快速失败，避免每条都开浏览器
MTOP_COOLDOWN_SECONDS = 600
_mtop_cooldown_until = 0.0


def _mtop_in_cooldown() -> bool:
    import time as _time

    return _time.monotonic() < _mtop_cooldown_until


def _start_mtop_cooldown() -> None:
    global _mtop_cooldown_until
    import time as _time

    _mtop_cooldown_until = _time.monotonic() + MTOP_COOLDOWN_SECONDS

SEARCH_API = "mtop.taobao.idlemtopsearch.pc.search"
SEARCH_VERSION = "1.0"
PROFILE_DIR = "data/state/profile_xianyu"
LOGIN_COOKIE_HINTS = ("unb", "cookie17", "sgcookie")

SEARCH_NOTE = (
    "闲鱼搜索需要登录态，当前未接入；"
    "可用 CLI seed <item_id> 或 POST /api/v1/crawl/xianyu 从推荐流填充数据"
)


def _decode_json(body: bytes | str) -> dict[str, Any]:
    """把 mtop 响应解码成 dict：兼容 bytes、BOM、JSONP/前置括号。"""
    if isinstance(body, (bytes, bytearray)):
        text = bytes(body).decode("utf-8", errors="replace")
    else:
        text = str(body or "")
    text = text.strip().lstrip("\ufeff")
    if not text:
        raise ParseFailed("闲鱼响应为空")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise ParseFailed(f"闲鱼响应不是 JSON: {text[:120]}")
        try:
            payload = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ParseFailed(f"闲鱼响应解析失败: {exc}") from exc
    if not isinstance(payload, dict):
        raise ParseFailed("闲鱼响应结构异常（顶层不是对象）")
    return payload


def _check_ret(payload: dict[str, Any]) -> None:
    """mtop 的 ret 字段首项以 SUCCESS 开头才算成功。"""
    ret = payload.get("ret")
    if isinstance(ret, list) and ret:
        first = str(ret[0])
        if not first.upper().startswith("SUCCESS"):
            raise ParseFailed(f"闲鱼接口返回失败: {first}")


def parse_price(item_do: dict[str, Any]) -> float | None:
    """价格兜底：defaultPrice（可能是 false）-> soldPrice -> 无。"""
    for key in ("defaultPrice", "soldPrice"):
        value = as_float(item_do.get(key))
        if value and value > 0:
            return round(value, 2)
    return None


def parse_price_text(text: Any) -> float | None:
    """解析 ¥190 / 190.00 / 1.2万 这类展示价。"""
    if text is None:
        return None
    cleaned = str(text).replace("¥", "").replace("￥", "").replace(",", "").strip()
    if not cleaned:
        return None
    multiplier = 1.0
    if cleaned.endswith("万"):
        multiplier = 10000.0
        cleaned = cleaned[:-1]
    value = as_float(cleaned)
    if value is None:
        return None
    return round(value * multiplier, 2)


def parse_good_rate(value: Any) -> float | None:
    """好评率：98% / 0.98 / 98 -> 0.98。"""
    if value is None or value == "":
        return None
    text = str(value).strip()
    has_percent = "%" in text
    rate = as_float(text.replace("%", ""))
    if rate is None:
        return None
    if has_percent or rate > 1:
        rate = rate / 100.0
    if rate < 0 or rate > 1:
        return None
    return round(rate, 4)


def _as_id(value: Any) -> str | None:
    if value is None or value == "":
        return None
    return str(value).strip()


def _positive(value: float | None) -> float | None:
    return value if value and value > 0 else None


def parse_seller(seller_do: dict[str, Any], *, now: str | None = None) -> Seller:
    """sellerDO -> Seller。城市优先 city，其次 publishCity。"""
    stamp = now or iso_now()
    city = seller_do.get("city") or seller_do.get("publishCity") or None
    city = str(city).strip() if city else None
    seller_id = _as_id(seller_do.get("sellerId")) or ""

    # 在售商品价格 -> 平均价（detail 里通常带 12 条左右）
    prices = [
        price
        for price in (parse_price_text(entry.get("text")) for entry in seller_do.get("sellerItems") or [])
        if price
    ]
    avg_price = round(sum(prices) / len(prices), 1) if prices else None

    # 入驻年数：优先用户注册天数，其次注册时间戳
    join_years = None
    days = as_int(seller_do.get("userRegDay"))
    if days and days > 0:
        join_years = int(days // 365)
    elif seller_do.get("registerTime"):
        created = iso_from_ms(seller_do.get("registerTime"))
        if created:
            try:
                join_years = max(datetime.now().year - int(created[:4]), 0)
            except ValueError:
                join_years = None

    return Seller(
        seller_id=seller_id,
        platform="xianyu",
        nickname=(seller_do.get("nick") or "").strip() or None,
        prov=infer_prov(city),
        city=city,
        good_rate=parse_good_rate(seller_do.get("newGoodRatioRate") or seller_do.get("goodRate")),
        sold_cnt=as_int(seller_do.get("hasSoldNumInteger") or seller_do.get("soldCnt")),
        join_years=join_years,
        item_count=as_int(seller_do.get("itemCount")),
        avg_price=avg_price,
        url=SELLER_URL.format(seller_id=seller_id) if seller_id else None,
        first_seen=stamp,
        last_seen=stamp,
    )


def seller_items(seller_do: dict[str, Any], *, now: str | None = None) -> list[Item]:
    """sellerDO.sellerItems -> Item 列表（卖家在售，标题被闲鱼截断）。"""
    stamp = now or iso_now()
    owner = _as_id(seller_do.get("sellerId"))
    city = seller_do.get("city") or seller_do.get("publishCity") or None
    city = str(city).strip() if city else None
    items: list[Item] = []
    for entry in seller_do.get("sellerItems") or []:
        raw_id = entry.get("itemId")
        if not raw_id:
            continue
        item_id = str(raw_id)
        title = (entry.get("title") or "").strip() or None
        items.append(
            Item(
                item_id=item_id,
                platform="xianyu",
                title=title,
                price=parse_price_text(entry.get("text")),
                url=ITEM_URL.format(item_id=item_id),
                seller_id=owner,
                prov=infer_prov(city),
                city=city,
                first_seen=stamp,
                last_seen=stamp,
                pics=[entry["iconUrl"]] if entry.get("iconUrl") else [],
                keywords=extract_keywords(title),
            )
        )
    return items


def parse_detail(
    payload: dict[str, Any],
    *,
    now: str | None = None,
    item_id_hint: str | None = None,
    include_seller_items: bool = False,
) -> FetchOutcome:
    """mtop detail 响应 -> Item + Seller（纯函数，便于用本地样本做解析测试）。"""
    _check_ret(payload)
    data = payload.get("data") or {}
    item_do = data.get("itemDO") or {}
    seller_do = data.get("sellerDO") or {}
    if not item_do:
        raise ParseFailed("闲鱼详情缺少 itemDO（页面可能未渲染完、商品已下架或被风控）")

    stamp = now or iso_now()
    item_id = _as_id(item_do.get("itemId")) or (str(item_id_hint) if item_id_hint else "")
    if not item_id:
        raise ParseFailed("闲鱼详情缺少 itemId")

    city = seller_do.get("city") or seller_do.get("publishCity") or None
    city = str(city).strip() if city else None
    title = (item_do.get("title") or "").strip() or None
    item = Item(
        item_id=item_id,
        platform="xianyu",
        title=title,
        price=parse_price(item_do),
        original_price=_positive(as_float(item_do.get("originalPrice"))),
        desc=item_do.get("desc"),
        url=ITEM_URL.format(item_id=item_id),
        seller_id=_as_id(seller_do.get("sellerId")),
        prov=infer_prov(city),
        city=city,
        browse_cnt=as_int(item_do.get("browseCnt")),
        want_cnt=as_int(item_do.get("wantCnt")),
        gmt_create=iso_from_ms(item_do.get("gmtCreate")) or iso_from_text(item_do.get("GMT_CREATE_DATE_KEY")),
        first_seen=stamp,
        last_seen=stamp,
        pics=[pic["url"] for pic in item_do.get("imageInfos") or [] if pic.get("url")],
        category_id=_as_id(item_do.get("categoryId")),
        keywords=extract_keywords(title, item_do.get("desc")),
    )

    outcome = FetchOutcome(items=[item])
    if seller_do:
        outcome.sellers.append(parse_seller(seller_do, now=stamp))
        if include_seller_items:
            outcome.items.extend(seller_items(seller_do, now=stamp))
    return outcome


def parse_recommend(
    payload: dict[str, Any],
    *,
    seed_item_id: str | None = None,
    now: str | None = None,
) -> FetchOutcome:
    """recommend.list 响应 -> 一批 Item（免登录种子数据源）。"""
    _check_ret(payload)
    data = payload.get("data") or {}
    cards = data.get("cardList") or []
    if not cards:
        raise ParseFailed("闲鱼推荐流为空（cardList 缺失）")

    stamp = now or iso_now()
    items: list[Item] = []
    seen: set[str] = set()
    for card in cards:
        if as_int(card.get("cardType")) != ITEM_CARD_TYPE:
            continue
        card_data = card.get("cardData") or {}
        raw_id = card_data.get("itemId")
        if not raw_id:
            continue
        item_id = str(raw_id)
        if item_id in seen:  # 推荐流里偶有重复卡
            continue
        seen.add(item_id)
        args = (card_data.get("clickParam") or {}).get("args") or {}
        city = (card_data.get("area") or "").strip() or None
        title = (card_data.get("title") or "").strip() or None
        image = card_data.get("image") or {}
        pics = [image["url"]] if image.get("url") else []
        items.append(
            Item(
                item_id=item_id,
                platform="xianyu",
                title=title,
                price=parse_price_text(card_data.get("price")),
                desc=card_data.get("desc"),
                url=card_data.get("targetUrl") or ITEM_URL.format(item_id=item_id),
                seller_id=None,  # 推荐卡只有昵称，没有 sellerId
                prov=infer_prov(city),
                city=city,
                want_cnt=as_int(args.get("wantNum")),
                gmt_create=iso_from_ms(args.get("publishTime")),
                first_seen=stamp,
                last_seen=stamp,
                pics=pics,
                keywords=extract_keywords(title, card_data.get("desc")),
            )
        )

    if not items:
        raise ParseFailed("闲鱼推荐流没有可解析的商品卡（cardType=100005 且带 itemId）")
    note = f"recommend.list 提供 {len(items)} 条商品" + (f"（种子 {seed_item_id}）" if seed_item_id else "")
    return FetchOutcome(items=items, note=note)


_SEARCH_LIST_KEYS = ("resultList", "list", "items", "dataList")
_SEARCH_FIELD_PATHS = (
    "dataItem.item.main",
    "dataItem.item",
    "data.item.main",
    "item.main",
    "item",
)


def _deep_find(obj: Any, key: str, depth: int = 6) -> Any:
    """在嵌套结构里找第一个非空同名键（搜索结果结构各版本不一致，先兜住）。"""
    if depth < 0:
        return None
    if isinstance(obj, dict):
        if key in obj and obj[key] not in (None, "", [], {}):
            return obj[key]
        for value in obj.values():
            found = _deep_find(value, key, depth - 1)
            if found not in (None, "", [], {}):
                return found
    elif isinstance(obj, list):
        for value in obj[:6]:
            found = _deep_find(value, key, depth - 1)
            if found not in (None, "", [], {}):
                return found
    return None


def extract_search_rn(payload: dict[str, Any]) -> str | None:
    """取搜索结果里的续页令牌 rn。

    实测（2026-11-12）：mtop.taobao.idlemtopsearch.pc.search 不认 page/rows 翻页，
    但只要带上上一页响应里的 rn（data.resultInfo.searchResControlFields.rn 或
    data.resultInfo.trackParams.rn），再给 page=2/3...，返回的条目就会变化。
    因此翻页 = 逐页串行 + 传递 rn。
    """
    info = (payload.get("data") or {}).get("resultInfo") or {}
    if not isinstance(info, dict):
        return None
    control = info.get("searchResControlFields") or {}
    token = control.get("rn") if isinstance(control, dict) else None
    if not token:
        track = info.get("trackParams") or {}
        token = track.get("rn") if isinstance(track, dict) else None
    return str(token) if token else None


def normalize_item_url(target: Any, item_id: str) -> str:
    """把搜索结果里的 fleamarket:// 深链归一成网页地址。

    实测搜索接口返回的 targetUrl 形如
    fleamarket://item?id=1077531488865&referPageArgs=...&trackParamsJson=...
    这类深链只能唤起 App，浏览器打不开；统一收敛成 item?id=<id> 的网页地址。
    """
    text = str(target or "").strip()
    if text.startswith("http") and "goofish.com/item" in text:
        return ITEM_URL.format(item_id=item_id)
    return ITEM_URL.format(item_id=item_id)


def parse_search_result(payload: dict[str, Any], *, now: str | None = None) -> tuple[list[Item], int]:
    """mtop 搜索结果 -> (items, total)。字段名用深度查找兜底，解析为 0 条时由调用方打日志。"""
    _check_ret(payload)
    data = payload.get("data") or {}
    entries: list[Any] = []
    for key in _SEARCH_LIST_KEYS:
        value = data.get(key)
        if isinstance(value, list) and value:
            entries = value
            break
    stamp = now or iso_now()
    items: list[Item] = []
    seen: set[str] = set()
    for entry in entries:
        main: Any = entry
        for path in _SEARCH_FIELD_PATHS:
            node: Any = entry
            for part in path.split("."):
                node = node.get(part) if isinstance(node, dict) else None
                if node is None:
                    break
            if isinstance(node, dict) and node:
                main = node
                break
        raw_id = _deep_find(main, "itemId") or _deep_find(main, "id")
        title = _deep_find(main, "title") or _deep_find(main, "itemTitle")
        if not raw_id or not title:
            continue
        item_id = str(raw_id)
        if item_id in seen:
            continue
        seen.add(item_id)
        price = parse_price_text(_deep_find(main, "price"))
        area = _deep_find(main, "area") or _deep_find(main, "city")
        area = str(area).strip() if area else None
        seller_nick = _deep_find(main, "userNickName") or _deep_find(main, "userNick") or _deep_find(main, "sellerNick")
        pic = _deep_find(main, "picUrl") or _deep_find(main, "imageUrl") or _deep_find(main, "defaultPicture")
        target = _deep_find(main, "targetUrl") or _deep_find(main, "itemUrl")
        items.append(
            Item(
                item_id=item_id,
                platform="xianyu",
                title=str(title).strip() or None,
                price=price,
                url=normalize_item_url(target, item_id),
                prov=infer_prov(area),
                city=area,
                want_cnt=as_int(_deep_find(main, "wantCnt") or _deep_find(main, "wantNum")),
                first_seen=stamp,
                last_seen=stamp,
                pics=[str(pic)] if pic else [],
                keywords=extract_keywords(str(title)),
                seller_nickname=str(seller_nick).strip() if seller_nick else None,
            )
        )
    total = as_int(data.get("totalCount")) or as_int(_deep_find(data, "totalCount")) or len(items)
    return items, int(total)


@register("xianyu")
class XianyuAdapter(BaseAdapter):
    """闲鱼：详情 / 推荐流种子可用，搜索需登录态暂不实现。"""

    platform = "xianyu"
    label = "闲鱼"
    note = "详情免登录；搜索需登录态（未登录时用 seed 填充）"
    supports_item = True
    supports_search = False  # 实际以 cookies 是否存在动态判断，见 capabilities()
    supports_seller = True

    def capabilities(self) -> dict[str, bool]:
        """搜索能力随登录态变化：真正登录（账号 cookie）才算 True。"""
        return {"item": True, "search": self.account_ready(), "seller": True}

    def meta(self) -> dict[str, Any]:
        data = super().meta()
        logged_in = self.account_ready()
        data["search"] = logged_in
        data["note"] = "详情免登录；搜索可用（已登录）" if logged_in else "详情免登录；搜索需登录态（先跑 login）"
        return data

    # ---------- 内部：渲染页面并截获 XHR ----------
    def _capture(self, item_id: str, *, want: tuple[str, ...] = ("detail", "recommend")) -> dict[str, bytes]:
        """打开商品页，渲染后从 network 记录里截取 mtop 响应体。"""
        url = ITEM_URL.format(item_id=item_id)
        last_error: str | None = None
        for attempt in (1, 2):
            try:
                # 带登录 profile：平台已把 detail 收紧到账号维度（2026-11-12 实测）
                with open_browser("xianyu", user_data_dir=str(PROJECT_ROOT / PROFILE_DIR)) as session:
                    session.fetch(url, wait=RENDER_WAIT_MS)
                    found: dict[str, bytes] = {}
                    for record in session.network.search(limit=None, include_static=False):
                        target = str(getattr(record, "url", "") or "")
                        body = getattr(record, "body", b"") or b""
                        if not body:
                            continue
                        if "detail" in want and DETAIL_API in target and "detail" not in found:
                            found["detail"] = bytes(body)
                        elif "recommend" in want and RECOMMEND_API in target and "recommend" not in found:
                            found["recommend"] = bytes(body)
                    if found:
                        return found
                last_error = "未捕获到目标 XHR（页面可能未渲染完成）"
            except FetchFailed as exc:
                last_error = str(exc)
            except Exception as exc:  # 浏览器/网络层异常统一兜成抓取失败
                last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("闲鱼渲染失败(%s/2) item=%s: %s", attempt, item_id, last_error)
        raise FetchFailed(f"闲鱼 item {item_id} 抓取失败: {last_error}")

    # ---------- mtop 通道（登录态，毫秒级）----------
    @staticmethod
    def login_ready() -> bool:
        """有 _m_h5_tk 就能调免登录的 mtop 接口（detail/recommend）。"""
        from ..core.mtop import has_login

        return has_login()

    @staticmethod
    def account_ready() -> bool:
        """真正登录（出现 unb/cookie17/sgcookie），搜索与卖家页需要。"""
        from ..core.mtop import load_state_cookies

        return XianyuAdapter.is_logged_in(load_state_cookies())

    @staticmethod
    def is_logged_in(cookies: dict[str, Any]) -> bool:
        """是否真的登录：出现 unb / cookie17 / sgcookie 这类账号 cookie。"""
        return any(name in (cookies or {}) for name in LOGIN_COOKIE_HINTS)

    def login_interactive(
        self,
        *,
        timeout: int = 300,
        poll: float = 3.0,
        headless: bool = False,
        user_data_dir: str | None = None,
    ) -> dict[str, str]:
        """打开有头浏览器，等用户扫码登录；返回 cookies（超时返回空 dict）。

        这是唯一需要人工介入的入口；其余抓取全自动。
        """
        import time as _time
        from pathlib import Path

        from ..core.config import PROJECT_ROOT
        from ..core.http import open_browser

        profile_dir = Path(user_data_dir) if user_data_dir else PROJECT_ROOT / PROFILE_DIR
        profile_dir.mkdir(parents=True, exist_ok=True)
        deadline = _time.monotonic() + max(int(timeout), 5)
        with open_browser("xianyu", headless=headless, user_data_dir=str(profile_dir)) as session:
            session.fetch("https://www.goofish.com", wait=3000)
            while _time.monotonic() < deadline:
                cookies = {c["name"]: c["value"] for c in session.context.cookies()}
                if self.is_logged_in(cookies):
                    return cookies
                _time.sleep(max(poll, 0.5))
            logger.warning("登录等待超时（%ss），未检测到账号 cookie", timeout)
            return {}

    def refresh_cookies_from_browser(self) -> dict[str, str]:
        """开一次浏览器（复用 login 的持久 profile）重取 cookie 并落盘。

        mtop 的 _m_h5_tk 会被服务端轮换，本地文件放久了会 SESSION_EXPIRED；
        这时用浏览器现取一份最省事（约 5~8 秒），之后 mtop 又是毫秒级。
        """
        from pathlib import Path

        from ..core.config import PROJECT_ROOT
        from ..core.http import open_browser
        from ..core.mtop import COOKIES_PATH, MTopClient, token_from_cookies

        profile_dir = PROJECT_ROOT / PROFILE_DIR
        profile_dir.mkdir(parents=True, exist_ok=True)
        with open_browser("xianyu", user_data_dir=str(profile_dir)) as session:
            session.fetch("https://www.goofish.com/", wait=3000)
            cookies = {c["name"]: c["value"] for c in session.context.cookies()}
        if cookies:
            MTopClient(cookies).save_cookies(COOKIES_PATH)
            logger.info("已从浏览器刷新 cookie：%s 个（token=%s）", len(cookies), bool(token_from_cookies(cookies)))
        return cookies

    def _call_mtop(
        self,
        api: str,
        version: str,
        data: dict[str, Any],
        *,
        extra_params: dict[str, str] | None = None,
        allow_browser_refresh: bool = True,
    ) -> dict[str, Any]:
        """调 mtop；遇到 token/session 失效就用浏览器重取 cookie 再试一次。"""
        if allow_browser_refresh and _mtop_in_cooldown():
            raise LoginRequired(
                "mtop 处于冷静期（上次令牌/登录态失效），请先运行 login；或等冷静期结束后再试"
            )
        try:
            with self.mtop_client() as client:
                return client.call(api, version, data, extra_params=extra_params)
        except FetchFailed as exc:
            text = str(exc).upper()
            if not allow_browser_refresh or not any(hint in text for hint in ("TOKEN", "SESSION")):
                raise
            logger.warning("mtop 令牌失效，改用浏览器重取 cookie 后重试: %s", exc)
            cookies = self.refresh_cookies_from_browser()
            if not cookies:
                raise
            try:
                with self.mtop_client(cookies) as client:
                    return client.call(api, version, data, extra_params=extra_params)
            except FetchFailed as retry_exc:
                retry_text = str(retry_exc).upper()
                if any(hint in retry_text for hint in ("SESSION", "TOKEN")):
                    # 现版本 detail/search 要求登录态（免登录窗口已收紧）
                    _start_mtop_cooldown()
                    raise LoginRequired(
                        "mtop 要求登录态（FAIL_SYS_SESSION_EXPIRED）："
                        "请先运行 python -m sourcing.cli login --platform xianyu"
                    ) from retry_exc
                raise

    def mtop_client(self, cookies: dict[str, str] | None = None):
        """构造 mtop 客户端；无登录态时抛 FetchFailed（提示先 login）。"""
        from ..core.mtop import MTopClient

        if cookies is not None:
            return MTopClient(cookies)
        return MTopClient.from_state()

    def fetch_item_mtop(self, item_id: str) -> FetchOutcome:
        """用 mtop detail 接口抓详情（免渲染），比浏览器路径快一个数量级。"""
        item_id = str(item_id or "").strip()
        if not item_id.isdigit():
            raise BadRequest(f"item_id 必须是数字: {item_id!r}")
        # 实测：detail 不带 spm_cnt 会被风控判 RGV587_ERROR::SM（跳登录页）
        payload = self._call_mtop(
            "mtop.taobao.idle.pc.detail", "1.0", {"itemId": item_id}, extra_params=DETAIL_EXTRA_PARAMS
        )
        outcome = parse_detail(payload, item_id_hint=item_id)
        outcome.raw.append(
            RawPayload("xianyu", item_id, "detail", json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        )
        outcome.note = "via mtop detail"
        return outcome

    # ---------- BaseAdapter ----------
    def fetch_item(self, item_id: str) -> FetchOutcome:
        item_id = str(item_id or "").strip()
        if not item_id.isdigit():
            raise BadRequest(f"item_id 必须是数字: {item_id!r}")
        captured = self._capture(item_id)
        detail_body = captured.get("detail")
        if not detail_body:
            raise FetchFailed(f"闲鱼 item {item_id} 未捕获 detail XHR")
        outcome = parse_detail(_decode_json(detail_body), item_id_hint=item_id)
        outcome.raw.append(RawPayload("xianyu", item_id, "detail", detail_body))
        if captured.get("recommend"):
            outcome.raw.append(RawPayload("xianyu", item_id, "recommend", captured["recommend"]))
        return outcome

    def seed_from_recommend(self, item_id: str) -> FetchOutcome:
        """从种子商品的推荐流一次性拿几十条商品（当前主要数据来源）。"""
        item_id = str(item_id or "").strip()
        if not item_id.isdigit():
            raise BadRequest(f"item_id 必须是数字: {item_id!r}")
        captured = self._capture(item_id)
        recommend_body = captured.get("recommend")
        if not recommend_body:
            raise FetchFailed(f"闲鱼种子 {item_id} 未捕获 recommend.list，无法批量入库")
        outcome = parse_recommend(_decode_json(recommend_body), seed_item_id=item_id)
        outcome.raw.append(RawPayload("xianyu", item_id, "recommend", recommend_body))

        # 顺带把种子商品本身的完整详情也入库（详情字段更全）
        detail_body = captured.get("detail")
        if detail_body:
            try:
                detail_outcome = parse_detail(_decode_json(detail_body), item_id_hint=item_id)
                outcome.items.insert(0, detail_outcome.items[0])
                outcome.sellers.extend(detail_outcome.sellers)
            except SourcingError as exc:
                logger.warning("种子详情解析失败（不影响推荐流入库）: %s", exc)
            outcome.raw.append(RawPayload("xianyu", item_id, "detail", detail_body))
        return outcome

    def enrich_many(
        self, item_ids: list[str], *, wait_ms: int = 3000
    ) -> list[tuple[str, FetchOutcome | None, str | None]]:
        """补全详情：一个浏览器会话里逐条渲染商品页，解析 sellerDO 拿卖家信息。

        每条之间靠令牌桶节流（0.3 rps ≈ 3 秒），失败只记错并继续下一条。
        """
        results: list[tuple[str, FetchOutcome | None, str | None]] = []
        with open_browser("xianyu", user_data_dir=str(PROJECT_ROOT / PROFILE_DIR)) as session:
            for item_id in item_ids:
                marker = int(getattr(session.network, "last_id", 0) or 0)
                try:
                    throttle("xianyu")  # 每多抓一条，再等一个令牌
                    session.fetch(ITEM_URL.format(item_id=item_id), wait=wait_ms)
                    records = session.network.search(after_id=marker, limit=None, include_static=False)
                    body = None
                    for record in records:
                        if DETAIL_API in str(getattr(record, "url", "") or "") and getattr(record, "body", b""):
                            body = bytes(record.body)
                            break
                    if not body:
                        results.append((item_id, None, "未捕获 detail XHR"))
                        continue
                    outcome = parse_detail(_decode_json(body), item_id_hint=item_id)
                    outcome.raw.append(RawPayload("xianyu", item_id, "detail", body))
                    results.append((item_id, outcome, None))
                except SourcingError as exc:
                    results.append((item_id, None, str(exc)))
                except Exception as exc:  # 浏览器层异常也只影响当前这条
                    results.append((item_id, None, f"{type(exc).__name__}: {exc}"))
        return results

    def search(self, keyword: str | None = None, page: int = 1, size: int = 20) -> SearchResult:
        """关键词搜索：走 mtop idlemtopsearch.pc.search（需登录态）。

        无 cookie 时抛 FetchFailed（API 层转成可读提示，不会 500）；
        接口失败时 MTopClient 抛的 FetchFailed 里带完整 ret 文本，便于排查。
        """
        if not keyword or not str(keyword).strip():
            raise BadRequest("闲鱼搜索需要 keyword 参数")
        if not self.account_ready():
            raise LoginRequired(
                "闲鱼搜索需要登录态：请先运行 python -m sourcing.cli login --platform xianyu"
            )
        keyword = str(keyword).strip()
        target_page = max(int(page), 1)
        # 风控实测：连续快速搜索会触发 FAIL_SYS_USER_VALIDATE，故每页都过令牌桶
        try:
            throttle("xianyu")
            payload = self._call_mtop(SEARCH_API, SEARCH_VERSION, {"keyword": keyword, "rows": int(size)})
            rn = extract_search_rn(payload)
            current = 1
            # 翻页：串行携带 rn；中途拿不到 rn 就停在当前页
            while current < target_page and rn:
                current += 1
                throttle("xianyu")
                page_data = {"keyword": keyword, "page": str(current), "rows": int(size), "rn": rn}
                payload = self._call_mtop(SEARCH_API, SEARCH_VERSION, page_data)
                rn = extract_search_rn(payload) or rn
            items, total = parse_search_result(payload)
        except FetchFailed as exc:
            message = str(exc)
            if "USER_VALIDATE" in message or "用户校验" in message:
                logger.warning("mtop 搜索被风控（%s），退回浏览器截获通道", message[:60])
                return self.search_via_browser(keyword, pages=target_page, size=size)
            raise
        logger.info("闲鱼搜索 %r page=%s rows=%s -> 解析 %s 条（total=%s）", keyword, page, size, len(items), total)
        if not items:
            logger.warning(
                "搜索无结果/解析为空，原始响应片段: %s", json.dumps(payload, ensure_ascii=False)[:1200]
            )
        return SearchResult(
            platform="xianyu",
            keyword=str(keyword).strip(),
            page=int(page),
            size=int(size),
            total=total,
            items=items,
            note=f"via {SEARCH_API}",
        )

    def search_via_browser(self, keyword: str, pages: int = 1, size: int = 30) -> SearchResult:
        """浏览器通道搜索：让页面自己发 mtop 请求，我们截获响应。

        为什么需要它：签名复算走 HTTP 时，账号被风控标记后恒定返回
        FAIL_SYS_USER_VALIDATE（详情与搜索都一样），而同一账号在浏览器里访问搜索页完全正常
        （页面内 JS 携带完整上下文与指纹）。因此当 mtop 直连被风控时，退回浏览器截获。
        代价是每页约 3-5 秒，只适合低频采集。
        """
        from urllib.parse import quote

        keyword = str(keyword or "").strip()
        if not keyword:
            raise BadRequest("闲鱼搜索需要 keyword 参数")
        url = "https://www.goofish.com/search?q=" + quote(keyword)
        items: list[Item] = []
        total = 0
        seen: set[str] = set()
        with open_browser("xianyu", user_data_dir=str(PROJECT_ROOT / PROFILE_DIR)) as session:
            marker = int(getattr(session.network, "last_id", 0) or 0)
            session.fetch(url, wait=5000)
            rounds = max(int(pages), 1)
            for round_index in range(rounds):
                if round_index:
                    throttle("xianyu")
                    try:  # 滚动触发下一页
                        page_obj = getattr(session, "page", None)
                        if page_obj is not None:
                            page_obj.mouse.wheel(0, 4000)
                            session.wait_for_timeout(2500)  # type: ignore[attr-defined]
                    except Exception:  # 滚动失败不影响已捕获的数据
                        pass
                records = session.network.search(after_id=marker, limit=None, include_static=False)
                marker = int(getattr(session.network, "last_id", 0) or marker)
                found = False
                for record in records:
                    if SEARCH_API not in str(getattr(record, "url", "") or ""):
                        continue
                    body = getattr(record, "body", b"") or b""
                    if not body:
                        continue
                    try:
                        parsed, parsed_total = parse_search_result(_decode_json(body))
                    except SourcingError as exc:
                        logger.warning("搜索响应解析失败: %s", exc)
                        continue
                    found = True
                    total = max(total, parsed_total)
                    for item in parsed:
                        if item.item_id in seen:
                            continue
                        seen.add(item.item_id)
                        items.append(item)
                if not found and round_index == 0:
                    raise FetchFailed("浏览器搜索未捕获到搜索接口响应（可能被风控或页面结构变更）")
                if not found:
                    break
        logger.info("浏览器搜索 %r -> %s 条（total=%s）", keyword, len(items), total)
        return SearchResult(
            platform="xianyu",
            keyword=keyword,
            page=1,
            size=int(size),
            total=total or len(items),
            items=items,
            note="via browser capture",
        )

    def fetch_seller(self, seller_id: str, hint_item_id: str | None = None) -> FetchOutcome:
        """从 detail 的 sellerDO 解析卖家与其在售；没有入口商品只能看库里已知信息。"""
        seller_id = str(seller_id or "").strip()
        if not hint_item_id:
            raise FetchFailed("闲鱼卖家页需要入口商品（hint_item_id），无法只按 seller_id 抓取")
        captured = self._capture(str(hint_item_id), want=("detail",))
        detail_body = captured.get("detail")
        if not detail_body:
            raise FetchFailed(f"闲鱼入口商品 {hint_item_id} 未捕获 detail XHR")
        outcome = parse_detail(
            _decode_json(detail_body), item_id_hint=str(hint_item_id), include_seller_items=True
        )
        outcome.raw.append(RawPayload("xianyu", str(hint_item_id), "detail", detail_body))
        if seller_id and outcome.sellers and outcome.sellers[0].seller_id not in ("", seller_id):
            outcome.note = f"入口商品 {hint_item_id} 不属于卖家 {seller_id}，返回的是该商品实际卖家"
        return outcome
