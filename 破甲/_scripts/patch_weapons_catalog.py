# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\backend\weapons.py'
s = io.open(p, encoding='utf-8').read()
old_keys = """VIEWER_KEYS = (
    ('THAAD', 'thaad'), ('Tomahawk', 'tomahawk'), ('S-400', 's400_48n6'), ('S-300', 's400_48n6'),
    ('Iskander', 'iskander'), ('Kinzhal', 'iskander'), ('匕首', 'iskander'), ('伊斯坎德尔', 'iskander'),
)"""
new_keys = """VIEWER_KEYS = (
    ('THAAD', 'thaad'), ('Tomahawk', 'tomahawk'), ('S-400', 's400_48n6'), ('S-300', 's400_48n6'),
    ('Iskander', 'iskander'), ('Kinzhal', 'iskander'), ('匕首', 'iskander'), ('伊斯坎德尔', 'iskander'),
    ('Arleigh Burke', 'ab_flight3'), ('伯克', 'ab_flight3'),
    ('F-35', 'f35a'), ('F35', 'f35a'),
    ('M1A2', 'm1a2'), ('Abrams', 'm1a2'), ('艾布拉姆斯', 'm1a2'),
    ('T-90', 't90m'), ('T90', 't90m'),
    ('B-21', 'b21'), ('B21', 'b21'), ('突袭者', 'b21'),
    ('Ford', 'ford_cvn'), ('福特级', 'ford_cvn'), ('Gerald R. Ford', 'ford_cvn'),
)"""
if old_keys in s:
    s = s.replace(old_keys, new_keys)
    print('viewer keys extended')
else:
    print('keys anchor miss')
# listing 支持 category_level
old_sig = "def listing(q: str = '', category: str = '', country: str = '',"
new_sig = "def listing(q: str = '', category: str = '', country: str = '', level: str = '',"
s = s.replace(old_sig, new_sig)
old_where = """    if country:
        where.append('country = ?')
        args.append(country)"""
new_where = """    if country:
        where.append('country = ?')
        args.append(country)
    if level:
        where.append('category_level = ?')
        args.append(level)"""
s = s.replace(old_where, new_where)
# 返回字段补新列
s = s.replace("rows = core.rows('SELECT id, name, alias, category, country, docs_count, parts_count, meta FROM weapon_models'",
              "rows = core.rows('SELECT id, name, alias, category, country, docs_count, parts_count, meta, "
              "category_level, source_level, source_url, service_year, origin, summary FROM weapon_models'")
s = s.replace("items.append({**{k: r[k] for k in ('id', 'name', 'alias', 'category', 'country', 'docs_count', 'parts_count')},",
              "items.append({**{k: r[k] for k in ('id', 'name', 'alias', 'category', 'country', 'docs_count', 'parts_count', "
              "'category_level', 'source_level', 'source_url', 'service_year', 'origin', 'summary')},")
# 分面加 category_level
s = s.replace("""        'country': [{'name': r['country'], 'count': r['n']} for r in core.rows(
            \"SELECT country, COUNT(*) n FROM weapon_models WHERE country IS NOT NULL AND country<>'' GROUP BY 1 ORDER BY n DESC\")],""",
"""        'country': [{'name': r['country'], 'count': r['n']} for r in core.rows(
            \"SELECT country, COUNT(*) n FROM weapon_models WHERE country IS NOT NULL AND country<>'' GROUP BY 1 ORDER BY n DESC LIMIT 14\")],
        'level': [{'name': r['category_level'] or 'other', 'count': r['n']} for r in core.rows(
            'SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC')],""")
# detail 也补返回
s = s.replace("'model_key': _viewer_key(row['name']),",
              "'model_key': _viewer_key(row['name']), 'category_level': row.get('category_level'), "
              "'source_level': row.get('source_level'), 'source_url': row.get('source_url'), "
              "'summary': row.get('summary'), 'origin': row.get('origin'), 'service_year': row.get('service_year'),")
io.open(p, 'w', encoding='utf-8').write(s)
print('listing patched:', 'level: str' in s, 'category_level, source_level' in s)