# -*- coding: utf-8 -*-
"""把天网采集的研报原文 PDF 作为「精选研报」上架门户：manuscripts + editions + artifacts。"""
import sys, os, re, json, csv, shutil, hashlib, logging
logging.getLogger('pypdf').setLevel(logging.CRITICAL)
logging.disable(logging.WARNING)
from datetime import datetime, timezone

ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core

BREAK = os.path.join(ROOT, '破甲')
PDF_DIR = os.path.join(BREAK, '成果', '研报PDF')
CSV_PATH = os.path.join(BREAK, '成果', '07_研报附件清单.csv')
DET = os.path.join(BREAK, 'data', 'intel', 'details')
PROJECT = 'prj_default'
STORE = os.path.join(ROOT, 'runtime', 'files', 'research')
os.makedirs(STORE, exist_ok=True)

TAG_RE = re.compile(r'<[^>]+>')
ILLEGAL = re.compile(r'[\\/:*?"<>|]')

def pdf_text(path, pages=8):
    """PDF 原文前若干页转纯文本；失败返回空串。"""
    try:
        from pypdf import PdfReader
        reader = PdfReader(path)
        chunks = []
        for page in reader.pages[:pages]:
            text = page.extract_text() or ''
            if text.strip():
                chunks.append(text)
        return re.sub(r'\s+', ' ', ' '.join(chunks)).strip()
    except Exception:
        return ''

def plain(v):
    if not v:
        return ''
    import html as h
    return re.sub(r'\s+', ' ', h.unescape(TAG_RE.sub('', str(v)))).strip()

def safe_name(name):
    s = ILLEGAL.sub('_', name or '')[:120]
    return s if s.lower().endswith('.pdf') else s + '.pdf'

def iso(v):
    if not v:
        return core.now()
    text = str(v).strip()
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d'):
        try:
            return datetime.strptime(text[:len(datetime.now().strftime(fmt))], fmt).replace(tzinfo=timezone.utc).isoformat(timespec='seconds')
        except ValueError:
            continue
    return core.now()

def topic_of(*texts):
    blob = ' '.join(texts)
    rules = [
        (r'核|战略力量|威慑|洲际|弹道导弹|核潜艇|核武', '战略与核力量'),
        (r'反导|防空|拦截|预警|萨德|爱国者|铁穹', '导弹防御与预警'),
        (r'太空|卫星|航天|发射|在轨|星链|空间站', '太空态势'),
        (r'网络|电磁|电子战|干扰|赛博|黑客', '网络与电磁'),
        (r'侦察|监视|情报|无人机侦察|预警机', '侦察与监视'),
        (r'演习|部署|调动|集结|驻扎|轮换', '演习与部署'),
        (r'军贸|出口|订单|合同|交付|采购|销售', '军贸与国防工业'),
        (r'预算|法案|国会|政策|拨款|国防部|白皮书', '政策与预算'),
        (r'打击|交火|袭击|空袭|炮击|爆炸|摧毁|击落', '打击与交火'),
        (r'武装|民兵|叛乱|恐怖|胡塞|塔利班|真主党', '非国家武装'),
        (r'舰|潜艇|航母|驱逐|护卫|两栖|战机|坦克|导弹|火炮|雷达|无人机|装甲', '装备与武器系统'),
    ]
    for pattern, topic in rules:
        if re.search(pattern, blob):
            return topic
    return '综合军事'

def main():
    rows = list(csv.DictReader(open(CSV_PATH, encoding='utf-8-sig')))
    seen_files = {}
    imported = skipped = duplicated = 0
    touched = []
    for row in rows:
        name = (row.get('附件名') or '').strip()
        if not name:
            skipped += 1
            continue
        fname = safe_name(name)
        src = os.path.join(PDF_DIR, fname)
        if not os.path.isfile(src):
            skipped += 1
            continue
        if src in seen_files:
            duplicated += 1
            continue
        aid = (row.get('articleId') or '').strip()
        title = plain(row.get('标题')) or os.path.splitext(fname)[0]
        source = plain(row.get('来源'))
        published = iso(row.get('时间'))
        detail = {}
        try:
            detail = json.load(open(os.path.join(DET, aid + '.json'), encoding='utf-8'))
        except Exception:
            detail = {}
        body = plain(detail.get('content')) or plain(detail.get('summary')) or plain(detail.get('enContent'))
        summary = plain(detail.get('summary')) or body[:240]
        if len(body) < 80:
            extracted = pdf_text(src)
            if len(extracted) > len(body):
                body = extracted
                summary = summary or extracted[:400]
        labels = [plain(x) for x in (detail.get('label') or []) if plain(x)]
        if len(body) < 40 and len(summary) < 20:
            skipped += 1
            continue
        content = body if len(body) >= len(summary) else summary
        topic = topic_of(title, summary, ' '.join(labels))
        # 幂等：同一 PDF 文件名 + 标题已上架则跳过
        exists = core.one(
            "SELECT m.id FROM manuscripts m WHERE m.project_id=? AND m.kind='intelligence' AND m.title=?",
            (PROJECT, title))
        if exists:
            duplicated += 1
            seen_files[src] = exists['id']
            continue
        now = core.now()
        ms_id = core.uid('ms')
        sha = hashlib.sha256(open(src, 'rb').read()).hexdigest()
        size = os.path.getsize(src)
        dest = os.path.join(STORE, ms_id + '.pdf')
        shutil.copyfile(src, dest)
        meta = {
            'status': 'published',
            'evidence_ids': [],
            'source': source,
            'platform': 'tianwang',
            'published_at': published,
            'pdf': {'name': name, 'file': fname, 'bytes': size, 'sha256': sha, 'article_id': aid},
            'tianwang': {'article_id': aid, 'article_type': plain(detail.get('articleType')),
                         'labels': labels, 'source_id': detail.get('sourceId'),
                         'original_url': plain(detail.get('originalUrl'))},
        }
        core.execute("INSERT INTO manuscripts VALUES(?,?,?,?,?,?,?,?,?)",
                     (ms_id, PROJECT, 'intelligence', title, content, 1, core.dump(meta), now, now))
        core.execute("INSERT INTO manuscript_versions VALUES(?,?,?,?,?,?)",
                     (core.uid('msv'), ms_id, 1, content, core.dump(meta), now))
        core.execute("INSERT INTO portal_report_editions VALUES(?,?,?,?,?,1)",
                     (ms_id, 1, topic, summary[:400], published))
        art_id = core.uid('art')
        core.execute("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?,?,?)",
                     (art_id, PROJECT, None, name, 'research_pdf', dest, sha, size,
                      core.dump({'manuscript_id': ms_id, 'revision': 1, 'title': title,
                                 'source': source, 'article_id': aid}), now))
        imported += 1
        touched.append({'ms': ms_id, 'title': title, 'pdf': name})
        seen_files[src] = ms_id
    print(json.dumps({'rows': len(rows), 'imported': imported, 'duplicated': duplicated,
                      'skipped': skipped, 'sample': touched[:3]}, ensure_ascii=False))

if __name__ == '__main__':
    main()
