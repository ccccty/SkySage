# -*- coding: utf-8 -*-
"""从文献摘要抽取型号参数，带来源文献编号，抽不到就留空（不编造）。"""
import sys, os, json, re, hashlib
ROOT = r'D:\work\天穹谋断'
sys.path.insert(0, ROOT)
os.environ.setdefault('TQ_RUNTIME', os.path.join(ROOT, 'runtime'))
from backend import core, model_gateway

FIELDS = ['射程', '飞行速度', '弹长', '弹径', '发射重量', '弹头重量', '制导方式', '推进方式', '服役年份', '战斗部类型']
SYSTEM = ('你是装备参数抽取器。只从给定文本抽取事实，抽不到就返回空字符串，严禁推测或编造。'
          '输出 JSON 对象，键固定为：' + '、'.join(FIELDS) + '，值为字符串（含单位）。不要输出解释。')

def pick_docs(model_id, limit=4):
    rows = core.rows(
        "SELECT d.id, d.title, d.abstract FROM weapon_docs d JOIN weapon_doc_models m ON m.doc_id=d.id "
        "WHERE m.model_id=? AND d.abstract IS NOT NULL AND length(d.abstract) > 120 ORDER BY d.year DESC LIMIT ?",
        (model_id, limit))
    return rows

def extract(name, docs):
    text = '\n\n'.join('[%s] %s\n%s' % (d['id'], d['title'] or '', (d['abstract'] or '')[:900]) for d in docs)
    messages = [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': '型号：%s\n\n文献摘录：\n%s' % (name, text)}]
    try:
        out, _ = model_gateway.chat(messages, max_tokens=1200)
    except Exception as exc:
        return None, str(exc)[:120]
    s, e = out.find('{'), out.rfind('}')
    if s < 0 or e <= s:
        return None, 'no json'
    try:
        return json.loads(out[s:e + 1]), ''
    except ValueError:
        return None, 'bad json'

def main():
    models = core.rows('SELECT id, name, alias FROM weapon_models ORDER BY docs_count DESC')
    saved = 0
    report = []
    for m in models:
        docs = pick_docs(m['id'])
        if not docs:
            report.append({'model': m['name'], 'status': 'no-doc'})
            continue
        data, err = extract(m['name'], docs)
        if not data:
            report.append({'model': m['name'], 'status': 'fail', 'error': err})
            continue
        n = 0
        for key in FIELDS:
            val = (data.get(key) or '').strip()
            if not val or val in ('空', '无', '未知', 'N/A', '-'):
                continue
            pid = 'wpar_' + hashlib.md5((m['id'] + key).encode('utf-8')).hexdigest()[:14]
            core.execute("INSERT OR REPLACE INTO weapon_params VALUES(?,?,?,?,?,?,?,?)",
                         (pid, m['id'], key, val, '', docs[0]['id'], 0.6,
                          core.dump({'source_title': docs[0]['title']})))
            n += 1
        saved += n
        report.append({'model': m['name'], 'status': 'ok', 'params': n})
    print(json.dumps({'saved': saved, 'report': report}, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()
