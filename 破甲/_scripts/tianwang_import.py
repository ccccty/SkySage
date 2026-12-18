# -*- coding: utf-8 -*-
"""把「破甲」采集的天网情报合并进天穹谋断情报库（documents/document_versions/intel_imports）。"""
import sys, os, json, re, hashlib, html, glob
from datetime import datetime, timezone

ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))

from backend import core

BREAK = r'D:\work\天穹谋断\破甲'
DET = os.path.join(BREAK, 'data', 'intel', 'details')
DOCS = os.path.join(BREAK, '成果', '情报正文')
PROJECT = 'prj_default'

TAG_RE = re.compile(r'<[^>]+>')

def plain(value):
    if not value:
        return ''
    text = TAG_RE.sub('', str(value))
    text = html.unescape(text)
    return re.sub(r'\s+', ' ', text).strip()

COUNTRIES = ["美国","俄罗斯","中国","乌克兰","以色列","伊朗","朝鲜","韩国","日本","印度","巴基斯坦","菲律宾","越南","泰国","缅甸",
 "澳大利亚","新西兰","英国","法国","德国","意大利","西班牙","荷兰","波兰","立陶宛","拉脱维亚","爱沙尼亚","芬兰","瑞典","挪威","丹麦",
 "土耳其","希腊","埃及","沙特","阿联酋","卡塔尔","科威特","巴林","约旦","黎巴嫩","叙利亚","伊拉克","也门","苏丹","利比亚","阿尔及利亚",
 "摩洛哥","尼日利亚","南非","埃塞俄比亚","索马里","肯尼亚","巴西","阿根廷","委内瑞拉","墨西哥","古巴","加拿大","哥伦比亚","智利",
 "哈萨克斯坦","乌兹别克斯坦","阿塞拜疆","亚美尼亚","格鲁吉亚","蒙古","印度尼西亚","马来西亚","新加坡","柬埔寨","孟加拉国","斯里兰卡",
 "尼泊尔","阿富汗","塞尔维亚","匈牙利","捷克","罗马尼亚","保加利亚","克罗地亚","奥地利","瑞士","比利时","葡萄牙","爱尔兰","冰岛",
 "中国台湾","中国香港"]

SECTION = {'C01': '实时态势', 'C02': '专题', 'C03': '专题', 'C04': '实时态势', 'C08': '专题',
           'E01': '专题', 'E02': '专题', 'E03': '专题', 'C0201': '专题', 'C0205': '专题', 'E0103': '专题'}

def pick_category(*texts):
    blob = ' '.join(texts)
    if re.search(r'航天|卫星|太空|在轨|发射|运载|空间站|星链|轨道', blob):
        return '航天领域'
    if re.search(r'网络|电磁|赛博|黑客|间谍|情报|侦察|监控', blob):
        return '情报与安全'
    if re.search(r'作战|冲突|打击|袭击|战争|轰炸|交火|进攻|防御|演习|歼灭|阵亡|伤亡', blob):
        return '冲突与作战'
    return '军事领域'

def pick_topic(*texts):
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

def fallback_url(title, published):
    digest = hashlib.sha1((title + '|' + published).encode('utf-8')).hexdigest()[:20]
    return 'intel://' + digest

def iso(value):
    if not value:
        return None
    text = str(value).strip()
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d'):
        try:
            return datetime.strptime(text[:len(datetime.now().strftime(fmt))], fmt).replace(tzinfo=timezone.utc).isoformat(timespec='seconds')
        except ValueError:
            continue
    return None

def md_path(article_id, article_type, title, date, index):
    key = article_id
    return index.get(key)

def main():
    files = [f for f in os.listdir(DET) if f.endswith('.json')]
    index = {}
    idx_file = os.path.join(BREAK, '成果', '情报正文', '_index.json')
    try:
        for row in json.load(open(idx_file, encoding='utf-8')):
            index[row.get('articleId')] = os.path.join(DOCS, row.get('file', ''))
    except Exception:
        pass

    imported = duplicates = skipped = 0
    by_type = {}
    for name in files:
        try:
            item = json.load(open(os.path.join(DET, name), encoding='utf-8'))
        except Exception:
            skipped += 1
            continue
        title = plain(item.get('title'))
        body = plain(item.get('content'))
        summary = plain(item.get('summary')) or plain(item.get('topScoreContext'))
        en = plain(item.get('enContent'))
        if not title and not body:
            skipped += 1
            continue
        if not body and en:
            body = en
        if not body and summary:
            body = summary
        if not body:
            skipped += 1
            continue
        kind = str(item.get('articleType') or '')
        published = item.get('reportTime') or item.get('createTime') or ''
        original = plain(item.get('originalUrl'))
        url = original or fallback_url(title, published)
        labels = [plain(x) for x in (item.get('label') or []) if plain(x)]
        keywords = [plain(x) for x in (item.get('keywords') or []) if plain(x)]
        source = plain(item.get('source')) or plain(item.get('sourceEn'))
        section = SECTION.get(kind, '实时态势')
        category = pick_category(title, summary, ' '.join(labels))
        topic = pick_topic(title, summary, ' '.join(labels), ' '.join(keywords))
        countries = [c for c in COUNTRIES if c in (title + ' ' + summary + ' '.join(labels))]
        if len(body) > 500:
            scope = 'web_article'
        elif len(body) > 200:
            scope = 'feed_excerpt'
        else:
            scope = 'lead'
        meta = {
            'title': title or '天网情报',
            'original_url': original or None,
            'source': source,
            'platform': 'tianwang',
            'section': section,
            'category': category,
            'topic': topic,
            'published_at': iso(published),
            'imported_at': core.now(),
            'title_zh': title,
            'summary': summary or body[:180],
            'source_summary': summary or body[:180],
            'summary_language': 'zh',
            'content_scope': scope,
            'reading_version': 2,
            'countries': countries,
            'models': [],
            'tianwang': {
                'article_id': item.get('articleId'),
                'article_type': kind,
                'article_type_name': plain(item.get('articleTypeName')),
                'labels': labels,
                'source_id': item.get('sourceId'),
                'hits': item.get('hits'),
                'original_url': original or None,
            },
        }
        if labels:
            meta['desc_zh'] = '、'.join(labels)
        record = core.store_document(PROJECT, title or '天网情报', body, url=url, kind='intel',
                                     metadata=meta, file_path=index.get(item.get('articleId')), keep_current=True)
        if record.get('duplicate'):
            duplicates += 1
            continue
        imported += 1
        by_type[kind] = by_type.get(kind, 0) + 1
        try:
            core.execute('INSERT OR IGNORE INTO intel_imports VALUES(?,?,?,?,?,?)',
                         (core.uid('intl'), PROJECT, 'intel', url,
                          core.dump({'document_id': record['document_id'], 'version_id': record['version_id'],
                                     'title': title}), core.now()))
        except Exception:
            pass
    print(json.dumps({'files': len(files), 'imported': imported, 'duplicates': duplicates,
                      'skipped': skipped, 'by_type': by_type}, ensure_ascii=False))

if __name__ == '__main__':
    main()
