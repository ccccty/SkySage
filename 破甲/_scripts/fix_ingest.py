# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\ingest_new.py'
s = io.open(p, encoding='utf-8').read()
s = s.replace("    sys.path.insert(0, os.path.join(BREAK, '_scripts'))\n    os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))\n    from backend import core\n", "")
io.open(p, 'w', encoding='utf-8').write(s)
print('patched')
