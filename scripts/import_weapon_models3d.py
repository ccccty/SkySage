"""把外部三维模型（Sketchfab 清单）挂到武器型号库。

用法：
  python scripts/import_weapon_models3d.py            # 只打印计划
  python scripts/import_weapon_models3d.py --apply    # 写库：命中同名/别名则挂模型，否则新建型号条目

模型文件由 data/weapon-models/opt/<slug>.glb 提供，平台按 /api/v1/weapons/<id>/model 读取；
作者、许可、来源链接写入 meta.model3d，型号详情页展示署名。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend import core  # noqa: E402

MODEL_ROOT = ROOT / 'data' / 'weapon-models'
TYPE_MAP = {'坦克': '主战坦克', '火箭弹': '多管火箭炮', '无人机': '无人机', '飞机': '战斗机',
            '主战坦克': '主战坦克', '轻型坦克': '轻型坦克', '坦克歼击车': '坦克歼击车',
            '步兵战车': '步兵战车', '装甲输送车': '装甲输送车',
            '自行榴弹炮': '自行榴弹炮', '自行火炮': '自行火炮', '自行高射炮': '自行高射炮',
            '多管火箭炮': '多管火箭炮',
            '防空导弹': '防空导弹', '反坦克导弹': '反坦克导弹', '反舰导弹': '反舰导弹',
            '反辐射导弹': '反辐射导弹', '巡航导弹': '巡航导弹', '弹道导弹': '弹道导弹',
            '空空导弹': '空空导弹', '空地导弹': '空地导弹', '拦截弹': '拦截弹',
            '战斗机': '战斗机', '制空战斗机': '战斗机', '攻击机': '攻击机', '轰炸机': '轰炸机',
            '战略轰炸机': '战略轰炸机', '运输机': '运输机', '战略运输机': '运输机',
            '电子战装备': '电子战装备',
            '武装直升机': '武装直升机', '运输直升机': '运输直升机',
            '通用直升机': '直升机', '军用直升机': '直升机', '直升机': '直升机',
            '导弹驱逐舰': '驱逐舰', '驱逐舰': '驱逐舰', '导弹巡洋舰': '导弹巡洋舰',
            '护卫舰': '护卫舰', '航空母舰': '航空母舰', '核动力航空母舰': '航空母舰',
            '战列舰': '战列舰',
            '常规潜艇': '常规潜艇', '核潜艇': '核潜艇', '攻击核潜艇': '攻击核潜艇'}
SPECIAL = {'A-10C': '攻击机', 'Panavia-Tornado': '攻击机', 'nEUROn': '无人机', 'Tamir': '拦截弹',
           'Iron-Dome-Tamir': '拦截弹'}


def normalise(value):
    return re.sub(r'[^0-9a-z\u4e00-\u9fff]+', '', str(value or '').lower())


def plan_rows():
    plan = json.loads((MODEL_ROOT / 'plan.json').read_text('utf-8'))
    rows = []
    for item in plan:
        meta = item['row']
        slug = item['slug']
        rows.append({
            'slug': slug, 'file': slug + '.glb', 'model': meta['型号'], 'country': meta['国别'],
            'type': meta['类型'], 'title': meta['Sketchfab标题'], 'author': meta['作者'],
            'license': meta['许可'], 'faces': meta['面数'], 'source_url': meta['来源链接'],
            'uid': meta['UID'], 'downloaded_at': meta['下载时间'],
            'category': SPECIAL.get(meta['型号'], TYPE_MAP.get(meta['类型'], '其他')),
            'target_id': item.get('target_id'),
        })
    return rows


def existing_index():
    index = {}
    for row in core.rows('SELECT id, name, alias, country, category FROM weapon_models'):
        for value in (row['name'], row['alias']):
            key = normalise(value)
            if key:
                index.setdefault(key, row)
    return index


def write_model(row, item, apply):
    info = {'file': item['file'], 'author': item['author'], 'license': item['license'],
            'source_url': item['source_url'], 'title': item['title'], 'faces': item['faces'],
            'country': item['country'], 'type': item['type'], 'uid': item['uid'],
            'downloaded_at': item['downloaded_at']}
    if row:
        meta = core.decode(row, ('meta',))['meta'] if 'meta' in row.keys() else {}
        meta = meta or {}
        meta['model3d'] = info
        meta.setdefault('generated_by', 'model3d_import')
        if apply:
            core.execute('UPDATE weapon_models SET model_key=?, meta=? WHERE id=?',
                         (item['slug'], core.dump(meta), row['id']))
        return row['id'], row['name'], 'attached'
    summary = '%s%s %s；三维模型来自 Sketchfab，作者 %s，许可 %s。' % (
        item['country'], item['category'], item['model'], item['author'], item['license'])
    name = '%s %s' % (item['model'], item['category'])
    meta = {'model3d': info, 'generated_by': 'model3d_import',
            'attribution': {'author': item['author'], 'license': item['license'],
                            'url': item['source_url'], 'title': item['title']}}
    ident = core.uid('wm')
    if apply:
        core.execute(
            'INSERT INTO weapon_models (id,name,alias,category,country,docs_count,parts_count,meta,'
            'created_at,params,category_level,source_level,source_url,service_year,origin,summary,model_key) '
            "VALUES (?,?,?,?,?,0,0,?,?,NULL,'other','low',?,NULL,?,?,?)",
            (ident, name, item['model'], item['category'], item['country'], core.dump(meta),
             core.now(), item['source_url'], item['country'], summary, item['slug']))
    return ident, name, 'created'


def main(argv=None):
    parser = argparse.ArgumentParser(description='导入三维模型并挂到武器型号库')
    parser.add_argument('--apply', action='store_true', help='写库（默认只打印计划）')
    args = parser.parse_args(argv)
    items = plan_rows()
    index = existing_index()
    missing_files = [item['file'] for item in items
                     if not (MODEL_ROOT / 'opt' / item['file']).exists()]
    stats = {'created': 0, 'attached': 0}
    output = []
    by_id = {row['id']: row for row in core.rows('SELECT id, name, alias FROM weapon_models')}
    key_index = {row['model_key']: row for row in core.rows(
        "SELECT id, name, alias, model_key FROM weapon_models WHERE COALESCE(model_key,'')<>''")}
    for item in items:
        key = normalise(item['model'])
        row = (by_id.get(item.get('target_id')) or key_index.get(item['slug'])
               or index.get(key))
        ident, name, action = write_model(row, item, args.apply)
        stats['created' if action == 'created' else 'attached'] += 1
        output.append({'action': action, 'id': ident, 'name': name, 'file': item['file']})
    print(json.dumps({'total': len(items), **stats, 'missing_files': len(missing_files),
                      'items': output}, ensure_ascii=False, indent=1)[:6000])
    if not args.apply:
        print('（未写库；加 --apply 生效）')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
