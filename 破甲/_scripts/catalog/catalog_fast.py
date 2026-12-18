# -*- coding: utf-8 -*-
"""快速扩充武器型号库：Wikipedia 分类批量拉取 + 中英摘要 + 入库。"""
import sys, os, json, re, time, hashlib
import urllib.parse, urllib.request

ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core

PROXY = 'http://127.0.0.1:7897'
UA = 'TianqiongCatalog/1.0 (research; contact: local)'
CACHE = os.path.join(ROOT, '破甲', '_data', 'catalog_fast')
os.makedirs(CACHE, exist_ok=True)

CATS = [
    ('Surface-to-air missiles', '防空导弹', 'missile'),
    ('Anti-ship missiles', '反舰导弹', 'missile'),
    ('Ballistic missiles', '弹道导弹', 'missile'),
    ('Cruise missiles', '巡航导弹', 'missile'),
    ('Air-to-air missiles', '空空导弹', 'missile'),
    ('Anti-tank guided missiles', '反坦克导弹', 'missile'),
    ('Surface-to-surface missiles', '地地导弹', 'missile'),
    ('Anti-ballistic missiles', '反导拦截弹', 'missile'),
    ('Fighter aircraft', '战斗机', 'aircraft'),
    ('Bomber aircraft', '轰炸机', 'aircraft'),
    ('Attack aircraft', '攻击机', 'aircraft'),
    ('Military transport aircraft', '运输机', 'aircraft'),
    ('Unmanned combat aerial vehicles', '无人机', 'aircraft'),
    ('Military helicopters', '直升机', 'aircraft'),
    ('Guided missile destroyers', '驱逐舰', 'ship'),
    ('Aircraft carriers', '航空母舰', 'ship'),
    ('Frigates', '护卫舰', 'ship'),
    ('Submarines', '潜艇', 'ship'),
    ('Amphibious assault ships', '两栖攻击舰', 'ship'),
    ('Corvettes', '轻型护卫舰', 'ship'),
    ('Main battle tanks', '主战坦克', 'tank'),
    ('Light tanks', '轻型坦克', 'tank'),
    ('Infantry fighting vehicles', '步兵战车', 'tank'),
    ('Self-propelled artillery', '自行火炮', 'tank'),
]

COUNTRIES = ['美国', '俄罗斯', '苏联', '中国', '德国', '法国', '英国', '以色列', '印度', '日本', '韩国',
             '乌克兰', '意大利', '瑞典', '土耳其', '伊朗', '朝鲜', '巴基斯坦', '巴西', '南非', '波兰',
             '捷克', '瑞士', '西班牙', '荷兰', '挪威', '澳大利亚', '加拿大', '埃及', '越南', '中国台湾']

BAD_TITLE = re.compile(r'^(List of|Lists of|Category:|Template:|File:|Portal:|Timeline|Outline of)', re.I)

def http_json(url, tries=3):
    key = hashlib.md5(url.encode()).hexdigest()[:16]
    fp = os.path.join(CACHE, key + '.json')
    if os.path.exists(fp):
        try:
            return json.load(open(fp, encoding='utf-8'))
        except Exception:
            pass
    op = urllib.request.build_opener(urllib.request.ProxyHandler({'http': PROXY, 'https': PROXY}))
    op.addheaders = [('User-Agent', UA)]
    last = None
    for attempt in range(6):
        try:
            with op.open(url, timeout=30) as r:
                data = json.loads(r.read().decode('utf-8'))
            json.dump(data, open(fp, 'w', encoding='utf-8'), ensure_ascii=False)
            time.sleep(2.4)
            return data
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code == 429:
                time.sleep(15 + attempt * 10)
            else:
                time.sleep(3)
        except Exception as exc:
            last = exc
            time.sleep(3)
    raise last

def api(lang, params):
    params = dict(params)
    params.setdefault('format', 'json')
    params.setdefault('formatversion', '2')
    return http_json('https://' + lang + '.wikipedia.org/w/api.php?' + urllib.parse.urlencode(params))

def cat_members(cat):
    out, cont = [], None
    for _ in range(3):
        p = {'action': 'query', 'list': 'categorymembers', 'cmtitle': 'Category:' + cat,
             'cmlimit': '500', 'cmtype': 'page'}
        if cont:
            p['cmcontinue'] = cont
        d = api('en', p)
        out += [m['title'] for m in d.get('query', {}).get('categorymembers', [])]
        cont = d.get('continue', {}).get('cmcontinue')
        if not cont:
            break
        time.sleep(0.3)
    return [t for t in out if not BAD_TITLE.match(t) and 'disambiguation' not in t.lower()]

def batch_extract(lang, titles):
    res = {}
    for i in range(0, len(titles), 20):
        chunk = titles[i:i + 20]
        d = api(lang, {'action': 'query', 'prop': 'extracts', 'exintro': 1, 'explaintext': 1,
                       'redirects': 1, 'titles': '|'.join(chunk)})
        for page in d.get('query', {}).get('pages', []):
            res[page.get('title')] = page.get('extract') or ''
        time.sleep(0.25)
    return res

def batch_langlinks(titles):
    res = {}
    for i in range(0, len(titles), 20):
        chunk = titles[i:i + 20]
        d = api('en', {'action': 'query', 'prop': 'langlinks', 'lllang': 'zh', 'redirects': 1,
                       'titles': '|'.join(chunk)})
        for page in d.get('query', {}).get('pages', []):
            ll = page.get('langlinks') or []
            if ll:
                res[page.get('title')] = ll[0].get('*') or ll[0].get('title')
        time.sleep(0.25)
    return res

def first_sentence(text, limit=90):
    t = re.sub(r'\s+', ' ', (text or '')).strip()
    if not t:
        return ''
    m = re.split(r'(?<=[。！？\.])\s*', t)
    s = m[0] if m else t
    return s[:limit]

def guess_country(*texts):
    blob = ' '.join(texts)
    for c in COUNTRIES:
        if c in blob:
            return c
    en_map = {'United States': '美国', 'Russia': '俄罗斯', 'China': '中国', 'Soviet': '苏联',
              'Germany': '德国', 'France': '法国', 'United Kingdom': '英国', 'Israel': '以色列',
              'India': '印度', 'Japan': '日本', 'South Korea': '韩国', 'Ukraine': '乌克兰'}
    for k, v in en_map.items():
        if k in blob:
            return v
    return ''

def main():
    titles, meta = [], {}
    for cat, cn, level in CATS:
        try:
            ms = cat_members(cat)
        except Exception as exc:
            print('cat fail', cat, exc)
            continue
        for t in ms:
            if t not in meta:
                titles.append(t)
                meta[t] = (cn, level)
        print('cat', cat, len(ms))
    print('unique titles', len(titles))

    zh_links = batch_langlinks(titles)
    en_ex = batch_extract('en', titles)
    zh_names = [v for v in zh_links.values() if v]
    zh_ex = batch_extract('zh', zh_names[:400]) if zh_names else {}
    print('zh links', len(zh_links), 'zh extracts', len(zh_ex))

    now = core.now()
    added = 0
    src_by_level = {'missile': 'https://en.wikipedia.org/wiki/', 'aircraft': 'https://en.wikipedia.org/wiki/',
                    'ship': 'https://en.wikipedia.org/wiki/', 'tank': 'https://en.wikipedia.org/wiki/'}
    with core.connect() as conn:
        for t in titles:
            cn_cat, level = meta[t]
            zhname = zh_links.get(t) or ''
            summary = first_sentence(zh_ex.get(zhname, '')) if zhname else ''
            if not summary:
                en_s = first_sentence(en_ex.get(t, ''))
                summary = en_s[:90] if en_s else ''
            name = zhname or t
            country = guess_country(summary, en_ex.get(t, ''), t)
            mid = 'wm_' + hashlib.md5(name.encode('utf-8')).hexdigest()[:12]
            meta_json = {'source': 'wikipedia', 'title_en': t, 'zh_name': zhname}
            conn.execute(
                "INSERT OR IGNORE INTO weapon_models "
                "(id, name, alias, category, country, docs_count, parts_count, meta, created_at, "
                " category_level, source_level, source_url, service_year, origin, summary) "
                "VALUES (?,?,?,?,?,0,0,?,?,?,?,?,NULL,?,?)",
                (mid, name, t, cn_cat, country, core.dump(meta_json), now, level,
                 'medium', 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(t.replace(' ', '_')),
                 country, summary))
            if conn.total_changes:
                added += 1
    total = core.one('SELECT COUNT(*) n FROM weapon_models')['n']
    print(json.dumps({'added': added, 'total': total}, ensure_ascii=False))
    for r in core.rows('SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC'):
        print('  ', r['category_level'], r['n'])

if __name__ == '__main__':
    main()
