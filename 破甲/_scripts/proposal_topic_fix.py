# -*- coding: utf-8 -*-
"""校正已上架项目书的主题归类。"""
import sys, os, re, json
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core

def topic_of(title, body=''):
    text = title + ' ' + body[:400]
    rules = [
        (r'检测|识别|跟踪|观测|配准|监视|侦察', '侦察与监视'),
        (r'干扰|电子战|电磁|赛博|网络', '网络与电磁'),
        (r'导引头|NPU|算法|无人机|蜂群|装备|部署', '装备与武器系统'),
        (r'反导|防空|拦截|预警', '导弹防御与预警'),
        (r'核|战略力量|威慑|洲际', '战略与核力量'),
        (r'卫星|航天|在轨', '太空态势'),
        (r'军贸|出口|交付', '军贸与国防工业'),
        (r'预算|政策|规划', '政策与预算'),
    ]
    for pattern, topic in rules:
        if re.search(pattern, text):
            return topic
    return '综合军事'

rows = core.rows("SELECT id,title,content FROM manuscripts WHERE kind='proposal'")
out = []
for row in rows:
    topic = topic_of(row['title'], row['content'] or '')
    core.execute("UPDATE portal_report_editions SET topic=? WHERE manuscript_id=? AND is_current=1", (topic, row['id']))
    out.append({'id': row['id'], 'title': row['title'][:30], 'topic': topic})
print(json.dumps(out, ensure_ascii=False, indent=1))
