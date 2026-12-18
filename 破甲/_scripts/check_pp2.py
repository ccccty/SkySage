# -*- coding: utf-8 -*-
import sqlite3
c = sqlite3.connect(r'D:\work\天穹谋断\runtime\platform.sqlite3')
print('part_key distribution:')
for r in c.execute('select part_key, count(*) from weapon_part_params group by 1 order by 2 desc limit 12'):
    print('  ', r)
print('sample model-level rows:')
for r in c.execute("select part_key,name,value,unit,source_type from weapon_part_params where model_id='wm_4adf99c711eb' and part_key='__model__'"):
    print('  ', r)
print('sample seeker rows:')
for r in c.execute("select name,value,unit,source_type,confidence from weapon_part_params where model_id='wm_4adf99c711eb' and part_key='seeker'"):
    print('  ', r)