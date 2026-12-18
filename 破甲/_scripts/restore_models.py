# -*- coding: utf-8 -*-
import sys, os, json, hashlib
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core
RESTORE = [
 ('Khordad 15 防空系统', 'Khordad 15', '防空导弹', 'missile', '伊朗', 2019,
  '伊朗研制的机动式防空导弹系统，配相控阵雷达与多联装发射车，用于要地与机动目标防空。'),
 ('Raad 防空系统', 'Raad (air defense system)', '防空导弹', 'missile', '伊朗', 2010,
  '伊朗研制的履带式防空导弹系统，采用三坐标雷达与垂直发射，用于中低空目标拦截。'),
 ('Freyja 导弹系统', 'Freyja (missile system)', '反舰导弹', 'missile', '挪威', 2023,
  '挪威康斯伯格研制的岸基反舰导弹系统，配 NSM 导弹与机动发射车，用于海岸防御。'),
 ('Tabas 防空系统', 'Tabas (air defense system)', '防空导弹', 'missile', '伊朗', 2014,
  '伊朗研制的机动式防空系统，用于拦截低空目标，可配多型本土雷达与导弹。'),
]
now = core.now()
for name, alias, cat, lvl, country, year, summary in RESTORE:
    mid = 'wm_' + hashlib.md5(name.encode('utf-8')).hexdigest()[:12]
    core.execute(
        'INSERT OR REPLACE INTO weapon_models (id, name, alias, category, country, docs_count, parts_count, meta, created_at, category_level, source_level, source_url, service_year, origin, summary) '
        'VALUES (?,?,?,?,?,0,0,?,?,?,?,?,?,?,?)',
        (mid, name, alias, cat, country, core.dump({'source': 'restore', 'note': '治理误删后恢复'}),
         now, lvl, 'medium', 'https://en.wikipedia.org/wiki/' + alias.replace(' ', '_'),
         year, country, summary))
    print('restored', name)
print('total', core.one('SELECT COUNT(*) n FROM weapon_models')['n'])
for r in core.rows('SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC'):
    print('  ', r['category_level'], r['n'])