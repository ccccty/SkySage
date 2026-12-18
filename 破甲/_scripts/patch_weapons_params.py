# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\backend\weapons.py'
s = io.open(p, encoding='utf-8').read()

old = """    params = core.rows('SELECT name, value, unit, source_doc, confidence, meta FROM weapon_params '
                       'WHERE model_id=? ORDER BY rowid', (model_id,))"""
new = """    params = core.rows('SELECT name, value, unit, source_doc, confidence, meta FROM weapon_params '
                       'WHERE model_id=? ORDER BY rowid', (model_id,))
    if not params:
        try:
            params = core.rows(
                "SELECT name, value, unit, source_type AS source_doc, confidence FROM weapon_part_params "
                "WHERE model_id=? AND part_key='__model__' ORDER BY rowid", (model_id,))
            for item in params:
                item['source_kind'] = 'param_table'
                item['source_title'] = '型号参数库（公开资料）'
        except Exception:
            params = []"""
if old in s:
    s = s.replace(old, new)
    print('params fallback added')

# 部件参数分组返回
old2 = """    return {
        'id': row['id'], 'name': row['name'], 'alias': row['alias'], 'category': row['category'],"""
new2 = """    part_params = []
    try:
        rows_pp = core.rows(
            "SELECT part_key, name, value, unit, source_type, confidence FROM weapon_part_params "
            "WHERE model_id=? AND part_key<>'__model__' ORDER BY rowid", (model_id,))
        grouped = {}
        for item in rows_pp:
            grouped.setdefault(item['part_key'], []).append(
                {'name': item['name'], 'value': item['value'], 'unit': item['unit'],
                 'source_type': item['source_type'], 'confidence': item['confidence']})
        labels = {'seeker': '导引头', 'nose_cone': '头锥', 'body': '弹体主段', 'control_section': '舵机舱',
                  'fin_set': '尾翼组', 'motor': '发动机', 'nozzle': '喷管', 'warhead': '战斗部',
                  'wing_set': '折叠翼', 'intake': '进气口', 'guidance_section': '制导舱',
                  'booster': '助推器', 'interstage': '级间段', 'control_section_': '姿控舱'}
        part_params = [{'key': k, 'name': labels.get(k, k), 'params': v} for k, v in grouped.items()]
    except Exception:
        part_params = []

    return {
        'part_params': part_params,
        'id': row['id'], 'name': row['name'], 'alias': row['alias'], 'category': row['category'],"""
if old2 in s:
    s = s.replace(old2, new2)
    print('part_params added')
io.open(p, 'w', encoding='utf-8').write(s)
