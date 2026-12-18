# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\backend\collect_plan.py'
s = io.open(p, encoding='utf-8').read()
s = s.replace("COLLECT_TIMEOUT = 120.0", "COLLECT_TIMEOUT = 1800.0  # 与 intel_hub 内部采集调用一致；本机 8700 一轮约 2-5 分钟，120 秒会误判超时")
io.open(p, 'w', encoding='utf-8').write(s)
print('timeout -> 1800')
