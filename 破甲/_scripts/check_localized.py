import sys, os, re, json
ROOT=r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT,'runtime'))
from backend import core
for mid in ['ms_d3800f40f26c4905','ms_b1a92662633640cd']:
    r = core.one('SELECT title, content FROM manuscripts WHERE id=?', (mid,))
    print('===', r['title'][:50])
    print(r['content'][:400].replace(chr(10),' '))
    print('...')
    m = json.loads(core.one('SELECT metadata FROM manuscripts WHERE id=?', (mid,))['metadata'])
    print('meta.original_title:', str(m.get('original_title'))[:60], '| translated_by:', m.get('translated_by'))
    ed = core.one('SELECT summary FROM portal_report_editions WHERE manuscript_id=? AND is_current=1', (mid,))
    print('edition.summary:', (ed['summary'] or '')[:120])