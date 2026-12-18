# -*- coding: utf-8 -*-
import sqlite3, json, sys
c = sqlite3.connect(r'D:\work\天穹谋断\runtime\platform.sqlite3')
tables = [t[0] for t in c.execute("select name from sqlite_master where type='table' and name like 'weapon%'")]
print('tables:', tables)
if 'weapon_part_params' in tables:
    n = c.execute('select count(*) from weapon_part_params').fetchone()[0]
    print('rows:', n)
    for r in c.execute('select model_id, count(*) from weapon_part_params group by 1'):
        print(' ', r)
    for r in c.execute("select part_key,name,value,unit,source_type from weapon_part_params where model_id like '%thaad%' limit 12"):
        print('   ', r)
sys.stdout.flush()