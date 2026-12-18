# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\export_session.py'
s = io.open(p, encoding='utf-8').read()
# 工具调用改用 tool/call 计数（避免 chunk 事件重复计数）
s = s.replace("""            elif ev.get('type') == 'tool-call-chunks':
                rec['tools'] += 1""",
"""            elif ev.get('type') == 'tool-call-chunks':
                rec['chunks'] = rec.get('chunks', 0) + 1""")
s = s.replace("""    elif ty == 'assistant/message':""",
"""    elif ty == 'tool/call':
        t = d.get('turn')
        if isinstance(t, int):
            ensure(t)['tools'] += 1
    elif ty == 'assistant/message':""")
io.open(p, 'w', encoding='utf-8').write(s)
print('patched tool counting')