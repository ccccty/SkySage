# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\backend\weapons.py'
s = io.open(p, encoding='utf-8').read()
s = s.replace("        meta = core.decode(r)['meta'] or {}", "        meta = core.decode(r, ('meta',))['meta'] or {}")
s = s.replace("    meta = core.decode(row)['meta'] or {}", "    meta = core.decode(row, ('meta',))['meta'] or {}")
io.open(p, 'w', encoding='utf-8').write(s)
print('patched', s.count("('meta',)"))
