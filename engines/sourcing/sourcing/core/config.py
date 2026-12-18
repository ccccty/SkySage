"""全局配置：项目路径、settings.toml、keywords.yaml。

本模块只做「读配置」，不发起任何网络请求，也不导入任何适配器。
配置目录由 Lead 维护（config/ 只读），这里只读不写。
"""

from __future__ import annotations

import os
import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Any

# 项目根目录 = sourcing/（config/、data/、tests/ 都相对它）
PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
SETTINGS_PATH = CONFIG_DIR / "settings.toml"
KEYWORDS_PATH = CONFIG_DIR / "keywords.yaml"

# 浏览器内核位置：随仓库内置（engines/sourcing/browsers/），可用环境变量覆盖。
# 迁移到其它机器时整个目录一起复制即可，不依赖项目外的任何浏览器安装。
DEFAULT_BROWSERS_PATH = str(PROJECT_ROOT / "browsers")
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", DEFAULT_BROWSERS_PATH)

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
)


@lru_cache(maxsize=1)
def load_settings() -> dict[str, Any]:
    """读取 settings.toml；文件缺失时返回空 dict，由上层给出明确报错。"""
    if not SETTINGS_PATH.exists():
        return {}
    with SETTINGS_PATH.open("rb") as fp:
        return tomllib.load(fp)


def reload_settings() -> dict[str, Any]:
    """清缓存后重新读配置（CLI doctor / 测试用）。"""
    load_settings.cache_clear()
    return load_settings()


def section(name: str) -> dict[str, Any]:
    """取 settings.toml 里的一个段落。"""
    return load_settings().get(name, {}) or {}


def platform_profile_name(platform: str) -> str:
    """平台 -> 网络 profile 名（domestic / overseas）。"""
    return section("platform_profiles").get(platform, "domestic")


def profile_config(platform: str) -> dict[str, Any]:
    """平台对应的网络参数：代理、超时、重试、UA。"""
    profiles = section("profiles")
    name = platform_profile_name(platform)
    base = dict(profiles.get(name, {}))
    if not base:  # 配置缺失时给一套安全默认值
        base = {"proxy": "", "timeout": 20, "retries": 2, "user_agent": DEFAULT_UA}
    base.setdefault("user_agent", DEFAULT_UA)
    base["name"] = name
    return base


def browser_config() -> dict[str, Any]:
    """浏览器通道参数（闲鱼必须走浏览器渲染）。"""
    cfg = section("browser")
    return {
        "headless": bool(cfg.get("headless", True)),
        "network_idle": bool(cfg.get("network_idle", True)),
        "record_requests": bool(cfg.get("record_requests", True)),
        "max_recorded_requests": int(cfg.get("max_recorded_requests", 400)),
        "page_timeout": int(cfg.get("page_timeout", 60000)),
    }


def rps_for(platform: str) -> float:
    """平台限速（请求/秒）：xianyu 0.3、baidu 1.0、其余 default。"""
    rl = section("ratelimit")
    try:
        return float(rl.get(f"{platform}_rps", rl.get("default_rps", 0.5)))
    except (TypeError, ValueError):
        return 0.5


def browsers_path() -> Path:
    return Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH", DEFAULT_BROWSERS_PATH))


def db_path() -> Path:
    """SQLite 路径。支持 SOURCING_DB 环境变量覆盖（测试用临时库）。"""
    override = os.environ.get("SOURCING_DB")
    if override:
        return Path(override).expanduser().resolve()
    rel = section("storage").get("db_path", "data/sourcing.db")
    path = Path(rel)
    return (path if path.is_absolute() else PROJECT_ROOT / path).resolve()


def raw_dir() -> Path:
    """原始响应落盘目录 data/raw。"""
    override = os.environ.get("SOURCING_RAW_DIR")
    if override:
        return Path(override).expanduser().resolve()
    rel = section("storage").get("raw_dir", "data/raw")
    path = Path(rel)
    return (path if path.is_absolute() else PROJECT_ROOT / path).resolve()


def load_keywords() -> dict[str, Any]:
    """解析 keywords.yaml（只支持本项目这一种形态，不引入 PyYAML）。

    返回 {"groups": {组名: [词]}, "exclude_keywords": [...], "price_band": {...}}
    """
    result: dict[str, Any] = {"groups": {}, "exclude_keywords": [], "price_band": {}}
    if not KEYWORDS_PATH.exists():
        return result
    section_name: str | None = None
    group: str | None = None
    for raw_line in KEYWORDS_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        if indent == 0:
            section_name = stripped.rstrip(":").strip()
            group = None
            continue
        if section_name == "groups":
            if stripped.endswith(":") and not stripped.startswith("- "):
                group = stripped[:-1].strip()
                result["groups"].setdefault(group, [])
            elif stripped.startswith("- ") and group:
                result["groups"][group].append(stripped[2:].strip())
        elif section_name == "exclude_keywords":
            if stripped.startswith("- "):
                result["exclude_keywords"].append(stripped[2:].strip())
        elif section_name == "price_band" and ":" in stripped:
            key, _, value = stripped.partition(":")
            try:
                result["price_band"][key.strip()] = float(value.strip())
            except ValueError:
                pass
    return result


# 关键词提取用的通用词：命中即作为 Item.keywords，便于前端筛选与同关键词比价
GENERIC_KEYWORDS = (
    "护理",
    "美容",
    "医美",
    "美容院",
    "SPA",
    "小样",
    "代购",
    "专柜",
    "次卡",
    "年卡",
    "套餐",
    "体验",
)


def extract_keywords(*texts: str | None, limit: int = 8) -> list[str]:
    """从标题/描述里抽关键词：先命中关键词表，再补通用词，去重保序。"""
    text = " ".join(t for t in texts if t)
    if not text:
        return []
    terms: list[str] = []
    for words in load_keywords().get("groups", {}).values():
        terms.extend(words)
    # 长词优先，避免「护理」覆盖「娇兰护理」
    hits = [t for t in sorted(set(terms), key=len, reverse=True) if t and t in text]
    hits.extend(t for t in GENERIC_KEYWORDS if t in text)
    out: list[str] = []
    for word in hits:
        if word not in out:
            out.append(word)
        if len(out) >= limit:
            break
    return out
