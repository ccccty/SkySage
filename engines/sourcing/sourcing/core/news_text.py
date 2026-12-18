"""Shared, source-grounded text cleanup for public news and feed excerpts."""
from __future__ import annotations

import html
import re
from html.parser import HTMLParser

_BLOCKS = {"p", "br", "div", "li", "blockquote", "article", "section", "h1", "h2", "h3"}
_HIDDEN = {"script", "style", "template", "noscript", "svg"}
_LINK = re.compile(r"https?://[^\s<>]+")
_CJK = re.compile(r"[\u3400-\u9fff]")
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
_SENTENCE_END = re.compile(r"[。！？!?]+[”’\"'」』）)]*|\.(?!\w)(?!\s*[a-z])[”’\"')]*")
_BOILERPLATE = re.compile(
    r"^(?:原文链接|来源|图片来源|责任编辑|相关阅读|延伸阅读|点击阅读|阅读原文|订阅|分享本文)\s*[:：]|"
    r"^(?:read more|continue reading|learn more|click here|related articles|sign up|subscribe|advertisement|"
    r"photo credit|all rights reserved|accept cookies|share this article)(?:[\s.!:…»›-]|$)|"
    r"the post .+ appeared first on ",
    re.IGNORECASE,
)
_NUMBERED_BULLETIN = re.compile(r"^.{1,90}\|\s*\d{1,2}\s*/\s*\d{1,3}(?=\s|$)")
_CONTINUE = re.compile(r"\s*(?:[.…]{2,})?\s*(?:\[?…\]?\s*)?(?:read more|continue reading|阅读全文|阅读原文)\s*[.…»›]*$", re.I)


class _FeedHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        if tag in _HIDDEN:
            self.hidden.append(tag)
        elif not self.hidden and tag in _BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
        elif tag in _BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def plain_blocks(value):
    text = html.unescape(value or "")
    if re.search(r"</?[a-z][\w-]*(?:\s|/?>)", text, re.I):
        parser = _FeedHTML()
        parser.feed(text)
        text = "".join(parser.parts)
    return text


def clean_line(value):
    text = re.sub(r"[\u200b-\u200f\ufeff]", "", value or "")
    text = " ".join(text.split()).strip()
    text = re.sub(r" (?=[，。！？、；：,.!?])", "", text)
    return re.sub(r"(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])", "", text)


def _fingerprint(value):
    return re.sub(r"[^\w]+", "", value.casefold())


def _enough(value):
    if len(_CJK.findall(value)) >= 12:
        return True
    return len(_WORD.findall(value)) >= 8 and len(value) >= 42


def body_text(value, *, titles=(), max_chars=16000):
    """Keep substantive source blocks, without duplicated titles or navigation."""
    excluded = {_fingerprint(title) for title in titles if title}
    blocks = []
    size = 0
    for raw in plain_blocks(value).splitlines():
        line = clean_line(raw)
        if not line or _BOILERPLATE.search(line) or _NUMBERED_BULLETIN.search(line):
            continue
        line = _CONTINUE.sub("", line)
        if re.fullmatch(r"(?:https?://\S+\s*)+", line):
            continue
        # Inline links are kept when the surrounding text is substantive.
        if line.count("|") >= 2:
            continue
        key = _fingerprint(line)
        if not key or key in excluded:
            continue
        excluded.add(key)
        if not _enough(line):
            continue
        remaining = max_chars - size
        if remaining < len(line):
            line = summary_text(line, limit=remaining)
        if line:
            blocks.append(line)
            size += len(line) + 2
        if size >= max_chars:
            break
    return "\n\n".join(blocks)


def summary_text(value, *, limit=340):
    """Pick complete sentences where possible and mark source excerpts ending early."""
    if limit < 42:
        return ""
    text = clean_line(_LINK.sub("", value or ""))
    if not _enough(text):
        return ""
    endings = [match.end() for match in _SENTENCE_END.finditer(text) if match.end() <= limit]
    if endings and (len(text) > limit or text[-1:] not in '。！？.!?”’"」』）)'):
        usable = [end for end in endings if _enough(text[:end])]
        if usable:
            return text[:usable[-1]].strip()
    if len(text) <= limit:
        return text.rstrip(".… ").strip() + "…" if text.endswith(("…", "...")) else text
    cut = text[:limit - 1]
    last_break = max(cut.rfind("，"), cut.rfind("；"), cut.rfind("、"), cut.rfind(" "))
    if last_break >= limit * .65:
        cut = cut[:last_break]
    return cut.rstrip(",，;；、. …") + "…"


def localized_summary(value, original):
    """Use coherent cached Chinese prose, never a title or a list of fields."""
    text = body_text(value, max_chars=1500)
    if not text or not _SENTENCE_END.search(text):
        return ""
    if len(_CJK.findall(text)) < 12 or _fingerprint(text) == _fingerprint(original):
        return ""
    return summary_text(text)


def launch_text(*, mission, provider="", rocket="", location="", facility="", description="", planned=True):
    subject = clean_line(mission)
    if not subject:
        return ""
    facts = f"任务名称为 {subject}。"
    if provider or rocket:
        company = f"由 {provider} 执行" if provider else "该任务"
        vehicle = f"，使用 {rocket} 火箭" if rocket else ""
        facts += f"{company}{vehicle}。"
    place = "，".join(dict.fromkeys(value for value in (location, facility) if value))
    if place:
        facts += f"{'计划发射地点' if planned else '资料所列发射地点'}为 {place}。"
    extra = body_text(description, max_chars=4500)
    return facts + ("\n\n" + extra if extra else "")

