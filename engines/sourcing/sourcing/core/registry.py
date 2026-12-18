"""平台注册表：register 装饰器 + get。

core 层不 import adapters —— 注册由 adapters/__init__.py 在导入时完成。
未注册平台一律抛 PlatformNotSupported（HTTP 501）。
"""

from __future__ import annotations

from typing import Any, Callable, TypeVar

from .errors import PlatformNotSupported

T = TypeVar("T")

_registry: dict[str, Any] = {}
_instances: dict[str, Any] = {}


def register(name: str) -> Callable[[T], T]:
    """类装饰器：把适配器登记到注册表。"""

    def decorator(cls: T) -> T:
        platform = getattr(cls, "platform", None) or name
        setattr(cls, "platform", platform)
        _registry[name] = cls
        return cls

    return decorator


def has(name: str | None) -> bool:
    return bool(name) and name in _registry


def get(name: str) -> Any:
    """按平台名取适配器实例（懒加载单例）。"""
    if not has(name):
        raise PlatformNotSupported(f"{name} 未接入")
    if name not in _instances:
        _instances[name] = _registry[name]()
    return _instances[name]


def names() -> list[str]:
    """已注册平台名，按契约顺序：xianyu, baidu, douyin, xiaohongshu, news。"""
    order = [
        "xianyu", "baidu", "douyin", "xiaohongshu", "news",
        "defense_news", "telegram", "mastodon", "youtube",
        "flights", "launches", "fchan", "gdelt",
    ]
    known = [n for n in order if n in _registry]
    return known + sorted(n for n in _registry if n not in order)


def platforms_meta() -> list[dict[str, Any]]:
    """契约 GET /api/v1/platforms 的返回体。"""
    meta: list[dict[str, Any]] = []
    for name in names():
        try:
            adapter = get(name)
            meta.append(adapter.meta())
        except Exception:  # 单个适配器坏掉不能拖垮列表
            meta.append({"name": name, "label": name, "item": False, "search": False, "seller": False, "note": "适配器不可用"})
    return meta


def clear() -> None:
    """仅测试使用：清空注册与实例。"""
    _registry.clear()
    _instances.clear()
