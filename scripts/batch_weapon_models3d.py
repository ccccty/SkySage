"""把多批次武器三维模型包并入型号建模栏目（解包 → 去重 → 压缩 → 写 plan → 入库）。

用法：
  python scripts/batch_weapon_models3d.py extract  --zip A.zip --zip B.zip --zip C.zip
  python scripts/batch_weapon_models3d.py plan     --csv 署名清单_ATTRIBUTION_批次3.csv
  python scripts/batch_weapon_models3d.py optimize [--only new]
  python scripts/batch_weapon_models3d.py import

设计要点：
- 批次包彼此是累积关系（批次3 覆盖批次1/2 的全部型号），按「国别_兵种_型号」slug 归并，
  同一个 slug 只保留面数最高的一份，避免重复入库。
- 已入库型号（按名称/别名/代号 token 命中 DB）只挂模型（target_id），不新建型号条目。
- 输出 opt/<slug>.glb，供 /api/v1/weapons/<id>/model 读取。
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

MODEL_ROOT = ROOT / 'data' / 'weapon-models'
RAW_DIR = MODEL_ROOT / '_batch'
OPT_DIR = MODEL_ROOT / 'opt'
PLAN_PATH = MODEL_ROOT / 'plan.json'
REPORT_PATH = MODEL_ROOT / 'batch-report.json'

DEFAULT_NODE = r'C:\Users\50357\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe'
DEFAULT_PNPM = r'C:\Users\50357\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\pnpm\bin\pnpm.mjs'

# 国别 → slug 前缀
CC = {'中国': 'cn', '美国': 'us', '俄罗斯': 'ru', '德国': 'de', '法国': 'fr', '英国': 'uk',
      '以色列': 'il', '日本': 'jp', '韩国': 'kr', '乌克兰': 'ua', '印度': 'in',
      '土耳其': 'tr', '意大利': 'it', '波兰': 'pl', '澳大利亚': 'au', '瑞典': 'se'}

# 中文类型 → (型号库类别, slug 兵种码)
TYPES = {
    '坦克': ('主战坦克', 'tank'), '主战坦克': ('主战坦克', 'tank'),
    '轻型坦克': ('轻型坦克', 'tank'), '坦克歼击车': ('坦克歼击车', 'td'),
    '步兵战车': ('步兵战车', 'ifv'), '装甲输送车': ('装甲输送车', 'apc'),
    '自行榴弹炮': ('自行榴弹炮', 'sph'), '自行火炮': ('自行火炮', 'sph'),
    '自行高射炮': ('自行高射炮', 'spaag'), '多管火箭炮': ('多管火箭炮', 'mlrs'),
    '火箭弹': ('多管火箭炮', 'mlrs'),
    '防空导弹': ('防空导弹', 'sam'), '反坦克导弹': ('反坦克导弹', 'atgm'),
    '反舰导弹': ('反舰导弹', 'asm'), '反辐射导弹': ('反辐射导弹', 'arm'),
    '巡航导弹': ('巡航导弹', 'cruise'), '弹道导弹': ('弹道导弹', 'ballistic'),
    '空空导弹': ('空空导弹', 'aam'), '空地导弹': ('空地导弹', 'agm'),
    '拦截弹': ('拦截弹', 'abm'),
    '飞机': ('战斗机', 'air'), '战斗机': ('战斗机', 'air'), '制空战斗机': ('战斗机', 'air'),
    '攻击机': ('攻击机', 'air'), '轰炸机': ('轰炸机', 'air'),
    '战略轰炸机': ('战略轰炸机', 'air'), '运输机': ('运输机', 'air'),
    '战略运输机': ('运输机', 'air'), '电子战装备': ('电子战装备', 'ewar'),
    '无人机': ('无人机', 'uav'),
    '武装直升机': ('武装直升机', 'heli'), '运输直升机': ('运输直升机', 'heli'),
    '通用直升机': ('直升机', 'heli'), '军用直升机': ('直升机', 'heli'),
    '直升机': ('直升机', 'heli'),
    '导弹驱逐舰': ('驱逐舰', 'ship'), '驱逐舰': ('驱逐舰', 'ship'),
    '导弹巡洋舰': ('导弹巡洋舰', 'ship'), '护卫舰': ('护卫舰', 'ship'),
    '航空母舰': ('航空母舰', 'ship'), '核动力航空母舰': ('航空母舰', 'ship'),
    '战列舰': ('战列舰', 'ship'),
    '常规潜艇': ('常规潜艇', 'sub'), '核潜艇': ('核潜艇', 'sub'),
    '攻击核潜艇': ('攻击核潜艇', 'sub'),
}

BUILTIN_PREFIX = ('irondome', 'mim104', 'bgm109', 'fgm148', 'agm84', 'aim120')


def norm(value):
    return re.sub(r'[^0-9a-z]+', '', str(value or '').lower())


def token_of(model):
    token = norm(model)
    for prefix in BUILTIN_PREFIX:
        if token.startswith(prefix) and len(token) > len(prefix) + 2:
            return token[len(prefix):]
    return token


def slug_for(row):
    country = CC.get(row['国别'], 'xx')
    _, code = TYPES.get(row['类型'], ('其他', 'eq'))
    return '%s_%s_%s' % (country, code, norm(row['型号']) or 'x')


def faces_of(row):
    try:
        return int(float(row.get('面数') or 0))
    except (TypeError, ValueError):
        return 0


def load_plan():
    if PLAN_PATH.exists():
        return json.loads(PLAN_PATH.read_text('utf-8'))
    return []


def save_plan(plan):
    PLAN_PATH.write_text(json.dumps(plan, ensure_ascii=False, indent=1), 'utf-8')


def db_index():
    """名称/别名/型号代号 → 库内型号行。"""
    import sqlite3 as _s
    db = _s.connect(ROOT / 'runtime' / 'platform.sqlite3')
    db.row_factory = _s.Row
    index = {}
    for row in db.execute('SELECT id, name, alias, category, country, model_key FROM weapon_models'):
        for value in (row['name'], row['alias']):
            key = norm(value)
            if key:
                index.setdefault(key, dict(row))
        if row['model_key']:
            index.setdefault(norm(str(row['model_key']).split('_')[-1]), dict(row))
    db.close()
    return index


def extract(zips):
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    added = skipped = 0
    for zip_path in zips:
        tag = Path(zip_path).stem.replace('武器三维模型_', '') or 'batch'
        with zipfile.ZipFile(zip_path) as archive:
            for entry in archive.infolist():
                if entry.is_dir():
                    continue
                name = Path(entry.filename).name
                if name.lower().endswith('.csv'):
                    target = MODEL_ROOT / ('署名清单_ATTRIBUTION_%s.csv' % tag)
                    target.write_bytes(archive.read(entry))
                    continue
                if not name.lower().endswith('.glb'):
                    continue
                target = RAW_DIR / name
                if target.exists() and target.stat().st_size == entry.file_size:
                    skipped += 1
                    continue
                with archive.open(entry) as reader, target.open('wb') as writer:
                    shutil.copyfileobj(reader, writer, 1 << 20)
                added += 1
        print('解包 %s → %s' % (Path(zip_path).name, tag))
    print('新增解包 %d，已存在跳过 %d' % (added, skipped))
    return added


def build_plan(csv_paths, headroom=1.05):
    import csv as _csv
    rows = []
    for csv_path in csv_paths:
        path = Path(csv_path)
        if not path.is_absolute():
            path = MODEL_ROOT / path
        text = path.read_text('utf-8-sig')
        for row in _csv.DictReader(io.StringIO(text)):
            row['__source'] = path.name
            rows.append(row)
    plan = load_plan()
    by_slug = {item['slug']: item for item in plan}
    by_token = {token_of(item['row']['型号']): item for item in plan}
    index = db_index()
    report = {'total': len(rows), 'created': [], 'replaced': [], 'attached': [],
              'skipped': [], 'duplicate_slug': []}
    seen = {}
    for row in rows:
        slug = slug_for(row)
        token = token_of(row['型号'])
        faces = faces_of(row)
        source = RAW_DIR / row['文件名']
        out = OPT_DIR / (slug + '.glb')
        # 同一 slug 多次出现：留面数高的
        if slug in seen:
            prev = seen[slug]
            if faces > faces_of(prev['row']) and source.exists():
                prev.update({'row': row, 'src': str(source), 'out': str(out)})
                report['duplicate_slug'].append({'slug': slug, 'model': row['型号'], 'faces': faces})
            continue
        entry = by_slug.get(slug) or by_token.get(token)
        if entry:
            old = faces_of(entry['row'])
            if source.exists() and faces > old * headroom:
                entry.update({'row': row, 'src': str(source), 'out': str(out)})
                seen[slug] = entry
                report['replaced'].append({'model': row['型号'], 'slug': slug,
                                           'faces': faces, 'old': old})
            else:
                report['skipped'].append({'model': row['型号'], 'slug': slug,
                                          'reason': 'already_planned', 'faces': faces, 'old': old})
            continue
        hit = index.get(token) or index.get(norm(row['型号']))
        item = {'row': row, 'src': str(source), 'out': str(out), 'slug': slug}
        if hit:
            item['target_id'] = hit['id']
            report['attached'].append({'model': row['型号'], 'slug': slug, 'target': hit['name']})
        else:
            report['created'].append({'model': row['型号'], 'type': row['类型'],
                                      'country': row['国别'], 'slug': slug, 'faces': faces})
        plan.append(item)
        by_slug[slug] = item
        by_token[token] = item
        seen[slug] = item
    save_plan(plan)
    summary = {k: (len(v) if isinstance(v, list) else v) for k, v in report.items()}
    summary['plan_total'] = len(plan)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=1), 'utf-8')
    print(json.dumps(summary, ensure_ascii=False))
    return report


def optimize(node, pnpm, only_new=True, force=False):
    plan = load_plan()
    env = dict(os.environ)
    env['PATH'] = str(Path(node).parent) + os.pathsep + env.get('PATH', '')
    todo = []
    for item in plan:
        src, out = Path(item['src']), Path(item['out'])
        if not src.exists():
            continue
        if not force and out.exists() and out.stat().st_size > 1024 and out.stat().st_mtime >= src.stat().st_mtime:
            continue
        todo.append(item)
    print('待压缩 %d 个模型' % len(todo))
    done = failed = 0
    for i, item in enumerate(todo, 1):
        # --instance false：关闭 EXT_mesh_gpu_instancing。实例化后 three.js 的 Box3.setFromObject
        # 取不到实例变换，包围盒失真，查看器会把整机缩成一个点或钻进炮管里。
        command = [node, pnpm, 'dlx', '@gltf-transform/cli', 'optimize', item['src'], item['out'],
                   '--simplify', 'false', '--compress', 'meshopt', '--instance', 'false',
                   '--texture-compress', 'webp', '--texture-size', '2048']
        result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8',
                                errors='replace', env=env)
        out = Path(item['out'])
        ok = out.exists() and out.stat().st_size > 1024
        size = round(out.stat().st_size / 1048576, 2) if ok else 0
        print('%d/%d %s -> %.2f MB rc=%s' % (i, len(todo), item['slug'], size, result.returncode))
        if ok:
            done += 1
        else:
            failed += 1
            print((result.stdout or '')[-600:], (result.stderr or '')[-600:])
    print('压缩完成 %d，失败 %d' % (done, failed))
    return done, failed


def do_import():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        'import_weapon_models3d', str(ROOT / 'scripts' / 'import_weapon_models3d.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.main(['--apply'])


def main(argv=None):
    parser = argparse.ArgumentParser(description='多批次三维模型并入型号建模栏目')
    parser.add_argument('stage', choices=['extract', 'plan', 'optimize', 'import', 'all'])
    parser.add_argument('--zip', action='append', default=[])
    parser.add_argument('--csv', action='append', default=[])
    parser.add_argument('--node', default=os.environ.get('TQ_NODE') or DEFAULT_NODE)
    parser.add_argument('--pnpm', default=os.environ.get('TQ_PNPM') or DEFAULT_PNPM)
    parser.add_argument('--force', action='store_true', help='无视时间戳重压全部模型')
    args = parser.parse_args(argv)
    if args.stage in ('extract', 'all'):
        extract(args.zip)
    if args.stage in ('plan', 'all'):
        build_plan(args.csv or [MODEL_ROOT / '署名清单_ATTRIBUTION_批次3.csv'])
    if args.stage in ('optimize', 'all'):
        optimize(args.node, args.pnpm, force=args.force)
    if args.stage in ('import', 'all'):
        do_import()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
