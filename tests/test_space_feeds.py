"""太空域信源与关键词切片的静态校验。

只读断言，不触网、不写库：
1. engines/sourcing/config/intel_feeds.json 可解析、id 全局唯一、字段与取值合法；
2. 本批 25 个太空源必须存在、板块为「航天」、mode 合法、url 以 http 开头；
3. config/space_keywords.json 结构合法，slices 非空、queries 无空串；
4. backend/space_taxonomy.py 存在时，nodes 的 id 集合与它一致。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FEEDS_JSON = ROOT / "engines" / "sourcing" / "config" / "intel_feeds.json"
KEYWORDS_JSON = ROOT / "config" / "space_keywords.json"
TAXONOMY_PY = ROOT / "backend" / "space_taxonomy.py"
PROBE_PY = ROOT / "scripts" / "space_feed_probe.py"

SECTIONS = {"实时态势", "武器动态", "军机", "舰船", "航天", "地区局势", "专题", "社媒", "军工企业"}
MODES = {"http", "browser"}
BASE_COUNT = 673

# 本批新增的太空源（与 docs/太空态势与防护_信源与采集_v1.md 第二节一致）
NEW_SPACE_IDS = (
    "esa",
    "cnes",
    "japan_sog_gnews",
    "isro_gnews",
    "roscosmos_gnews",
    "euspa_gnews",
    "cnsa_gnews",
    "cmse_gnews",
    "spacechina_gnews",
    "casic_gnews",
    "htb_gnews",
    "spaceflightfans_gnews",
    "leolabs",
    "exoanalytic_gnews",
    "slingshot_gnews",
    "umbra_space",
    "csis_aero_gnews",
    "aerocorp_gnews",
    "spacefoundation",
    "spacewatch_global",
    "via_satellite",
    "spacepolicyonline",
    "spaceref_gnews",
    "c4isrnet_space",
    "defensenews_space",
)


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text("utf-8"))


@pytest.fixture(scope="module")
def catalog() -> dict:
    assert FEEDS_JSON.exists(), f"缺少信源目录 {FEEDS_JSON}"
    return _load_json(FEEDS_JSON)


@pytest.fixture(scope="module")
def feeds(catalog: dict) -> list[dict]:
    rows = catalog.get("feeds")
    assert isinstance(rows, list) and rows, "feeds 必须是非空数组"
    return rows


@pytest.fixture(scope="module")
def keywords() -> dict:
    assert KEYWORDS_JSON.exists(), f"缺少关键词配置 {KEYWORDS_JSON}"
    return _load_json(KEYWORDS_JSON)


def test_catalog_parses_and_keeps_baseline(feeds: list[dict]) -> None:
    assert len(feeds) >= BASE_COUNT, f"信源数量不得少于基线 {BASE_COUNT}，当前 {len(feeds)}"
    for row in feeds:
        assert isinstance(row, dict), "每条信源必须是对象"
        assert {"id", "name", "url", "section", "mode"} <= set(row), f"字段不全：{row.get('id')}"


def test_ids_are_unique(feeds: list[dict]) -> None:
    seen: dict[str, int] = {}
    for row in feeds:
        fid = row["id"]
        seen[fid] = seen.get(fid, 0) + 1
    duplicated = sorted(k for k, v in seen.items() if v > 1)
    assert not duplicated, f"id 重复：{duplicated}"


def test_id_shape(feeds: list[dict]) -> None:
    """基线里另有 airforce-technology、cIT 两个历史 id；追加记录一律小写下划线。"""
    pattern = re.compile(r"^[a-z0-9_]+$")
    index = {row["id"]: row for row in feeds}
    bad = [fid for fid in NEW_SPACE_IDS if not pattern.match(fid)]
    assert not bad, f"新增 id 只允许小写英文、数字与下划线：{bad}"
    assert all(fid in index for fid in NEW_SPACE_IDS)


def test_fields_and_values_legal(feeds: list[dict]) -> None:
    for row in feeds:
        fid = row["id"]
        assert str(row["name"]).strip(), f"{fid} 的 name 为空"
        assert row["section"] in SECTIONS, f"{fid} 的 section 非法：{row['section']}"
        assert row["mode"] in MODES, f"{fid} 的 mode 非法：{row['mode']}"
        assert str(row["url"]).startswith("http"), f"{fid} 的 url 非 http 开头"


def test_new_space_feeds_present_and_scoped(feeds: list[dict]) -> None:
    index = {row["id"]: row for row in feeds}
    missing = [fid for fid in NEW_SPACE_IDS if fid not in index]
    assert not missing, f"新增太空源缺失：{missing}"
    for fid in NEW_SPACE_IDS:
        row = index[fid]
        assert row["section"] == "航天", f"{fid} 的板块应为航天，实为 {row['section']}"
        assert row["mode"] == "http", f"{fid} 的 mode 应为 http，实为 {row['mode']}"
        assert row["url"].startswith("http"), f"{fid} 的 url 非法"


def test_new_space_feeds_unique_and_mirror_naming(feeds: list[dict]) -> None:
    index = {row["id"]: row for row in feeds}
    assert len(set(NEW_SPACE_IDS)) == len(NEW_SPACE_IDS)
    for fid in NEW_SPACE_IDS:
        row = index[fid]
        is_mirror = "news.google.com/rss/search" in row["url"]
        assert is_mirror == fid.endswith("_gnews"), f"{fid} 的镜像命名与 url 不一致"
        if is_mirror:
            assert "镜像" in row["name"], f"{fid} 是镜像源，名称需带（镜像）"


def test_航天_section_has_no_duplicate_urls(feeds: list[dict]) -> None:
    urls = [row["url"] for row in feeds if row["section"] == "航天"]
    dup = {u for u in urls if urls.count(u) > 1}
    assert not dup, f"航天板块存在重复 url：{sorted(dup)}"


def test_keywords_structure(keywords: dict) -> None:
    assert set(keywords) >= {"version", "generated_at", "nodes", "slices"}
    assert isinstance(keywords["version"], str) and keywords["version"].strip()
    assert isinstance(keywords["generated_at"], str) and keywords["generated_at"].strip()
    nodes = keywords["nodes"]
    assert isinstance(nodes, list) and nodes, "nodes 不能为空"
    for node in nodes:
        assert set(node) == {"id", "name", "keywords_zh", "keywords_en"}, f"节点字段不合法：{node}"
        assert re.match(r"^[SPCEG]\d\.\d$", str(node["id"])), f"节点 id 形态异常：{node['id']}"
        assert str(node["name"]).strip(), f"{node['id']} 的 name 为空"
        for key in ("keywords_zh", "keywords_en"):
            words = node[key]
            assert isinstance(words, list) and words, f"{node['id']} 的 {key} 不能为空"
            assert all(isinstance(w, str) and w.strip() for w in words), f"{node['id']} 的 {key} 含空串"


def test_keywords_node_ids_unique(keywords: dict) -> None:
    ids = [node["id"] for node in keywords["nodes"]]
    assert len(ids) == len(set(ids)), "节点 id 重复"
    grouped = {}
    for node_id in ids:
        grouped.setdefault(node_id[0], 0)
        grouped[node_id[0]] += 1
    assert set(grouped) == {"S", "P", "C", "E", "G"}, f"缺少分支：{sorted(set('SPCEG') - set(grouped))}"


def test_slices_non_empty_and_queries_clean(keywords: dict) -> None:
    slices = keywords["slices"]
    assert isinstance(slices, list) and slices, "slices 不能为空"
    assert 12 <= len(slices) <= 14, f"slices 应为 12-14 组，当前 {len(slices)}"
    for group in slices:
        assert set(group) == {"name", "purpose", "queries"}, f"切片字段不合法：{group}"
        assert str(group["name"]).strip() and str(group["purpose"]).strip()
        queries = group["queries"]
        assert isinstance(queries, list) and queries, f"{group['name']} 的 queries 不能为空"
        assert 3 <= len(queries) <= 6, f"{group['name']} 的 queries 应为 3-6 条，当前 {len(queries)}"
        assert all(isinstance(q, str) and q.strip() for q in queries), f"{group['name']} 存在空检索词"
        assert len(set(queries)) == len(queries), f"{group['name']} 存在重复检索词"


def test_slices_cover_required_topics(keywords: dict) -> None:
    names = " ".join(group["name"] for group in keywords["slices"])
    for topic in ("SSA", "反卫", "GNSS", "网络攻击", "星座", "商业", "预算", "编制", "联盟", "发射", "空间天气", "条约"):
        assert topic in names, f"切片缺少主题：{topic}"


def test_nodes_align_with_taxonomy() -> None:
    keywords = _load_json(KEYWORDS_JSON)
    node_ids = {node["id"] for node in keywords["nodes"]}
    if not TAXONOMY_PY.exists():
        pytest.skip("backend/space_taxonomy.py 未落地，节点按任务骨架给出")
    source = TAXONOMY_PY.read_text("utf-8")
    taxonomy_ids = set(re.findall(r"[\"']([SPCEG]\d\.\d)[\"']", source))
    assert taxonomy_ids, "未能从 space_taxonomy.py 提取节点 id"
    assert node_ids == taxonomy_ids, (
        f"节点 id 与分类骨架不一致，仅本文档有：{sorted(node_ids - taxonomy_ids)}；"
        f"仅骨架有：{sorted(taxonomy_ids - node_ids)}"
    )


def test_probe_script_contract() -> None:
    assert PROBE_PY.exists(), "缺少采样脚本 scripts/space_feed_probe.py"
    source = PROBE_PY.read_text("utf-8")
    for flag in ("--proxy", "--limit", "--concurrency", "--timeout", "--only-new"):
        assert flag in source, f"探测脚本缺少参数 {flag}"
    assert "feed-probe-" in source, "探测脚本需按 feed-probe-YYYYMMDD.json 命名产物"
    for field in ("status", "http_code", "items", "recent_items_30d", "space_relevance", "error"):
        assert field in source, f"探测记录缺少字段 {field}"
