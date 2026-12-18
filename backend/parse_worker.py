"""A timeout-controlled process for untrusted document parsing."""
import sys
import json
from pathlib import Path
from .jobs import parse_bytes
from .security import MAX_TEXT_CHARS
from .runtime_guards import limit_parser_memory

def main():
    limit_parser_memory()
    source,output=map(Path,sys.argv[1:3])
    if source.stat().st_size>40*1024*1024:raise ValueError('输入文件超过大小限制')
    raw=source.read_bytes()
    if source.suffix=='.rss':
        from .retrieval import parse_feed
        text=json.dumps(parse_feed(raw),ensure_ascii=False)
    elif source.suffix=='.html':
        from .retrieval import html_text
        title,text,parser=html_text(raw)
        output.with_suffix('.meta.json').write_text(json.dumps({'title':title,'parser':parser},ensure_ascii=False),'utf-8')
    else:text=parse_bytes(raw,source.suffix.lower())
    if len(text)>MAX_TEXT_CHARS:raise ValueError('正文超过大小限制')
    output.write_text(text,'utf-8')

if __name__=='__main__':main()
