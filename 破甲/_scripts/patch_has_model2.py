# -*- coding: utf-8 -*-
import io, os
p = r'D:\work\天穹谋断\backend\weapons.py'
s = io.open(p, encoding='utf-8').read()

# 1) 签名
s = s.replace("def listing(q: str = '', category: str = '', country: str = '', level: str = '',",
              "def listing(q: str = '', category: str = '', country: str = '', level: str = '', has_model: str = '',")

# 2) has_model 过滤：插在 level 之后
anchor = "    if level:\n        where.append('category_level = ?')\n        args.append(level)"
if anchor in s and 'has_model:' not in s:
    s = s.replace(anchor, anchor + "\n    if has_model:\n        where.append(\"COALESCE(model_key,'') <> ''\")")
    print('filter added')

# 3) SELECT 加 model_key
s = s.replace("'SELECT id, name, alias, category, country, docs_count, parts_count, meta, '",
              "'SELECT id, name, alias, category, country, docs_count, parts_count, meta, model_key, '")

# 4) items 字段
s = s.replace("'category_level', 'source_level', 'source_url', 'service_year', 'origin', 'summary')},",
              "'category_level', 'source_level', 'source_url', 'service_year', 'origin', 'summary', 'model_key')},")

# 5) facets 加 modeled
old_f = "'SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC')],"
new_f = ("'SELECT category_level, COUNT(*) n FROM weapon_models GROUP BY 1 ORDER BY n DESC')],\n"
        "        'modeled': _count(\"SELECT COUNT(*) n FROM weapon_models WHERE COALESCE(model_key,'') <> ''\"),")
if old_f in s and "'modeled'" not in s:
    s = s.replace(old_f, new_f)
    print('facet added')

# 6) detail 用列值
s = s.replace("'model_key': _viewer_key(row['name']),", "'model_key': row.get('model_key') or _viewer_key(row['name']),")

io.open(p, 'w', encoding='utf-8').write(s)
print('done has_model=', 'has_model' in s, 'modeled=', 'modeled' in s)