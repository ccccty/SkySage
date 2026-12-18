# -*- coding: utf-8 -*-
import sys, os, json, hashlib, re
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core

CORE = [
 ('F-35A 闪电II', 'F-35A Lightning II', '战斗机', 'aircraft', '美国', 2016,
  '美国洛克希德·马丁研制的单座单发隐身多用途战斗机，A 型为常规起降空军型，配 F135 涡扇发动机与 AN/APG-81 有源相控阵雷达。',
  'https://en.wikipedia.org/wiki/Lockheed_Martin_F-35_Lightning_II', 'high'),
 ('M1A2 SEPv3 艾布拉姆斯', 'M1A2 SEPv3 Abrams', '主战坦克', 'tank', '美国', 2020,
  '美国通用动力地面系统研制的主战坦克最新批次，配 120mm M256 滑膛炮、车际信息系统与增强型装甲组件。',
  'https://en.wikipedia.org/wiki/M1_Abrams', 'high'),
 ('阿利·伯克级 Flight III', 'Arleigh Burke-class Flight III', '驱逐舰', 'ship', '美国', 2023,
  '美国海军主力防空驱逐舰最新批次，装备 SPY-6 有源相控阵雷达与 96 单元 MK-41 垂直发射系统。',
  'https://en.wikipedia.org/wiki/Arleigh_Burke-class_destroyer', 'high'),
 ('T-90M 突破', 'T-90M Proryv', '主战坦克', 'tank', '俄罗斯', 2020,
  '俄罗斯乌拉尔车辆厂研制的改进型主战坦克，配 125mm 2A46M-5 滑膛炮、Relikt 反应装甲与遥控武器站。',
  'https://en.wikipedia.org/wiki/T-90', 'high'),
 ('B-21 突袭者', 'B-21 Raider', '轰炸机', 'aircraft', '美国', 2023,
  '美国诺斯罗普·格鲁曼研制的隐身战略轰炸机，飞翼布局，用于替换 B-1B 与 B-2A 机队。',
  'https://en.wikipedia.org/wiki/Northrop_Grumman_B-21_Raider', 'high'),
 ('福特级核动力航母', 'Gerald R. Ford-class aircraft carrier', '航空母舰', 'ship', '美国', 2017,
  '美国海军新一代核动力航母，配电磁弹射与先进拦阻装置，首舰杰拉尔德·R·福特号 2017 年服役。',
  'https://en.wikipedia.org/wiki/Gerald_R._Ford-class_aircraft_carrier', 'high'),
]
now = core.now()
added = 0
with core.connect() as conn:
    for name, alias, cat, lvl, country, year, summary, url, src in CORE:
        mid = 'wm_' + hashlib.md5(name.encode('utf-8')).hexdigest()[:12]
        cur = conn.execute(
            'INSERT OR IGNORE INTO weapon_models (id, name, alias, category, country, docs_count, parts_count, meta, created_at, category_level, source_level, source_url, service_year, origin, summary) '
            'VALUES (?,?,?,?,?,0,0,?,?,?,?,?,?,?,?)',
            (mid, name, alias, cat, country, core.dump({'source': 'manual-core'}), now, lvl, src, url, year, country, summary))
        added += cur.rowcount
print('core added', added)

# 清理概念条目（非具体型号）
BAD = ['operations during', 'Design and capability', 'Assembly ship', 'Air superiority fighter',
       'Anti-tank helicopter', 'Fleet carrier', 'Carrier aircraft used', 'Armed flight deck',
       'Advanced Arresting Gear', 'Electromagnetic Aircraft Launch', 'AEG helicopter',
       'Advanced Medium STOL Transport', 'Armoured Multirole Carrier', 'Armoured flight deck']
removed = 0
for b in BAD:
    rows = core.rows('SELECT id FROM weapon_models WHERE name = ? AND source_level = \"medium\"', (b,))
    for r in rows:
        core.execute('DELETE FROM weapon_models WHERE id=?', (r['id'],))
        removed += 1
print('removed concept rows', removed)
print('total', core.one('SELECT COUNT(*) n FROM weapon_models')['n'])
for r in core.rows('SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC'):
    print('  ', r['category_level'], r['n'])