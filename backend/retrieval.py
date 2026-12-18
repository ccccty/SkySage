from __future__ import annotations
import ipaddress
import socket
import xml.etree.ElementTree as ET
import re
import sys
from urllib.parse import urljoin, urlparse
import httpx
from bs4 import BeautifulSoup
from .core import ROOT, decode, rows, settings
from .core import redact
from .security import PinnedPublicTransport,public_addresses,bounded_json
import time

sys.path.insert(0, str(ROOT / "engines" / "Scrapling"))
sys.path.insert(0, str(ROOT / "engines" / "sourcing"))

def classify(title,content):
    try:
        from sourcing.core.taxonomy import tag_item
        return tag_item(title,content[:20000])
    except ImportError:
        return {}

def public_url(url):
    public_addresses(url)
    return url

def get_public(url, max_bytes=12*1024*1024, *, timeout=25, max_seconds=60):
    started=time.monotonic()
    with httpx.Client(transport=PinnedPublicTransport(),timeout=timeout, follow_redirects=False, trust_env=False, headers={"User-Agent":"TianqiongResearch/0.1 (+local research collector)"}) as client:
        for _ in range(5):
            with client.stream("GET",url) as r:
                if r.status_code in {301,302,303,307,308}:
                    url=urljoin(url,r.headers["location"])
                    continue
                r.raise_for_status()
                data=bytearray()
                for block in r.iter_bytes():
                    if time.monotonic()-started>max_seconds:raise ValueError('采集超过总时限')
                    data.extend(block)
                    if len(data)>max_bytes:
                        raise ValueError("响应超过 12 MB，请下载后使用文件导入")
                return bytes(data),r.headers.get("content-type",""),url
    raise ValueError("重定向次数过多")

def html_text(raw):
    soup=BeautifulSoup(raw,"html.parser")
    title=soup.title.get_text(" ",strip=True) if soup.title else "网页资料"
    for tag in soup(["script","style","nav","footer","header","noscript"]):
        tag.decompose()
    node=soup.find("article") or soup.find("main") or soup.body or soup
    paragraphs = [part.get_text(" ", strip=True) for part in node.find_all(["p", "blockquote"])]
    readable = [part for part in paragraphs if len(part) >= 35]
    if len(readable) > 1:
        return title, "\n\n".join(readable), "beautifulsoup-paragraphs"
    # Reuse the copied Scrapling parser when available; deterministic fallback is explicit.
    parser="beautifulsoup"
    try:
        from scrapling.parser import Selector
        selector=Selector(str(node))
        content=selector.get_all_text(separator="\n",strip=True)
        parser="scrapling"
    except ImportError:
        content=node.get_text("\n",strip=True)
    return title,content,parser

def local_search(project_id,query,limit=20):
    terms=[x.lower() for x in re.findall(r"[\w\u4e00-\u9fff]+",query) if x]
    result=[]
    for d in rows("SELECT d.*,v.id version_id,v.content,v.metadata FROM documents d JOIN document_versions v ON v.id=d.current_version_id WHERE d.project_id=? ORDER BY d.created_at DESC",(project_id,)):
        text=d["content"]; hay=(d["title"]+"\n"+text).lower()
        score=sum(hay.count(t) for t in terms)
        if not score:
            continue
        pos=min([hay.find(t) for t in terms if t in hay] or [0]); start=max(0,pos-60)
        result.append({"provider_id":"local_index","title":d["title"],"url":d["url"],"snippet":text[start:start+400],"document_id":d["id"],"document_version_id":d["version_id"],"evidence_status":"stored_content","rank_score":score})
    return sorted(result,key=lambda x:x["rank_score"],reverse=True)[:limit]

def remote_search(query,limit):
    key=settings(True)["search_api_key"]
    if not key:
        raise ValueError("DeepSeek API Key 未配置，请在系统设置中填写")
    if len(query)>128:
        raise ValueError("官方搜索词最多 128 个字符，请缩短查询")
    with httpx.Client(timeout=25) as c:
        data=bounded_json(c,'POST',"https://api.deepseek.com/v1/tools/search",headers={"Authorization":f"Bearer {key}"},json={"query":query,"count":min(limit,50),"need_content":False},max_seconds=30)
        if not isinstance(data,dict) or not isinstance(data.get('results'),list):raise ValueError('检索接口结果结构无效')
        return [{"provider_id":"deepseek_web","title":d.get("title",""),"url":d.get("url"),"snippet":d.get("snippet") or d.get("summary",""),"published_at":d.get("date"),"evidence_status":"lead_only","rank_score":d.get("rerank_score")} for d in data['results'][:limit] if isinstance(d,dict)]

def kb_search(query,limit):
    cfg=settings(True); kb=cfg["kb"]
    if not kb.get("enabled") or not kb.get("base_url") or not kb.get("search_path"):
        raise ValueError("现有知识库接口未配置")
    headers={"Authorization":f"Bearer {cfg['kb_api_key']}"} if cfg.get("kb_api_key") else {}
    with httpx.Client(timeout=kb.get("timeout_seconds",15)) as c:
        raw=bounded_json(c,'POST',kb["base_url"].rstrip("/")+"/"+kb["search_path"].lstrip("/"),headers=headers,json={kb.get("query_field","query"):query,"top_k":limit},max_seconds=60)
    items=raw
    for part in kb.get("results_field","results").split("."):
        if not isinstance(items,dict) or part not in items:raise ValueError('知识库结果字段映射不存在')
        items=items[part]
    if not isinstance(items,list) or any(not isinstance(x,dict) for x in items[:limit]):
        raise ValueError("知识库结果字段必须映射到数组")
    return [{"provider_id":"external_kb","title":d.get(kb.get("title_field","title"),"知识库资料"),"snippet":d.get(kb.get("text_field","text"),""),"external_id":d.get(kb.get("id_field","id")),"external_version":d.get(kb.get("version_field","version")),"locator":d.get(kb.get("locator_field","locator")),"evidence_status":"external_reference","allow_external_model":kb.get("allow_external_model",False)} for d in items[:limit]]

PROVIDERS=("local_index","deepseek_web","external_kb")
MODE_PROVIDERS={"local_only":["local_index"],"web_only":["deepseek_web"],"kb_only":["external_kb"],
                "hybrid":["local_index","deepseek_web","external_kb"]}

def pick_providers(mode="hybrid",sources=None):
    """多选优先：sources 里出现的通道按固定顺序执行；为空时回落到旧的 mode 单选。"""
    picked=[name for name in (sources or []) if name in PROVIDERS]
    chosen=[name for name in PROVIDERS if name in picked]
    return chosen or MODE_PROVIDERS.get(mode) or MODE_PROVIDERS["hybrid"]

def search(project_id,query,mode="hybrid",limit=20,sources=None):
    from concurrent.futures import ThreadPoolExecutor,as_completed
    functions={"local_index":lambda:local_search(project_id,query,limit),"deepseek_web":lambda:remote_search(query,limit),"external_kb":lambda:kb_search(query,limit)}
    chosen=pick_providers(mode,sources)
    results=[];statuses=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs={pool.submit(functions[p]):p for p in chosen}
        for task in as_completed(jobs):
            p=jobs[task]
            try:
                items=task.result();results.extend(items)
                statuses.append({"provider_id":p,"status":"success","count":len(items)})
            except Exception as e:
                text=redact(e)
                if isinstance(e,httpx.HTTPStatusError):
                    text=f"上游返回 HTTP {e.response.status_code}，请检查配置、额度和访问权限"
                statuses.append({"provider_id":p,"status":"error","message":text[:300]})
    seen=set();unique=[]
    for item in results:
        key=item.get("document_id") or item.get("url") or (item.get("provider_id"),item.get("external_id"),item.get("snippet"))
        if key not in seen:
            seen.add(key); unique.append(item)
    ok=sum(s["status"]=="success" for s in statuses)
    return {"results":unique[:limit],"provider_statuses":statuses,"status":"success" if ok==len(chosen) else "partial" if ok else "failed"}

def parse_feed(raw):
    root=ET.fromstring(raw)
    entries=root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    out=[]
    for e in entries[:30]:
        def find(name):
            x=e.find(name)
            return x if x is not None else e.find("{http://www.w3.org/2005/Atom}"+name)
        title=find("title");link=find("link")
        from engines.sourcing.sourcing.core.news_text import body_text
        name = title.text if title is not None else "RSS 条目"
        candidates = (e.find("{http://purl.org/rss/1.0/modules/content/}encoded"), find("content"), find("description"), find("summary"))
        content = ""
        for candidate in candidates:
            if candidate is None:
                continue
            value = candidate.text or "\n".join("".join(child.itertext()) for child in candidate)
            content = body_text(value, titles=(name,))
            if content:
                break
        out.append({"title":name,"url":(link.text or link.attrib.get("href")) if link is not None else None,"content":content})
    return out
