"""适配器包：导入即注册（注册表见 core/registry.py）。

core 不 import adapters；api / cli / services 只通过 registry.get(name) 取实例。
"""

from __future__ import annotations


def load_adapters() -> list[str]:
    """导入全部适配器模块，触发 @register 装饰器完成注册。"""
    from . import baidu, feeds, osint, social, stubs, xianyu  # noqa: F401  导入即注册

    return [
        "xianyu", "baidu", "douyin", "xiaohongshu", "news",
        "defense_news", "telegram", "mastodon", "youtube",
        "flights", "launches", "fchan", "gdelt",
    ]


# 包导入时就把适配器装好，避免调用方忘记 load_adapters()
load_adapters()

__all__ = ["load_adapters"]
