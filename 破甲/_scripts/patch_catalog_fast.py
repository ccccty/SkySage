# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\破甲\_scripts\catalog\catalog_fast.py'
s = io.open(p, encoding='utf-8').read()
# 429 退避 + 慢速
s = s.replace("""    last = None
    for _ in range(tries):
        try:
            with op.open(url, timeout=25) as r:
                data = json.loads(r.read().decode('utf-8'))
            json.dump(data, open(fp, 'w', encoding='utf-8'), ensure_ascii=False)
            return data
        except Exception as exc:
            last = exc
            time.sleep(1.2)
    raise last""",
"""    last = None
    for attempt in range(6):
        try:
            with op.open(url, timeout=30) as r:
                data = json.loads(r.read().decode('utf-8'))
            json.dump(data, open(fp, 'w', encoding='utf-8'), ensure_ascii=False)
            time.sleep(2.4)
            return data
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code == 429:
                time.sleep(15 + attempt * 10)
            else:
                time.sleep(3)
        except Exception as exc:
            last = exc
            time.sleep(3)
    raise last""")
io.open(p, 'w', encoding='utf-8').write(s)
print('backoff added:', 'attempt * 10' in s)