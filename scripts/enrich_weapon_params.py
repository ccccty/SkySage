"""给带三维模型的型号补齐公开技术参数（维基百科信息框），写入 weapon_params。

用法：
  python scripts/enrich_weapon_params.py --dry-run            # 只打印抓取与解析结果
  python scripts/enrich_weapon_params.py --apply              # 写库
  python scripts/enrich_weapon_params.py --apply --only cn_tank_ztz99a,us_air_f22a

规则：只写维基信息框里明确给出的字段；值保留原文单位；每条写 source_doc=页面 URL、
confidence=0.85、meta.source=wikipedia。已有同名参数的型号跳过，不覆盖人工数据。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend import core  # noqa: E402

UA = {'User-Agent': 'TianqiongWeaponParams/1.0 (local research; contact: local)'}
CACHE = ROOT / 'runtime' / 'wiki_cache'
CACHE.mkdir(parents=True, exist_ok=True)
MIN_INTERVAL = 1.5
_last_request = [0.0]

# slug -> 英文维基条目；未列出的按型号名搜索
PAGES = {
    'cn_tank_ztz99a': 'Type 99 tank',
    'cn_tank_ztq15': 'Type 15 tank',
    'cn_mlrs_phl03': 'PHL-03',
    'cn_air_j20': 'Chengdu J-20',
    'cn_air_j16': 'Shenyang J-16',
    'cn_air_j10c': 'Chengdu J-10',
    'cn_uav_gj11': 'Hongdu GJ-11',
    'us_tank_m1a2sepv2': 'M1 Abrams',
    'us_tank_m1a1': 'M1 Abrams',
    'us_mlrs_m270mlrs': 'M270 Multiple Launch Rocket System',
    'us_mlrs_m142himars': 'M142 HIMARS',
    'us_air_f22a': 'Lockheed Martin F-22 Raptor',
    'us_air_a10c': 'Fairchild Republic A-10 Thunderbolt II',
    'us_air_f35a': 'Lockheed Martin F-35 Lightning II',
    'us_uav_mq9': 'General Atomics MQ-9 Reaper',
    'us_uav_rq4': 'Northrop Grumman RQ-4 Global Hawk',
    'ru_tank_t14': 'T-14 Armata',
    'ru_tank_t72b3': 'T-72',
    'ru_tank_t90a': 'T-90',
    'ru_mlrs_bm21grad': 'BM-21 Grad',
    'ru_mlrs_bm30smerch': 'BM-30 Smerch',
    'ru_mlrs_tos1a': 'TOS-1',
    'ru_air_mig29': 'Mikoyan MiG-29',
    'ru_air_su35s': 'Sukhoi Su-35',
    'ru_air_su57': 'Sukhoi Su-57',
    'ru_uav_orlan10': 'Orlan-10',
    'ru_uav_lancet3': 'ZALA Lancet',
    'de_tank_leopard2a6': 'Leopard 2',
    'de_tank_leopard2a7': 'Leopard 2',
    'de_air_eurofightertyphoon': 'Eurofighter Typhoon',
    'de_air_panaviatornado': 'Panavia Tornado',
    'fr_tank_amx56leclerc': 'AMX Leclerc',
    'fr_mlrs_lru': 'M270 Multiple Launch Rocket System',
    'fr_air_rafale': 'Dassault Rafale',
    'fr_air_mirage2000': 'Dassault Mirage 2000',
    'fr_uav_neuron': 'Dassault nEUROn',
    'uk_tank_challenger2': 'Challenger 2',
    'uk_air_f35b': 'Lockheed Martin F-35 Lightning II',
    'il_tank_merkavamk4': 'Merkava',
    'il_mlrs_tamir': 'Tamir (missile)',
    'il_air_f15i': 'Boeing F-15E Strike Eagle',
    'il_uav_herontp': 'IAI Eitan',
    'ab_flight3': 'Arleigh Burke-class destroyer',
    'b21': 'Northrop Grumman B-21 Raider',
    'f35a': 'Lockheed Martin F-35 Lightning II',
    'us_air_f35a': 'Lockheed Martin F-35 Lightning II',
    'ford_cvn': 'Gerald R. Ford-class aircraft carrier',
    'iskander': '9K720 Iskander',
    'm1a2': 'M1 Abrams',
    's400_48n6': 'S-400 missile system',
    't90m': 'T-90',
    'thaad': 'Terminal High Altitude Area Defense',
    'tomahawk': 'Tomahawk (missile)',
    'cn_ifv_zbd04a': 'ZBD-04',
    'cn_sph_plz05': 'PLZ-05',
    'cn_air_jh7a': 'Xian JH-7',
    'cn_air_h6k': 'Xian H-6',
    'cn_air_y20': "Xi'an Y-20",
    'cn_sam_hq9': 'HQ-9',
    'us_apc_m113': 'M113 armored personnel carrier',
    'us_sph_m109a6': 'M109 howitzer',
    'us_air_c130h': 'Lockheed C-130 Hercules',
    'us_air_c17': 'Boeing C-17 Globemaster III',
    'us_heli_ah64d': 'Boeing AH-64 Apache',
    'us_heli_uh60': 'Sikorsky UH-60 Black Hawk',
    'us_asm_agm84harpoon': 'Harpoon (missile)',
    'us_ship_arleighburke': 'Arleigh Burke-class destroyer',
    'us_ship_nimitz': 'Nimitz-class aircraft carrier',
    'us_ifv_m2bradley': 'M2 Bradley',
    'us_sam_mim104patriot': 'MIM-104 Patriot',
    'us_atgm_fgm148javelin': 'FGM-148 Javelin',
    'us_aam_aim120': 'AIM-120 AMRAAM',
    'ru_ifv_bmp3': 'BMP-3',
    'ru_apc_btr82a': 'BTR-82',
    'ru_sph_2s19msta': '2S19 Msta',
    'ru_air_tu95ms': 'Tupolev Tu-95',
    'ru_air_tu160': 'Tupolev Tu-160',
    'ru_air_il76': 'Ilyushin Il-76',
    'ru_heli_ka52': 'Kamov Ka-52',
    'ru_heli_mi24': 'Mil Mi-24',
    'ru_heli_mi28': 'Mil Mi-28',
    'ru_heli_mi8': 'Mil Mi-8',
    'ru_cruise_kalibr': '3M-54 Kalibr',
    'ru_air_su25': 'Sukhoi Su-25',
    'de_ifv_puma': 'Puma (IFV)',
    'de_sph_pzh2000': 'Panzerhaubitze 2000',
    'de_heli_eurocoptertiger': 'Eurocopter Tiger',
    'de_heli_nh90': 'NHIndustries NH90',
    'fr_sph_caesar': 'CAESAR self-propelled howitzer',
    'fr_ship_charlesdegaulle': 'French aircraft carrier Charles de Gaulle',
    'fr_ifv_vbci': 'VBCI',
    'uk_ifv_warrior': 'Warrior tracked armoured vehicle',
    'uk_ship_type45': 'Type 45 destroyer',
    'uk_cruise_stormshadow': 'Storm Shadow',
    'il_atgm_spike': 'Spike (missile)',
    'jp_air_f2': 'Mitsubishi F-2',
    'jp_air_f15j': 'Mitsubishi F-15J',
    'jp_ship_atago': 'Atago-class destroyer',
    'jp_tank_type10': 'Type 10',
    'jp_heli_oh1': 'Kawasaki OH-1',
    'kr_tank_k2': 'K2 Black Panther',
    'kr_sph_k9': 'K9 Thunder',
    'kr_air_kf21': 'KAI KF-21 Boramae',
    'kr_air_fa50': 'KAI T-50 Golden Eagle',
    'kr_ship_kdxiii': 'Sejong the Great-class destroyer',
}

LABELS = {
    'name': '名称', 'type': '类型', 'origin': '研制国', 'national_origin': '研制国',
    'manufacturer': '制造商', 'designer': '设计单位', 'unit_cost': '单价',
    'production_date': '生产时间', 'service': '服役时间', 'number': '产量', 'used_by': '使用方',
    'weight': '重量', 'length': '长度', 'width': '宽度', 'height': '高度', 'crew': '乘员',
    'armour': '装甲', 'armor': '装甲', 'primary_armament': '主武器', 'secondary_armament': '副武器',
    'engine': '发动机', 'engine_power': '发动机功率', 'pw_ratio': '功重比', 'suspension': '悬挂',
    'vehicle_range': '最大行程', 'operational_range': '最大射程', 'speed': '最大速度',
    'caliber': '口径', 'barrel_length': '身管长度', 'rate_of_fire': '射速',
    'effective_range': '有效射程', 'max_range': '最大射程', 'wingspan': '翼展',
    'wing_area': '机翼面积', 'empty_weight': '空重', 'loaded_weight': '满载重量',
    'max_takeoff_weight': '最大起飞重量', 'powerplant': '动力装置', 'thrust': '推力',
    'max_speed': '最大速度', 'cruise_speed': '巡航速度', 'combat_radius': '作战半径',
    'range': '航程', 'ferry_range': '转场航程', 'ceiling': '实用升限',
    'rate_of_climb': '爬升率', 'guns': '机炮', 'hardpoints': '外挂点', 'missiles': '导弹',
    'bombs': '炸弹', 'avionics': '航电', 'guidance': '制导', 'warhead': '战斗部',
    'diameter': '弹径', 'launch_platform': '发射平台', 'fuel_capacity': '燃油',
    'introduction': '服役时间', 'first_flight': '首飞', 'produced': '生产时间',
    'aircraft_type': '类型', 'more_users': '其他用户',
    'number_built': '产量', 'primary_user': '主要用户', 'status': '状态',
    'engines': '发动机', 'engine': '发动机', 'thrust': '推力', 'afterburner': '加力推力',
    'displacement': '排水量', 'beam': '舷宽', 'draught': '吃水', 'draft': '吃水',
    'complement': '编制人数', 'armament': '武器系统', 'rockets': '火箭弹',
    'capacity': '载员/载重', 'ceiling': '实用升限', 'rate_of_climb': '爬升率',
    'combat_range': '作战半径', 'max_speed_mph': '最大速度', 'max_speed_km/h': '最大速度',
    'thrust/weight': '推重比', 'thrust_to_weight': '推重比',
    'service_ceiling': '实用升限', 'gross_weight': '满载重量', 'thrust_weight': '推重比',
}

SKIP_KEYS = {'name', 'image', 'caption', 'alt', 'is_vehicle', 'refs'}


def fetch_wikitext(title, lang='en'):
    safe = re.sub(r'[^0-9A-Za-z._-]+', '_', title)[:120]
    cache_file = CACHE / ('%s_%s.json' % (lang, safe))
    if cache_file.exists():
        try:
            return json.loads(cache_file.read_text('utf-8')).get('wikitext', '')
        except (OSError, ValueError):
            pass
    url = ('https://%s.wikipedia.org/w/api.php?action=parse&page=%s&prop=wikitext&format=json&redirects=1'
           % (lang, urllib.parse.quote(title)))
    delay = [0, 12, 30, 60]
    for attempt, wait in enumerate(delay):
        if wait:
            time.sleep(wait)
        gap = time.time() - _last_request[0]
        if gap < MIN_INTERVAL:
            time.sleep(MIN_INTERVAL - gap)
        _last_request[0] = time.time()
        request = urllib.request.Request(url, headers=UA)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                data = json.load(response)
            text = data.get('parse', {}).get('wikitext', {}).get('*', '')
            cache_file.write_text(json.dumps({'title': title, 'wikitext': text}, ensure_ascii=False), 'utf-8')
            return text
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt + 1 < len(delay):
                continue
            raise


def infobox_body(text):
    match = re.search(r'\{\{\s*infobox', text, re.I)
    start = match.start() if match else -1
    if start < 0:
        return ''
    depth = 0
    for index in range(start, len(text) - 1):
        pair = text[index:index + 2]
        if pair == '{{':
            depth += 1
        elif pair == '}}':
            depth -= 1
            if depth == 0:
                return text[start:index + 2]
    return text[start:]


def norm_key(raw):
    return re.sub(r'[_\s]+', '_', str(raw).strip().lower())


def parse_params(body):
    params = {}
    current = None
    for line in body.splitlines()[1:]:
        match = re.match(r'^\s*\|\s*([^=|]+?)\s*=\s*(.*)$', line)
        if match:
            current = match.group(1).strip().lower()
            params[current] = match.group(2).strip()
        elif current and line.strip() and not line.strip().startswith('}}'):
            params[current] += ' ' + line.strip()
    return params


def clean(value):
    text = re.sub(r'<ref[^>]*>.*?</ref>', '', value, flags=re.S)
    text = re.sub(r'<ref[^>]*/>', '', text)
    text = re.sub(r'<!--.*?-->', '', text, flags=re.S)
    text = re.sub(r'\{\{\s*(?:convert|cvt)\s*\|\s*([\d.,]+)\s*\|\s*([a-zA-Z/°%]+)[^}]*\}\}', r'\1 \2', text, flags=re.I)
    text = re.sub(r'\{\{\s*(?:ubl|plainlist|unbulleted list|nowrap|nobr)\s*\|([^}]*)\}\}', lambda m: '；'.join(
        part.strip() for part in m.group(1).split('|') if part.strip()), text, flags=re.I)
    for _ in range(3):
        text = re.sub(r'\{\{[^{}]*\}\}', '', text)
    text = re.sub(r'\[\[([^|\]]+)\|([^\]]+)\]\]', r'\2', text)
    text = re.sub(r'\[\[([^\]]+)\]\]', r'\1', text)
    text = re.sub(r'<br\s*/?>', '；', text, flags=re.I)
    text = re.sub(r'<[^>]+>', '', text)
    text = text.replace("'''", '').replace("''", '')
    text = re.sub(r'^[\*#:;]+\s*', '', text)
    text = re.sub(r'(?m)^\s*\*+\s*', '', text)
    text = text.replace('**', '；').replace(' *', '；')
    text = re.sub(r'(；\s*)+', '；', text).strip('； ')
    text = re.sub(r'\s+', ' ', text).strip(' ;，,')
    return text[:400]


def specs_body(text):
    """飞机条目常把性能放在 {{Aircraft specs}} 模板里。"""
    for name in ('{{Aircraft specs', '{{Aircraft specifications', '{{Specifications'):
        start = text.find(name)
        if start < 0:
            continue
        depth = 0
        for index in range(start, len(text) - 1):
            pair = text[index:index + 2]
            if pair == '{{':
                depth += 1
            elif pair == '}}':
                depth -= 1
                if depth == 0:
                    return text[start:index + 2]
    return ''


UNITS = {'m': 'm', 'ft': 'ft', 'kg': 'kg', 'lb': 'lb', 'km': 'km', 'mi': 'mi', 'nmi': 'nmi',
         'kn': 'kn', 'knots': 'kn', 'mph': 'mph', 'kph': 'km/h', 'mach': 'Mach',
         'sqm': 'm²', 'sqft': 'ft²', 'hp': 'hp', 'kw': 'kW', 'mm': 'mm', 'cm': 'cm', 'in': 'in',
         'rounds': '发'}
IMPERIAL = {'ft', 'lb', 'mi', 'nmi', 'kn', 'mph', 'sqft', 'in'}
CONVERT = {'ft': (0.3048, 'm', 1), 'lb': (0.45359237, 'kg', 0), 'mi': (1.609344, 'km', 1),
           'nmi': (1.852, 'km', 1), 'kn': (1.852, 'km/h', 0), 'mph': (1.609344, 'km/h', 0),
           'sqft': (0.09290304, 'm²', 1), 'ft²': (0.09290304, 'm²', 1),
           'in': (25.4, 'mm', 0), 'kn': (1.852, 'km/h', 0)}


def with_metric(value, unit):
    spec = CONVERT.get(unit)
    match = re.fullmatch(r'([\d.,]+)', str(value).strip())
    if not spec or not match:
        return value
    number = float(match.group(1).replace(',', ''))
    factor, target, digits = spec
    converted = number * factor
    text = ('%.' + str(digits) + 'f') % converted
    return '%s %s（%s %s）' % (match.group(1), unit, text, target)


def unit_from_key(normalized):
    tail = normalized.rsplit('_', 1)[-1]
    return UNITS.get(tail)


def apply_unit(value, unit):
    if not unit or not value:
        return value
    if re.fullmatch(r'[\d.,\-–~\s]+', value):
        return (value.strip() + ' ' + unit).strip()
    return value


VALUE_ZH = {
    'United States': '美国', 'China': '中国', 'Russia': '俄罗斯', 'Soviet Union': '苏联',
    'Germany': '德国', 'France': '法国', 'United Kingdom': '英国', 'Israel': '以色列',
    'Main battle tank': '主战坦克', 'Multiple rocket launcher': '多管火箭炮',
    'Air superiority fighter': '空中优势战斗机', 'Multirole combat aircraft': '多用途战斗机',
    'Attack aircraft': '攻击机', 'Unmanned combat aerial vehicle': '无人作战飞机',
    'Unmanned aerial vehicle': '无人机', 'Surface-to-air missile': '防空导弹',
    'Anti-tank guided missile': '反坦克导弹', 'In service': '在役',
    'United States Air Force': '美国空军', 'United States Army': '美国陆军',
}


def translate_value(label, value):
    if label in {'类型', '研制国', '状态', '主要用户', '使用方', '制造商', '设计单位'}:
        return VALUE_ZH.get(value.strip(), value)
    return value


def collect(slug, fallback_name):
    title = PAGES.get(slug)
    if not title:
        return None, []
    try:
        text = fetch_wikitext(title)
    except Exception as exc:
        print('  抓取失败', slug, title, str(exc)[:120])
        return title, []
    body = infobox_body(text)
    specs = specs_body(text)
    if not body and not specs:
        return title, []
    params = parse_params(body) if body else {}
    if specs:
        params.update(parse_params(specs))
    rows = []
    seen = set()
    for key, raw in params.items():
        normalized = norm_key(key)
        if normalized in SKIP_KEYS:
            continue
        label = LABELS.get(normalized)
        if not label:
            for base, base_label in LABELS.items():
                if normalized.startswith(base + '_') or normalized.startswith(base + '/'):
                    label = base_label
                    break
        if not label or label in seen:
            continue
        value = clean(raw)
        if not value:
            continue
        unit = unit_from_key(normalized)
        value = apply_unit(value, unit)
        if unit in IMPERIAL:
            value = with_metric(value, unit)
        if label in [item['name'] for item in rows]:
            previous = next(item for item in rows if item['name'] == label)
            previous_unit = unit_from_key(previous['key'])
            if previous_unit in IMPERIAL and unit not in IMPERIAL | {None}:
                previous['value'] = translate_value(label, value)
                previous['key'] = normalized
            continue
        seen.add(label)
        rows.append({'name': label, 'value': translate_value(label, value), 'key': normalized})
    return title, rows


def main(argv=None):
    parser = argparse.ArgumentParser(description='用公开资料补齐三维型号参数')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--only', default='')
    parser.add_argument('--refresh-values', action='store_true',
                        help='把维基来源的英制单值参数更新为「英制（公制）」写法')
    args = parser.parse_args(argv)
    if args.refresh_values:
        updated = 0
        rows = core.rows("SELECT p.id, p.value FROM weapon_params p WHERE p.source_doc LIKE '%wikipedia.org%'")
        for row in rows:
            match = re.fullmatch(r'([\d.,]+) (ft|lb|mi|nmi|kn|mph|sqft|ft²|in)', str(row['value']).strip())
            if not match:
                continue
            new_value = with_metric(match.group(1), match.group(2))
            if new_value != row['value']:
                core.execute('UPDATE weapon_params SET value=?, unit=? WHERE id=?',
                             (new_value, '', row['id']))
                updated += 1
        print(json.dumps({'refreshed': updated}, ensure_ascii=False))
        return 0

    targets = core.rows("SELECT id, name, model_key, meta FROM weapon_models "
                        "WHERE COALESCE(model_key,'')<>'' ORDER BY name")
    only = {item.strip() for item in args.only.split(',') if item.strip()}
    report = {'models': 0, 'created': 0, 'skipped': 0, 'missing': [], 'detail': []}
    for row in targets:
        slug = row['model_key']
        if only and slug not in only:
            continue
        title, rows = collect(slug, row['name'])
        report['models'] += 1
        if not rows:
            report['missing'].append({'slug': slug, 'name': row['name'], 'title': title})
            continue
        existing = {item['name'] for item in core.rows(
            'SELECT name FROM weapon_params WHERE model_id=?', (row['id'],))}
        created = 0
        for item in rows:
            if item['name'] in existing:
                report['skipped'] += 1
                continue
            if args.apply:
                meta = {'source': 'wikipedia', 'page': title, 'lang': 'en',
                        'fetched_at': datetime.now(timezone.utc).isoformat(timespec='seconds')}
                core.execute(
                    'INSERT INTO weapon_params (id,model_id,name,value,unit,source_doc,confidence,meta) '
                    'VALUES (?,?,?,?,?,?,?,?)',
                    (core.uid('wp'), row['id'], item['name'], item['value'], '',
                     'https://en.wikipedia.org/wiki/' + urllib.parse.quote(title.replace(' ', '_')),
                     0.85, core.dump(meta)))
            created += 1
        report['created'] += created
        report['detail'].append({'slug': slug, 'title': title, 'params': created,
                                 'names': [item['name'] for item in rows][:12]})
    print(json.dumps(report, ensure_ascii=False, indent=1)[:8000])
    if not args.apply:
        print('（未写库；加 --apply 生效）')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
