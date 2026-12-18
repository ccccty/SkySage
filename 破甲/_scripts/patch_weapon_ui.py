# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\backend\weapons.py'
s = io.open(p, encoding='utf-8').read()
s = s.replace("""        items.append({**{k: r[k] for k in ('id', 'name', 'alias', 'category', 'country', 'docs_count', 'parts_count')},
                      'top_parts': [{'code': c, 'docs': n} for c, n in top]})""",
"""        named = []
        for code, n in top:
            node = core.one('SELECT name FROM weapon_taxonomy WHERE code=?', (code,)) or {}
            named.append({'code': code, 'name': node.get('name') or code, 'docs': n})
        items.append({**{k: r[k] for k in ('id', 'name', 'alias', 'category', 'country', 'docs_count', 'parts_count')},
                      'top_parts': named})""")
s = s.replace("""        'category': [{'name': r['category'], 'count': r['n']} for r in core.rows(
            'SELECT category, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC')],
        'country': [{'name': r['country'], 'count': r['n']} for r in core.rows(
            'SELECT country, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC')],""",
"""        'category': [{'name': r['category'], 'count': r['n']} for r in core.rows(
            "SELECT category, COUNT(*) n FROM weapon_models WHERE category IS NOT NULL AND category<>'' GROUP BY 1 ORDER BY n DESC")],
        'country': [{'name': r['country'], 'count': r['n']} for r in core.rows(
            "SELECT country, COUNT(*) n FROM weapon_models WHERE country IS NOT NULL AND country<>'' GROUP BY 1 ORDER BY n DESC")],""")
io.open(p, 'w', encoding='utf-8').write(s)
print('backend patched:', 'named.append' in s, 'category<>\'\'' in s)

p2 = r'D:\work\天穹谋断\apps\web\src\WeaponModels.vue'
v = io.open(p2, encoding='utf-8').read()
v = v.replace("""  docs_count: number; parts_count: number; top_parts: { code: string; docs: number }[];""",
              """  docs_count: number; parts_count: number; top_parts: { code: string; name: string; docs: number }[];""")
v = v.replace("""          <div class="wm-card-parts"><span v-for="p in item.top_parts" :key="p.code">{{ p.code }}<i>{{ p.docs }}</i></span></div>""",
              """          <div class="wm-card-parts"><span v-for="p in item.top_parts" :key="p.code" :title="p.code + ' ' + p.name">{{ p.name }}<i>{{ p.docs }}</i></span></div>""")
io.open(p2, 'w', encoding='utf-8').write(v)
print('frontend patched:', 'p.name }}<i>' in v)
