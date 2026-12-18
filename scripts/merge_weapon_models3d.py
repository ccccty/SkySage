"""合并扩展包：新增三维模型，必要时替换同型号的旧模型，并生成压缩与入库计划。

用法：
  python scripts/merge_weapon_models3d.py --zip E:\武器三维模型\武器三维模型_扩展包.zip
  python scripts/merge_weapon_models3d.py --zip ... --apply-plan

默认只打印计划；--apply-plan 会重写 data/weapon-models/plan.json（保留原条目）。
每个新/替换条目在 plan.json 中额外写 target_id（要挂到哪个已有型号）。
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend import core  # noqa: E402

MODEL_ROOT = ROOT / 'data' / 'weapon-models'
CC = {'中国': 'cn', '美国': 'us', '俄罗斯': 'ru', '德国': 'de', '法国': 'fr',
      '英国': 'uk', '以色列': 'il', '日本': 'jp', '韩国': 'kr'}
TYPES = {
    '主战坦克': ('主战坦克', 'tank'), '轻型坦克': ('轻型坦克', 'tank'),
    '步兵战车': ('步兵战车', 'ifv'), '装甲输送车': ('装甲输送车', 'apc'),
    '自行榴弹炮': ('自行榴弹炮', 'sph'), '多管火箭炮': ('多管火箭炮', 'mlrs'),
    '防空导弹': ('防空导弹', 'sam'), '反坦克导弹': ('反坦克导弹', 'atgm'),
    '反舰导弹': ('反舰导弹', 'asm'), '巡航导弹': ('巡航导弹', 'cruise'),
    '弹道导弹': ('弹道导弹', 'ballistic'), '空空导弹': ('空空导弹', 'aam'),
    '战斗机': ('战斗机', 'air'), '攻击机': ('攻击机', 'air'), '轰炸机': ('轰炸机', 'air'),
    '战略轰炸机': ('战略轰炸机', 'air'), '运输机': ('运输机', 'air'),
    '战略运输机': ('运输机', 'air'), '武装直升机': ('武装直升机', 'heli'),
    '运输直升机': ('运输直升机', 'heli'), '通用直升机': ('直升机', 'heli'),
    '军用直升机': ('直升机', 'heli'), '无人机': ('无人机', 'uav'),
    '导弹驱逐舰': ('驱逐舰', 'ship'), '驱逐舰': ('驱逐舰', 'ship'),
    '核动力航空母舰': ('航空母舰', 'ship'),
}
PREFIXES = ('irondome', 'mim104', 'bgm109', 'fgm148', 'agm84', 'aim120')
BUILTIN = {'ab_flight3', 'b21', 'f35a', 'ford_cvn', 'iskander', 'm1a2', 's400_48n6',
           't90m', 'thaad', 'tomahawk'}


def norm(value):
    return re.sub(r'[^0-9a-z]+', '', str(value or '').lower())


def token_of(model):
    token = norm(model)
    for prefix in PREFIXES:
        if token.startswith(prefix) and len(token) > len(prefix) + 2:
            return token[len(prefix):]
    return token


def slug_for(row):
    country = CC.get(row['国别'], 'xx')
    _, code = TYPES.get(row['类型'], ('其他', 'eq'))
    model = re.sub(r'[^0-9a-z]+', '', str(row['型号']).lower())
    return '%s_%s_%s' % (country, code, model)


def category_of(row):
    return TYPES.get(row['类型'], ('其他', 'eq'))[0]


def existing_models():
    index = {}
    for row in core.rows('SELECT id, name, alias, model_key, meta FROM weapon_models'):
        for value in (row['name'], row['alias']):
            key = norm(value)
            if key:
                index.setdefault(key, row)
        if row['model_key']:
            index.setdefault(norm(row['model_key'].split('_')[-1]), row)
    return index


def main(argv=None):
    parser = argparse.ArgumentParser(description='合并三维模型扩展包')
    parser.add_argument('--zip', required=True)
    parser.add_argument('--apply-plan', action='store_true')
    parser.add_argument('--replace-ratio', type=float, default=1.05,
                        help='新模型面数超过旧模型该倍数才替换')
    args = parser.parse_args(argv)
    plan_path = MODEL_ROOT / 'plan.json'
    plan = json.loads(plan_path.read_text('utf-8'))
    by_token = {token_of(item['row']['型号']): item for item in plan}
    index = existing_models()
    key_index = {row['model_key']: row for row in core.rows(
        "SELECT id, name, model_key FROM weapon_models WHERE COALESCE(model_key,'')<>''")}
    with zipfile.ZipFile(args.zip) as archive:
        names = {Path(name).name: name for name in archive.namelist()}
        csv_name = next(name for name in archive.namelist() if name.lower().endswith('.csv'))
        rows = list(csv.DictReader(archive.open(csv_name).read().decode('utf-8-sig').splitlines()))
        ext_dir = MODEL_ROOT / 'ext_src'
        ext_dir.mkdir(exist_ok=True)
        for row in rows:
            name = row['文件名']
            if name in names:
                target = ext_dir / name
                if not target.exists():
                    target.write_bytes(archive.read(names[name]))
    report = {'total': len(rows), 'new': [], 'replaced': [], 'skipped': [], 'attached': []}
    for row in rows:
        token = token_of(row['型号'])
        faces = int(float(row['面数'] or 0))
        slug = slug_for(row)
        source = str(MODEL_ROOT / 'ext_src' / row['文件名'])
        out = str(MODEL_ROOT / 'opt' / (slug + '.glb'))
        entry = by_token.get(token)
        if entry:
            old_faces = int(float(entry['row'].get('面数') or 0))
            if faces > old_faces * args.replace_ratio:
                target = key_index.get(entry['slug'])
                entry.update({'src': source, 'out': out, 'slug': slug, 'row': row})
                if target:
                    entry['target_id'] = target['id']
                report['replaced'].append({'model': row['型号'], 'slug': slug,
                                           'faces': faces, 'old': old_faces})
            else:
                report['skipped'].append({'model': row['型号'], 'reason': 'plan_existing',
                                          'faces': faces, 'old': old_faces})
            continue
        db_row = index.get(token)
        if db_row:
            if db_row['model_key'] in BUILTIN:
                report['skipped'].append({'model': row['型号'], 'reason': 'hand_built',
                                          'key': db_row['model_key']})
                continue
            item = {'row': row, 'src': source, 'out': out, 'slug': slug, 'target_id': db_row['id']}
            plan.append(item)
            by_token[token] = item
            report['attached'].append({'model': row['型号'], 'slug': slug, 'target': db_row['name']})
            continue
        item = {'row': row, 'src': source, 'out': out, 'slug': slug}
        plan.append(item)
        by_token[token] = item
        report['new'].append({'model': row['型号'], 'type': row['类型'], 'country': row['国别'],
                              'slug': slug, 'faces': faces})
    (MODEL_ROOT / 'merge-report.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=1), 'utf-8')
    if args.apply_plan:
        plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=1), 'utf-8')
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in report.items()},
                     ensure_ascii=False))
    print(json.dumps({'new': report['new'], 'replaced': report['replaced'],
                      'attached': report['attached'], 'skipped': report['skipped'][:10]},
                     ensure_ascii=False, indent=1)[:7000])
    if not args.apply_plan:
        print('（未写 plan.json；加 --apply-plan 生效）')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
