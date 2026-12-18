# -*- coding: utf-8 -*-
"""把 破甲/研判 下的专题研判 markdown 入库并上架到门户研报中心。

写入：
  manuscripts            id=core.uid('ms')，project_id='prj_default'，kind='intelligence'
  manuscript_versions    同步 content 与 metadata（revision=1）
  portal_report_editions (manuscript_id, 1, topic, summary, published_at, 1)

幂等：按 title（kind='intelligence'）查重，已存在则跳过；版本与上架同样按主键判重。
用法：
  python research_import.py            # 入库并打印统计
  python research_import.py --dry-run  # 只打印将写入的条目
"""
import argparse
import glob
import json
import os
import re
import sys

ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
sys.stdout.reconfigure(encoding='utf-8')

from backend import core  # noqa: E402

SRC = os.path.join(ROOT, '破甲', '研判')
DRAFTS = os.path.join(ROOT, '破甲', '_data', 'drafts.json')
PROJECT = 'prj_default'
TOPICS = {'战略与核力量', '导弹防御与预警', '太空态势', '网络与电磁', '侦察与监视', '演习与部署',
          '军贸与国防工业', '政策与预算', '打击与交火', '非武装力量', '装备与武器系统', '综合军事'}
CATS = ('武器型号', '关键技术', '地缘冲突')


def read_md(path):
    with open(path, encoding='utf-8') as f:
        raw = f.read()
    title = ''
    body_lines = []
    for line in raw.splitlines():
        if not title and line.startswith('# '):
            title = line[2:].strip()
            continue
        body_lines.append(line)
    body = re.sub(r'\n{3,}', '\n\n', '\n'.join(body_lines)).strip()
    return title, body


def summary_of(body, limit=300):
    """取导语：读到第一个二级标题为止，跳过图片行，压掉换行。"""
    picked = []
    for line in body.splitlines():
        s = line.strip()
        if s.startswith('##'):
            break
        if not s or s.startswith('!['):
            continue
        picked.append(s)
    flat = re.sub(r'\s+', ' ', ' '.join(picked)).strip()
    flat = re.sub(r'^[#\s]+', '', flat)
    return flat[:limit]


def collect():
    drafts = {}
    if os.path.exists(DRAFTS):
        for d in json.load(open(DRAFTS, encoding='utf-8')):
            drafts[(d['cat'], d['catno'])] = d
    items = []
    for cat in CATS:
        for path in sorted(glob.glob(os.path.join(SRC, cat, '*.md'))):
            name = os.path.basename(path)
            m = re.match(r'^(\d+)_(.+)\.md$', name)
            if not m:
                continue
            catno = int(m.group(1))
            title, body = read_md(path)
            if not title or len(re.sub(r'\s', '', body)) < 800:
                print('跳过（内容不足）：', path)
                continue
            d = drafts.get((cat, catno), {})
            topic = d.get('topic') or ''
            if topic not in TOPICS:
                raise SystemExit('topic 不在平台词表：%s %s' % (path, topic))
            items.append(dict(path=path, cat=cat, catno=catno, title=title, body=body, topic=topic))
    items.sort(key=lambda x: (CATS.index(x['cat']), x['catno']))
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--repair', action='store_true',
                    help='对已存在的同名稿件按当前 markdown 校正正文、版本与摘要')
    args = ap.parse_args()
    items = collect()
    print('发现 markdown %d 篇' % len(items))
    stats = dict(inserted=0, skipped=0, editions=0, failed=0, words=0)
    for it in items:
        title, body, topic = it['title'], it['body'], it['topic']
        stats['words'] += len(re.sub(r'\s', '', body))
        with core.connect() as conn:
            hit = conn.execute(
                "SELECT id FROM manuscripts WHERE kind='intelligence' AND title=?", (title,)).fetchone()
            if hit:
                stats['skipped'] += 1
                if not args.repair:
                    print('已存在，跳过：%s -> %s' % (title, hit['id']))
                    continue
                mid = hit['id']
                ts = core.now()
                summary = summary_of(body)
                conn.execute('BEGIN IMMEDIATE')
                conn.execute("UPDATE manuscripts SET content=?, updated_at=?, metadata=? WHERE id=?",
                             (body, ts, core.dump({
                                 'status': 'published', 'source': '专题研判', 'platform': 'research',
                                 'evidence_ids': [], 'published_at': ts,
                                 'labels': ['专题研判', it['cat'], topic]}), mid))
                conn.execute("UPDATE manuscript_versions SET content=? WHERE manuscript_id=? AND revision=1",
                             (body, mid))
                conn.execute("UPDATE portal_report_editions SET topic=?, summary=? WHERE manuscript_id=? AND revision=1",
                             (topic, summary, mid))
                stats['repaired'] = stats.get('repaired', 0) + 1
                print('校正：%s -> %s' % (title, mid))
                continue
            if args.dry_run:
                print('待写入：%s ｜ %s ｜ %s ｜ %d 字' % (it['cat'], title, topic, len(body)))
                continue
            ts = core.now()
            mid = core.uid('ms')
            meta = {
                'status': 'published',
                'source': '专题研判',
                'platform': 'research',
                'evidence_ids': [],
                'published_at': ts,
                'labels': ['专题研判', it['cat'], topic],
            }
            blob = core.dump(meta)
            summary = summary_of(body)
            try:
                conn.execute('BEGIN IMMEDIATE')
                conn.execute(
                    "INSERT INTO manuscripts(id,project_id,kind,title,content,revision,metadata,created_at,updated_at)"
                    " VALUES(?,?,?,?,?,?,?,?,?)",
                    (mid, PROJECT, 'intelligence', title, body, 1, blob, ts, ts))
                conn.execute(
                    "INSERT INTO manuscript_versions(id,manuscript_id,revision,content,metadata,created_at)"
                    " VALUES(?,?,?,?,?,?)",
                    (core.uid('mv'), mid, 1, body, blob, ts))
                conn.execute(
                    "INSERT INTO portal_report_editions(manuscript_id,revision,topic,summary,published_at,is_current)"
                    " VALUES(?,?,?,?,?,1) ON CONFLICT(manuscript_id,revision) DO UPDATE SET"
                    " topic=excluded.topic, summary=excluded.summary, published_at=excluded.published_at, is_current=1",
                    (mid, 1, topic, summary, ts))
                stats['inserted'] += 1
                stats['editions'] += 1
                print('入库：%s -> %s ｜ %s' % (title, mid, topic))
            except Exception as e:
                stats['failed'] += 1
                print('失败：%s -> %s: %s' % (title, type(e).__name__, e))
    with core.connect() as conn:
        total_ms = conn.execute("SELECT count(*) c FROM manuscripts WHERE kind='intelligence'").fetchone()['c']
        total_ed = conn.execute("SELECT count(*) c FROM portal_report_editions").fetchone()['c']
        cur = conn.execute("SELECT count(*) c FROM portal_report_editions WHERE is_current=1").fetchone()['c']
        mine = conn.execute(
            "SELECT count(*) c FROM portal_report_editions p JOIN manuscripts m ON m.id=p.manuscript_id"
            " WHERE p.is_current=1 AND json_extract(m.metadata,'$.platform')='research'").fetchone()['c']
    print('---')
    print('本次写入 %(inserted)d 篇，校正 %(repaired)d 篇，命中已有 %(skipped)d 篇，失败 %(failed)d 篇，上架 %(editions)d 条，正文合计 %(words)d 字'
          % dict({'repaired': 0}, **stats))
    print('intelligence 稿件总数 %d，研报版本总数 %d，is_current=1 共 %d（其中专题研判 %d）' % (total_ms, total_ed, cur, mine))


if __name__ == '__main__':
    main()
