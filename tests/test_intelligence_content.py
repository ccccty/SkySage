from fastapi.testclient import TestClient

from backend import core, intelligence_content, main
from engines.sourcing.sourcing.adapters.feeds import parse_feed
from engines.sourcing.sourcing.core.news_text import body_text, summary_text


OPENING = (
    "The institute published an updated report on Thursday, detailing how local research groups "
    "will share public satellite observation data and train staff on its catalog in the coming year."
)
DETAIL = (
    "The report also explains when teams can submit requests and how reviewers validate the materials "
    "provided by participating universities, public agencies and other contributors."
)


def test_feed_prefers_article_paragraphs_and_discards_boilerplate():
    feed = f"""<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>
      <item><title>Satellite data report</title><link>https://example.org/report</link>
      <description>Short menu entry</description>
      <content:encoded><![CDATA[<p>{OPENING}</p><p>{DETAIL}</p>
        <p>Read more in our weekly newsletter</p><p>{OPENING}</p>]]></content:encoded>
      </item></channel></rss>"""
    assert parse_feed(feed.encode())[0]["summary"] == OPENING + "\n\n" + DETAIL


def test_source_article_excludes_surrounding_noise_and_honors_access_flag():
    html = f"""<main><article><h1>Research update</h1><p>{OPENING}</p>
      <aside><p>Subscribe for more information about this subject and receive alerts by email.</p></aside>
      <p>{DETAIL}</p></article><nav>Archive</nav></main>"""
    cleaned = intelligence_content.extract_article(html.encode())
    assert cleaned == OPENING + "\n\n" + DETAIL
    restricted = '<script type="application/ld+json">{"@type":"NewsArticle", "isAccessibleForFree":false}</script>'
    assert not intelligence_content.extract_article((restricted + html).encode())
    assert summary_text(cleaned, limit=210) == OPENING
    assert not body_text("https://example.org/article\n原文链接：https://example.org/article")
    assert not body_text("机构名称 | 发射台 | 任务代号")
    assert not body_text("快讯编号 | 4/10 某机构发布声明某机构还将继续召开会议。")
    assert body_text("快讯编号 | 4/10 来源标签\n" + OPENING) == OPENING


def test_backfill_keeps_cited_versions_and_hides_unexpanded_leads(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "DB", tmp_path / "platform.sqlite3")
    monkeypatch.setattr(core, "RUNTIME", tmp_path)
    core.init()
    project = "prj_default"
    url = "https://example.org/report"
    source = core.store_document(project, "Satellite data report",
                                 f"Satellite data report\n{OPENING}\n原文链接：{url}",
                                 url=url, kind="intel", metadata={"platform": "defense_news"})
    lead = core.store_document(project, "Headline only",
                               "Headline only\n原文链接：https://example.org/lead",
                               url="https://example.org/lead", kind="intel")
    monkeypatch.setattr(intelligence_content, "fetch_article",
                        lambda link, title: (OPENING + "\n\n" + DETAIL, link) if link == url else ("", ""))
    client = TestClient(main.app)
    scope = {"project_id": project}
    assert client.post("/api/v1/evidence", json={**scope, "version_id": source["version_id"],
                                                "quote": OPENING[:35]}).status_code == 201
    summary = client.post("/api/v1/intel-hub/library/readability", json={**scope, "fetch_limit": 10}).json()
    assert summary["extracted"] == 1 and summary["leads"] == 1
    result = client.get("/api/v1/portal/intelligence", params=scope).json()
    assert [item["id"] for item in result["items"]] == [source["document_id"]]
    detail = client.get("/api/v1/portal/intelligence/" + source["document_id"], params=scope).json()
    assert detail["content_scope"] == "web_article"
    assert detail["content"] == OPENING + "\n\n" + DETAIL
    assert detail["version_id"] != source["version_id"]
    assert core.one("SELECT content FROM document_versions WHERE id=?", (source["version_id"],))["content"].endswith(url)
    assert core.one("SELECT version_id FROM evidence")["version_id"] == source["version_id"]
    assert client.get("/api/v1/portal/intelligence/" + lead["document_id"], params=scope).json()["content"] == ""
    second = intelligence_content.refresh_project(project, fetch_limit=10)
    assert second["attempted"] == 0

