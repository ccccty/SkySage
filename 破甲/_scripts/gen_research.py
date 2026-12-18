# -*- coding: utf-8 -*-
"""调用平台 model_gateway 生成 40 篇专题研判，落盘为 markdown 并做人味自查。"""
import argparse
import json
import os
import re
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

from backend import model_gateway  # noqa: E402

BRIEFS = os.path.join(ROOT, '破甲', '_data', 'briefs.json')
DRAFTS = os.path.join(ROOT, '破甲', '_data', 'drafts.json')
OUTDIR = os.path.join(ROOT, '破甲', '研判')

FOCUS = {
    '武器型号': '围绕这一个型号写：谱系来历与改型脉络、技术特征（推进、制导、战斗部、发射方式）、实战或部署表现、局限与代价。不要写成参数表。',
    '关键技术': '围绕这一项技术写：物理与工程原理、指标之间的相互制约、国外与国内进展的差距所在、工程上真正卡住的地方。要落到具体型号或试验项目上。',
    '地缘冲突': '围绕这一地区或议题写：各方部署了什么、能力边界在哪、实际消耗与补给状况、由此产生的判断。要落到具体国家、部队、型号与数字上。',
}

SYSTEM = ('你是「天穹谋断」平台的资深研究员，长期跟踪导弹武器、反导体系与区域冲突，为决策层写专题研判。'
          '你的文字像人写的分析稿：句子长短不一，事实密集，判断有边界，不用套话。')

USER_TPL = '''选题：{title}
分类：{cat}｜专题方向：{topic}
本篇侧重：{focus}

=== 可用素材（来自平台情报库、文献库与型号库，只可引用，不得改写型号编号与数字） ===
{materials}
=== 素材结束 ===

写作要求（逐条执行）：
1. 正文 1800-2600 字，简体中文，纯文本段落，段与段之间空一行。不要 Markdown 标题、不要加粗、不要项目符号、不要编号列表。
2. 结构：第一段用一句话给出结论，直接下判断，不铺垫不介绍背景；中间 4-6 段写事实与数据，每段围绕一个具体型号、项目、机构、战役或年份展开；最后 1-2 段写影响与判断，说清谁受影响、影响多大、判断依据是什么。
3. 全文至少点名 2 个具体型号或项目、1 个具体机构、1 个具体数字（射程、速度、产量、金额、库存、年份都算），每段至少一个具体信息点。
4. 型号、机构、数字只能来自上述素材或公认公开常识（例如战斧射程约 1600 公里，PAC-3 于 2001 年服役，THAAD 拦截弹单价约 1200 万美元）。不得编造型号编号、部队番号、产量或统计数字。素材里没有的内容不写。
5. 禁止出现：来源标注与「据××报道」、URL、参考文献、待核实标记、「本文」「综上所述」「值得关注」「未来可期」、「不是……而是……」式对照、三段排比、「首先/其次/再次」式罗列、破折号（—— 或 –）、加粗小标签。
6. 结尾落在具体的部署、产能、成本或作战后果上，不写展望式空话。
7. 只输出正文。不要输出标题，不要输出任何说明或标注。'''

HUMAN_TPL = '''下面是一篇中文专题研判正文。按规则改一遍语言，事实、型号、数字、机构、年份一个都不能动，段落数与篇幅基本保持，改完不少于 1500 字：
1 去掉「不是A而是B」「并非A，而是B」这类否定对照，直接说 B。
2 删掉独立成段的一行收尾短句和「这说明」「由此可见」式点评。
3 把三段并列排比打散，改成两项或并入一句。
4 破折号改成逗号、冒号或句号。
5 删掉「值得关注」「未来可期」「本文」「综上所述」「据悉」类套话。
6 拉开句子长短，避免连续多段用同一种开头。
只输出改后的正文，不要说明，不要标题。

正文：
{body}'''

BAD_PATTERNS = [
    (r'——', '破折号'), (r'—', '破折号'), (r'–', '连接号'), (r'\*\*', '加粗'),
    (r'本文', '自我指涉'), (r'综上所述', '套话'), (r'值得关注', '套话'), (r'未来可期', '套话'),
    (r'据悉', '来源标注'), (r'据[^，。；]{0,8}报道', '来源标注'), (r'http', 'URL'),
    (r'参考文献', '参考文献'), (r'待核实', '待核实'), (r'有待观察', '套话'),
    (r'不是[^。；]{1,30}而是', '否定对照'), (r'并非[^。；]{1,30}而是', '否定对照'),
    (r'首先[，、]', '罗列'), (r'其次[，、]', '罗列'), (r'再次[，、]', '罗列'),
    (r'^\s*[-*#]\s', 'Markdown 标记'), (r'资料来源', '来源标注'),
]


def zh_len(text):
    return len(re.sub(r'\s', '', text))


def lint(text):
    issues = []
    for pat, label in BAD_PATTERNS:
        for m in re.finditer(pat, text, flags=re.M):
            issues.append('%s：%s' % (label, m.group(0)[:12]))
    # 一行收尾短句（末段前的独立短句）与整段过短
    paras = [p.strip() for p in text.split('\n') if p.strip()]
    for p in paras[:-1]:
        if len(p) <= 14 and not p.endswith('。'):
            issues.append('碎片段：%s' % p[:14])
    if len(paras) < 5:
        issues.append('段数不足：%d' % len(paras))
    return issues


def clean(text):
    t = text.strip()
    t = re.sub(r'^#+\s*.*\n+', '', t)
    t = re.sub(r'\*\*', '', t)
    t = re.sub(r'^\s*[-*]\s+', '', t, flags=re.M)
    t = t.replace('——', '，').replace('—', '，').replace('–', '至')
    t = re.sub(r'\n{3,}', '\n\n', t)
    return t.strip()


def call(messages, max_tokens=6000, attempts=4):
    last = None
    for i in range(attempts):
        try:
            return model_gateway.chat(messages, max_tokens=max_tokens)
        except Exception as e:
            last = e
            time.sleep(3 * (i + 1))
    raise last


def write_md(brief, body):
    d = os.path.join(OUTDIR, brief['cat'])
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, '%02d_%s.md' % (brief['catno'], brief['title']))
    with open(path, 'w', encoding='utf-8') as f:
        f.write('# %s\n\n%s\n' % (brief['title'], body))
    return path


def one(brief, retries=2):
    t0 = time.time()
    user = USER_TPL.format(title=brief['title'], cat=brief['cat'], topic=brief['topic'],
                           focus=FOCUS[brief['cat']], materials=brief['materials'])
    body, meta = call([{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': user}])
    body = clean(body)
    issues = lint(body) + ([] if 1500 <= zh_len(body) <= 3100 else ['字数越界：%d' % zh_len(body)])
    attempt = 1
    while issues and attempt <= retries:
        fix = ('这篇正文存在下列问题：%s。请在保留全部事实、型号与数字的前提下重写一遍，'
               '篇幅控制在 1900-2500 字，只输出正文。\n\n%s' % ('；'.join(issues[:8]), body))
        try:
            body2, _ = call([{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': fix}])
            body = clean(body2)
        except Exception as e:
            issues.append('修补失败：%s' % e)
            break
        issues = lint(body) + ([] if 1500 <= zh_len(body) <= 3100 else ['字数越界：%d' % zh_len(body)])
        attempt += 1
    # 人味自查
    try:
        hum, _ = call([{'role': 'system', 'content': '你是中文财经与军事媒体的资深编辑，只做语言层修改。'},
                       {'role': 'user', 'content': HUMAN_TPL.format(body=body)}], max_tokens=6000)
        hum = clean(hum)
        if zh_len(hum) >= 1500 and len(lint(hum)) <= len(issues):
            body, issues = hum, lint(hum)
    except Exception as e:
        issues.append('人味自查失败：%s' % e)
    path = write_md(brief, body)
    return dict(seq=brief['seq'], cat=brief['cat'], catno=brief['catno'], title=brief['title'],
                topic=brief['topic'], path=path, chars=zh_len(body), issues=issues,
                model=meta.get('model'), usage=meta.get('usage', {}).get('total_tokens'),
                secs=round(time.time() - t0, 1), body=body)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--retry-failures', action='store_true', help='重跑缺失或带问题的篇目')
    args = ap.parse_args()
    briefs = json.load(open(BRIEFS, encoding='utf-8'))
    if args.only:
        want = {int(x) for x in args.only.split(',')}
        briefs = [b for b in briefs if b['seq'] in want]
    done = {}
    if os.path.exists(DRAFTS):
        try:
            done = {d['seq']: d for d in json.load(open(DRAFTS, encoding='utf-8'))}
        except Exception:
            done = {}
    if args.retry_failures:
        done = {k: v for k, v in done.items() if not v.get('issues')}
    todo = [b for b in briefs if b['seq'] not in done]
    print('待生成 %d 篇，已存在 %d 篇' % (len(todo), len(briefs) - len(todo)))
    fails = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(one, b): b for b in todo}
        for fu in as_completed(futs):
            b = futs[fu]
            try:
                rec = fu.result()
                done[rec['seq']] = rec
                json.dump([done[k] for k in sorted(done)], open(DRAFTS, 'w', encoding='utf-8'),
                          ensure_ascii=False, indent=1)
                print('%02d %-24s %4d字 %5.1fs issues=%s' % (rec['seq'], rec['title'], rec['chars'],
                                                             rec['secs'], rec['issues'][:3]))
            except Exception as e:
                fails.append((b['seq'], b['title'], '%s: %s' % (type(e).__name__, e)))
                print('FAIL %02d %s -> %s' % (b['seq'], b['title'], e))
                traceback.print_exc()
    ok = [d for d in done.values() if not d['issues']]
    print('完成 %d 篇，干净 %d 篇，失败 %d 篇' % (len(done), len(ok), len(fails)))
    for f in fails:
        print('FAILED', f)


if __name__ == '__main__':
    main()
