# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\tools\refresh_intel.py'
s = io.open(p, encoding='utf-8').read()
s = s.replace("""    'localize': [str(PY), str(BREAK / 'localize.py'), '--scope', 'all'],""",
"""    'detail': [str(PY), str(BREAK / 'ingest_new.py')],
    'localize': [str(PY), str(BREAK / 'localize.py'), '--scope', 'all'],
    'localize_all': [str(PY), str(BREAK / 'localize2.py')],""")
s = s.replace("ORDER = ['collect', 'import', 'localize', 'summary']",
              "ORDER = ['collect', 'detail', 'import', 'localize', 'localize_all', 'summary']")
s = s.replace("""    extra = {'localize': ['--workers', str(args.workers)]}""",
              """    extra = {'localize': ['--workers', str(args.workers)], 'localize_all': ['--workers', str(args.workers)]}""")
io.open(p, 'w', encoding='utf-8').write(s)
print('refresh_intel updated:', 'localize_all' in s)
