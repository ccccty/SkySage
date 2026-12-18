# -*- coding: utf-8 -*-
"""定点返修：清掉文献编号与期刊名引用，补齐具体型号/项目点名。"""
import json, os, re, sys
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
sys.stdout.reconfigure(encoding='utf-8')
from gen_research import call, clean, lint, write_md, zh_len  # noqa: E402

DRAFTS = os.path.join(ROOT, '破甲', '_data', 'drafts.json')
BRIEFS = os.path.join(ROOT, '破甲', '_data', 'briefs.json')
TARGETS = [int(x) for x in (sys.argv[1] if len(sys.argv) > 1 else '15,18,22,25,39').split(',')]

PROMPT = '''这是平台的一篇专题研判正文，需要做一次事实保持的语言清理：
1 删掉全部文献编号（形如 A03693、B0160）与期刊名、卷期、页码引用，把该处的研究结论直接叙述出来，读起来是研判者自己的判断。
2 不得出现「文献」「论文」「该文」这类提法指代具体文章，也不要写「据××报道」。
3 型号、机构、数字、年份一个都不能改动或删除。
4 保留原有段落结构与 1500 字以上篇幅。
5 若正文点名的具体型号或项目不足两个，请依据事实补足到两个以上（只能用正文已有或公认公开的型号，不得编造）。
只输出清理后的正文。

正文：
{body}'''

briefs = {b['seq']: b for b in json.load(open(BRIEFS, encoding='utf-8'))}
drafts = json.load(open(DRAFTS, encoding='utf-8'))
by_seq = {d['seq']: d for d in drafts}
for seq in TARGETS:
    d = by_seq[seq]
    body, meta = call([{'role': 'user', 'content': PROMPT.format(body=d['body'])}], max_tokens=6000)
    body = clean(body)
    left = re.findall(r'[AB]\d{5}', body)
    if left:
        body = re.sub(r'[AB]\d{5}号?文献', '相关研究', body)
        body = re.sub(r'[AB]\d{5}', '', body)
        body = re.sub(r'（\s*[，、]', '（', body)
        body = re.sub(r'\s{2,}', ' ', body)
    d['body'] = body
    d['chars'] = zh_len(body)
    d['issues'] = lint(body)
    d['path'] = write_md(briefs[seq], body)
    print('%02d %-24s %4d字 remaining=%s issues=%s' % (seq, d['title'], d['chars'], re.findall(r'[AB]\d{5}', body), d['issues']))
json.dump([by_seq[k] for k in sorted(by_seq)], open(DRAFTS, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
