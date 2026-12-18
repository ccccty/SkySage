# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\backend\weapons.py'
s = io.open(p, encoding='utf-8').read()
old = """                     + clause + ' ORDER BY docs_count DESC, name LIMIT ? OFFSET ?', tuple(args) + (limit, offset))"""
new = """                     + clause + ' ORDER BY CASE COALESCE(source_level,\"\") WHEN \"high\" THEN 0 WHEN \"medium\" THEN 1 WHEN \"low\" THEN 2 ELSE 3 END, docs_count DESC, name LIMIT ? OFFSET ?', tuple(args) + (limit, offset))"""
if old in s:
    s = s.replace(old, new)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('sort patched')
else:
    print('sort anchor miss')