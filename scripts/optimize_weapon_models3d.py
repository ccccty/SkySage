"""把 Sketchfab 三维模型包解压、压缩并生成入库计划（data/weapon-models/plan.json）。

用法：
  python scripts/optimize_weapon_models3d.py --zip "D:\path\武器三维模型.zip"
  python scripts/optimize_weapon_models3d.py --zip ... --skip-existing

流程：解压到 data/weapon-models/_src，按「国别_类型_型号」生成 slug，
用 gltf-transform 做保形压缩（meshopt + WebP 贴图，--simplify false）输出到 opt/<slug>.glb，
再写 plan.json 供 scripts/import_weapon_models3d.py 入库。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CC = {'中国': 'cn', '美国': 'us', '俄罗斯': 'ru', '德国': 'de', '法国': 'fr', '英国': 'uk', '以色列': 'il'}
TY = {'坦克': 'tank', '无人机': 'uav', '火箭弹': 'mlrs', '飞机': 'air'}
DEFAULT_NODE = r'C:\Users\50357\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe'
DEFAULT_PNPM = r'C:\Users\50357\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\pnpm\bin\pnpm.mjs'


def slug(row):
    model = re.sub(r'[^0-9a-z]+', '', str(row['型号']).lower())
    return '%s_%s_%s' % (CC.get(row['国别'], 'xx'), TY.get(row['类型'], 'eq'), model)


def extract(zip_path, root):
    src = root / '_src'
    src.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        for name in archive.namelist():
            target = root / Path(name).name
            if name.lower().endswith('.csv'):
                target = root / 'ATTRIBUTION.csv'
            if target.exists() and target.stat().st_size > 1024:
                continue
            with archive.open(name) as reader, target.open('wb') as writer:
                shutil.copyfileobj(reader, writer)
    return src


def prepare(root, src):
    csv_path = root / 'ATTRIBUTION.csv'
    rows = list(csv.DictReader(csv_path.open(encoding='utf-8-sig')))
    opt = root / 'opt'
    opt.mkdir(exist_ok=True)
    plan = []
    for row in rows:
        name = row['文件名']
        source = root / name
        if source.exists():
            shutil.move(str(source), str(src / name))
        plan.append({'row': row, 'src': str(src / name), 'out': str(opt / (slug(row) + '.glb')),
                     'slug': slug(row)})
    (root / 'plan.json').write_text(json.dumps(plan, ensure_ascii=False, indent=1), 'utf-8')
    return plan


def optimize(plan, node, pnpm, skip_existing):
    env = dict(os.environ)
    env['PATH'] = str(Path(node).parent) + os.pathsep + env.get('PATH', '')
    done = 0
    for index, item in enumerate(plan, 1):
        out = Path(item['out'])
        if skip_existing and out.exists() and out.stat().st_size > 1024:
            src_path = Path(item['src'])
            if out.stat().st_mtime >= src_path.stat().st_mtime:
                continue
        command = [node, pnpm, 'dlx', '@gltf-transform/cli', 'optimize', item['src'], item['out'],
                   '--simplify', 'false', '--compress', 'meshopt',
                   '--texture-compress', 'webp', '--texture-size', '2048']
        result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
        ok = out.exists() and out.stat().st_size > 1024
        size = round(out.stat().st_size / 1048576, 2) if ok else 0
        print('%d/%d %s -> %.2f MB rc=%s' % (index, len(plan), item['slug'], size, result.returncode))
        if ok:
            done += 1
        else:
            print((result.stdout or '')[-800:], (result.stderr or '')[-800:])
    return done


def main(argv=None):
    parser = argparse.ArgumentParser(description='解压并压缩三维模型包')
    parser.add_argument('--zip', required=True)
    parser.add_argument('--root', default=str(ROOT / 'data' / 'weapon-models'))
    parser.add_argument('--node', default=os.environ.get('TQ_NODE') or DEFAULT_NODE)
    parser.add_argument('--pnpm', default=os.environ.get('TQ_PNPM') or DEFAULT_PNPM)
    parser.add_argument('--skip-existing', action='store_true')
    parser.add_argument('--no-optimize', action='store_true')
    args = parser.parse_args(argv)
    root = Path(args.root)
    root.mkdir(parents=True, exist_ok=True)
    src = extract(Path(args.zip), root)
    plan = prepare(root, src)
    print('解压 %d 个文件，计划 %d 个模型' % (len(list(src.glob('*.glb'))), len(plan)))
    if not args.no_optimize:
        print('压缩完成 %d 个' % optimize(plan, args.node, args.pnpm, args.skip_existing))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
