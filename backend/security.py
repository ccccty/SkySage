"""Boundaries for untrusted URLs, documents, and subprocess inputs."""
from __future__ import annotations
import ipaddress
import json
import re
import socket
import time
from urllib.parse import urlparse
import httpx

MAX_TEXT_CHARS=2_000_000
MAX_JSON_BYTES=8*1024*1024

def service_url(value:str):
    if not value:return value
    try:
        parsed=urlparse(value)
        if parsed.scheme not in {'http','https'} or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError()
        _=parsed.port
    except (TypeError,ValueError):
        raise ValueError('服务地址必须为不含凭证、查询参数和片段的 HTTP/HTTPS URL')
    return value.rstrip('/')

def public_addresses(url):
    service_url(url.split('#',1)[0].split('?',1)[0])
    p=urlparse(url)
    if p.username or p.password:raise ValueError('公开地址不能携带凭证')
    if p.port not in {None,80,443}:raise ValueError('公开采集仅支持 80/443 端口')
    try:
        records=socket.getaddrinfo(p.hostname,p.port or (443 if p.scheme=='https' else 80),type=socket.SOCK_STREAM)
    except OSError:
        raise ValueError('公开站点 DNS 解析失败') from None
    addresses=[]
    for record in records:
        address=ipaddress.ip_address(record[4][0])
        if not address.is_global or address.is_multicast or address.is_unspecified:
            raise ValueError('公开采集不能访问本机、内网或保留地址；知识库请使用专用接口')
        if str(address) not in addresses:addresses.append(str(address))
    if not addresses:raise ValueError('DNS 没有返回可用的公开地址')
    return addresses

class PinnedPublicTransport(httpx.BaseTransport):
    """Connect to the checked IP, keeping the original HTTP Host and TLS SNI."""
    def __init__(self):self.inner=httpx.HTTPTransport(retries=0,trust_env=False)
    def handle_request(self,request):
        addresses=public_addresses(str(request.url))
        headers=request.headers.copy()
        headers['host']=request.url.netloc.decode('ascii')
        extensions={**request.extensions,'sni_hostname':request.url.host}
        for address in addresses[:2]:
            pinned=httpx.Request(request.method,request.url.copy_with(host=address),headers=headers,stream=request.stream,extensions=extensions)
            try:return self.inner.handle_request(pinned)
            except (httpx.ConnectError,httpx.ConnectTimeout):pass
        raise ValueError('无法连接已验证的公开站点地址')
    def close(self):self.inner.close()

def bounded_json(client,method,url,*,max_bytes=MAX_JSON_BYTES,max_seconds=300,**kwargs):
    started=time.monotonic();data=bytearray()
    with client.stream(method,url,**kwargs) as response:
        response.raise_for_status()
        for block in response.iter_bytes():
            if time.monotonic()-started>max_seconds:raise ValueError('上游请求超过总时限')
            if len(data)+len(block)>max_bytes:raise ValueError('上游响应超过大小限制')
            data.extend(block)
    def reject_constant(value):raise ValueError('JSON 中含有非有限数值')
    try:return json.loads(data,parse_constant=reject_constant)
    except (UnicodeError,ValueError):raise ValueError('上游返回的 JSON 格式无效') from None

def safe_markdown_images(content,project_id,work):
    """Only registered raster artifacts belonging to this project may be embedded."""
    from pathlib import Path
    import shutil
    from . import core
    if re.search(r'<\s*(?:img|iframe|object|embed|svg)\b',content,re.I):
        raise ValueError('导出不允许 HTML 图片或外部嵌入；请使用当前项目 artifact:// 图片引用')
    pattern=re.compile(r'!\[[^\]\n]*\]\(\s*(?:<([^>]+)>|([^\s)]+))(?:\s+["\'][^\n]*?["\'])?\s*\)')
    def replace(match):
        target=match.group(1) or match.group(2)
        if not re.fullmatch(r'artifact://art_[a-f0-9]{16}',target):
            raise ValueError('图片引用越界：仅允许当前项目已登记的 artifact:// 图片，禁止本机路径和外部网址')
        ident=target.split('://',1)[1]
        item=core.one('SELECT * FROM artifacts WHERE id=? AND project_id=?',(ident,project_id))
        if not item:raise ValueError('图片产物不存在或不属于当前项目')
        path=Path(item['path']).resolve()
        if not path.is_relative_to(core.RUNTIME) or path.suffix.lower() not in {'.png','.jpg','.jpeg','.webp'} or not path.is_file():
            raise ValueError('不是允许导出的项目图片')
        from PIL import Image
        with Image.open(path) as image:image.verify()
        dest=work/'assets'/(ident+path.suffix.lower());dest.parent.mkdir(exist_ok=True)
        shutil.copy2(path,dest)
        metadata=__import__('json').loads(item.get('metadata') or '{}')
        source_id=metadata.get('source_artifact_id')
        if source_id:
            source=core.one('SELECT * FROM artifacts WHERE id=? AND project_id=?',(source_id,project_id))
            if not source:raise ValueError('图片缺少对应的可编辑图源')
            source_path=Path(source['path']).resolve()
            if not source_path.is_relative_to(core.RUNTIME) or source_path.suffix!='.drawio' or not source_path.is_file():raise ValueError('图源路径无效')
            source_dest=work/'图源'/(source_id+'.drawio');source_dest.parent.mkdir(exist_ok=True)
            shutil.copy2(source_path,source_dest)
        return match.group(0).replace(target,dest.relative_to(work).as_posix())
    converted=pattern.sub(replace,content)
    # Reference-style images are unsupported: never pass unchecked paths to an exporter.
    if re.search(r'!\[',pattern.sub('',content)):
        raise ValueError('图片引用格式不受支持，请使用 ![说明](artifact://产物ID)')
    return converted
