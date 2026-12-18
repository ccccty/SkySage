# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\backend\weapons.py'
s = io.open(p, encoding='utf-8').read()
s = s.replace("parts_count, meta, category_level, source_level, source_url, service_year, origin, summary FROM weapon_models",
              "parts_count, meta, model_key, category_level, source_level, source_url, service_year, origin, summary FROM weapon_models")
old = "    if level:\n        where.append('category_level = ?')\n        args.append(level)\n"
new = ("    if level:\n        where.append('category_level = ?')\n        args.append(level)\n"
       "    if has_model:\n        where.append(\"COALESCE(model_key,'') <> ''\")\n")
if old in s and 'COALESCE(model_key' not in s.split('def listing')[1][:900]:
    s = s.replace(old, new, 1)
    print('filter inserted')
else:
    print('filter maybe present:', 'COALESCE(model_key' in s)
io.open(p, 'w', encoding='utf-8').write(s)
print('select has model_key:', 'meta, model_key, category_level' in s)