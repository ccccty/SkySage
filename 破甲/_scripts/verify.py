# -*- coding: utf-8 -*-
"""成稿自检：字数、禁用项、型号/机构/数字密度。"""
import glob, json, os, re, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\work\天穹谋断'
drafts = json.load(open(os.path.join(ROOT, '破甲', '_data', 'drafts.json'), encoding='utf-8'))
fv = json.load(open(os.path.join(ROOT, '七部', '_fvdb.json'), encoding='utf-8'))
MODELS = set()
for m in fv['models']:
    MODELS.add(m['kw'])
    MODELS.add(re.sub(r'[A-Za-z0-9\-\s]', '', m['n']))
MODELS |= {'鹰击-21', '东风-17', '东风-26', '匕首', '先锋', 'AGM-183A', 'SM-6', 'NMESIS', '海马斯', 'ATACMS',
           'P-8A', 'F-16V', '烈火-4', '布拉莫斯', '玄武', '箭-3', '大卫投石索', '流星', '萨德', '标准-3',
           'Thaad', 'THAAD', 'PAC-3', 'LTAMDS', 'PrSM', 'JASSM', 'LRASM', 'NSM', '卡尔·古斯塔夫'}
INST = ['国防部', '海军', '陆军', '空军', '雷神', '洛马', '洛克希德', '诺格', '波音', 'CSIS', 'IISS', 'ISW',
        '战略与国际', '国际战略研究所', '国会', 'DARPA', 'MDA', '导弹防御局', '工业', '研究所', '集团',
        '北方工业', '航天科工', '航天科技', 'Roketsan', 'MBDA', 'IAI', '拉斐尔', 'Ursa', 'Avio', '中国湖',
        '兰德', '布鲁金斯', '斯德哥尔摩', 'SIPRI', '中央社', '路透', '五角大楼', '北约', '联合国']
BAN = [('——', '破折号'), ('—', '破折号'), ('–', '连接号'), ('**', '加粗'), ('本文', '本文'),
       ('综上所述', '综上'), ('值得关注', '值得关注'), ('未来可期', '未来可期'),
       ('据悉', '据悉'), ('http', 'URL'), ('参考文献', '参考文献')]
bad = 0
rows = []
for d in sorted(drafts, key=lambda x: x['seq']):
    body = d['body']
    n = len(re.sub(r'\s', '', body))
    hits_models = sorted({m for m in MODELS if m and m in body})
    desig = set(re.findall(r'\b[A-Z]{1,5}[-\s]?\d{1,4}[A-Za-z]?\b', body))
    desig |= set(re.findall(r'\b[A-Z]{3,8}\b', body))
    desig = {x for x in desig if not re.fullmatch(r'(IEEE|AIP|DOI|URL|PDF|USA|NATO|HGV|DECM|EKV|GBI|GMD|MFOM)', x)}
    hits_inst = sorted({i for i in INST if i in body})
    nums = re.findall(r'\d+(?:\.\d+)?\s*(?:公里|千米|马赫|枚|亿美元|万美元|吨|年|发|架|艘|套|%|倍)?', body)
    finds = [label for pat, label in BAN if pat in body]
    # 否定对照
    if re.search(r'不是[^。；]{1,30}而是', body) or re.search(r'并非[^。；]{1,30}而是', body):
        finds.append('否定对照')
    paras = [p for p in body.split('\n') if p.strip()]
    hits_models = sorted(set(hits_models) | desig)
    ok = n >= 1500 and len(hits_models) >= 2 and hits_inst and nums and not finds
    if not ok:
        bad += 1
    rows.append((d['seq'], d['cat'], d['title'], n, len(paras), len(hits_models), hits_models[:4],
                 hits_inst[:2], len(nums), finds))
    print('%02d %-5s %-26s %4d字 %d段 型号%d(%s) 机构%s 数字%d %s' % (
        d['seq'], d['cat'], d['title'], n, len(paras), len(hits_models), '/'.join(hits_models[:4]),
        '/'.join(hits_inst[:2]) or '无', len(nums), ('问题:' + ','.join(finds)) if finds else ''))
print('---')
print('总计 %d 篇，合格 %d 篇，字数合计 %d，最短 %d，最长 %d' % (
    len(rows), len(rows) - bad, sum(r[3] for r in rows), min(r[3] for r in rows), max(r[3] for r in rows)))
