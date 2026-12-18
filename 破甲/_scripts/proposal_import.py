# -*- coding: utf-8 -*-
"""把我的项目书产出上架到门户研报中心（kind=proposal），docx/pdf 作为附件。"""
import sys, os, re, json, shutil, hashlib, logging
from datetime import datetime, timezone

ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
logging.disable(logging.WARNING)
from backend import core

SRC = r'D:\资产_产出\工作流\项目书产出'
PROJECT = 'prj_default'
STORE = os.path.join(ROOT, 'runtime', 'files', 'proposals')
os.makedirs(STORE, exist_ok=True)

H1 = re.compile(r'^#\s+(.+?)\s*$', re.M)
SUFFIX = re.compile(r'_(项目建议书|申报书|建议书|申请书)$')

def clean_md(text):
    lines = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith('#') or set(s) <= set('-|: '):
            continue
        s = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', s)
        s = re.sub(r'[#*>]', '', s)
        if s:
            lines.append(s)
    return ' '.join(lines)

def topic_of(*texts):
    blob = ' '.join(texts)
    rules = [
        (r'核|战略力量|威慑|洲际|弹道导弹|核潜艇', '战略与核力量'),
        (r'反导|防空|拦截|预警|雷达|导引头', '导弹防御与预警'),
        (r'卫星|航天|在轨|星链', '太空态势'),
        (r'网络|电磁|干扰|电子战|赛博', '网络与电磁'),
        (r'侦察|监视|检测|识别|跟踪|观测', '侦察与监视'),
        (r'部署|演习|调动', '演习与部署'),
        (r'军贸|出口|订单|交付', '军贸与国防工业'),
        (r'预算|法案|政策|规划', '政策与预算'),
        (r'无人机|蜂群|无人', '装备与武器系统'),
        (r'舰船|潜艇|航母|战机|坦克|装甲|导弹', '装备与武器系统'),
    ]
    for pattern, topic in rules:
        if re.search(pattern, blob):
            return topic
    return '综合军事'

def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec='seconds')

def main():
    imported, skipped, duplicated = 0, 0, 0
    detail = []
    for name in sorted(os.listdir(SRC)):
        folder = os.path.join(SRC, name)
        if not os.path.isdir(folder) or name.startswith('.'):
            continue
        body_path = os.path.join(folder, '正文.md')
        docs = [f for f in os.listdir(folder)
                if f.lower().endswith(('.docx', '.pdf')) and not f.startswith('~$')]
        if not os.path.isfile(body_path) and not docs:
            skipped += 1
            detail.append({'folder': name, 'reason': '无正文与成稿'})
            continue
        body = ''
        if os.path.isfile(body_path):
            body = open(body_path, encoding='utf-8').read()
        m = H1.search(body)
        primary = None
        for f in docs:
            if SUFFIX.search(os.path.splitext(f)[0]):
                primary = f
                break
        if primary is None:
            for candidate in ('正文_终版.docx', '正文.docx'):
                if candidate in docs:
                    primary = candidate
                    break
        if primary is None and docs:
            primary = docs[0]
        title = (m.group(1).strip() if m else '') or (SUFFIX.sub('', os.path.splitext(primary)[0]) if primary else name)
        if not body and primary and primary.lower().endswith('.docx'):
            try:
                from docx import Document
                body = '\n\n'.join(p.text for p in Document(os.path.join(folder, primary)).paragraphs if p.text.strip())
            except Exception:
                body = ''
        if len(body) < 200:
            skipped += 1
            detail.append({'folder': name, 'reason': '正文过短', 'title': title})
            continue
        if core.one("SELECT id FROM manuscripts WHERE project_id=? AND kind='proposal' AND title=?", (PROJECT, title)):
            duplicated += 1
            detail.append({'folder': name, 'title': title, 'reason': '已存在'})
            continue
        flat = clean_md(body)
        summary = flat[:400]
        topic = topic_of(title, flat[:800])
        stamp = max(os.path.getmtime(os.path.join(folder, f)) for f in os.listdir(folder)
                    if os.path.isfile(os.path.join(folder, f))) if docs else os.path.getmtime(body_path)
        now = core.now()
        ms_id = core.uid('ms')
        meta = {
            'status': 'published',
            'evidence_ids': [],
            'source': '项目书产出',
            'platform': 'proposal',
            'published_at': iso(stamp),
            'proposal': {'folder': name, 'primary': primary, 'files': docs,
                         'chapters': len(os.listdir(os.path.join(folder, '正文章节')))
                         if os.path.isdir(os.path.join(folder, '正文章节')) else 0},
        }
        core.execute("INSERT INTO manuscripts VALUES(?,?,?,?,?,?,?,?,?)",
                     (ms_id, PROJECT, 'proposal', title, body, 1, core.dump(meta), now, now))
        core.execute("INSERT INTO manuscript_versions VALUES(?,?,?,?,?,?)",
                     (core.uid('msv'), ms_id, 1, body, core.dump(meta), now))
        core.execute("INSERT INTO portal_report_editions VALUES(?,?,?,?,?,1)",
                     (ms_id, 1, topic, summary, iso(stamp)))
        attached = []
        for order, f in enumerate([primary] + [x for x in docs if x != primary and x.lower().endswith('.pdf')]):
            if not f:
                continue
            src = os.path.join(folder, f)
            ext = os.path.splitext(f)[1].lower()
            dest = os.path.join(STORE, '%s_%d%s' % (ms_id, order, ext))
            shutil.copyfile(src, dest)
            sha = hashlib.sha256(open(src, 'rb').read()).hexdigest()
            core.execute("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?,?,?)",
                         (core.uid('art'), PROJECT, None, f,
                          'proposal_pdf' if ext == '.pdf' else 'proposal_doc',
                          dest, sha, os.path.getsize(src),
                          core.dump({'manuscript_id': ms_id, 'revision': 1, 'title': title,
                                     'source': '项目书产出'}), now))
            attached.append(f)
        imported += 1
        detail.append({'folder': name, 'title': title, 'topic': topic, 'attachment': attached})
    print(json.dumps({'imported': imported, 'duplicated': duplicated, 'skipped': skipped,
                      'items': detail}, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()
