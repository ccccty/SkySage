"""清洗现有情报库：按相关性闸门判定，删除无关条目并补译外语标题。

用法：
  python scripts/clean_intel.py                 # 只审计，不改库
  python scripts/clean_intel.py --apply         # 备份后删除无关条目（无证据引用的）
  python scripts/clean_intel.py --apply --translate 200   # 顺带补译最多 200 条外语标题

判定口径见 backend/intel_filter.py：强军事词直接召回，噪声词在无强信号时剔除，
带装备型号标签的条目默认保留。删除前自动备份 runtime/backups/intel-clean-<ts>.sqlite3。
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend import core, intel_filter, model_gateway  # noqa: E402

CJK = __import__('re').compile(r'[\u4e00-\u9fff]')


def rows(db, sql, args=()):
    connection = sqlite3.connect(db)
    connection.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in connection.execute(sql, args)]
    finally:
        connection.close()


def load(db):
    return rows(db, """
        SELECT d.id, d.project_id, d.title, d.url, d.kind, d.created_at,
               v.id AS version_id, v.metadata, v.content
        FROM documents d JOIN document_versions v ON v.id=d.current_version_id
        WHERE d.kind IN ('intel','rss')
    """)


def judge(item):
    meta = json.loads(item['metadata'] or '{}')
    return intel_filter.verdict(
        item['title'], meta.get('summary') or meta.get('desc') or (item['content'] or '')[:300],
        meta.get('source') or '', meta.get('section') or '', meta.get('models') or [],
    ), meta


def audit(db):
    items = load(db)
    results = []
    for item in items:
        decision, meta = judge(item)
        results.append((item, decision, meta))
    keep = [row for row in results if row[1]['keep']]
    drop = [row for row in results if not row[1]['keep']]
    print('情报条目 %d 条：保留 %d，剔除 %d' % (len(results), len(keep), len(drop)))
    print('剔除原因：', dict(Counter(row[1]['reason'] for row in drop)))
    print('保留原因：', dict(Counter(row[1]['reason'] for row in keep)))
    noisy = Counter((row[2].get('source') or '—') for row in drop)
    print('被剔除条目最多的来源：', noisy.most_common(8))
    for item, decision, meta in drop[:12]:
        print('  [剔除:%s] %s | %s' % (decision['reason'], (item['title'] or '')[:70], meta.get('source')))
    return results, keep, drop


# ---------------------------------------------------------------- 保护与去重

def protected_keys(db):
    """证据引用与稿件引用（研报/型号来源）都算被引用，清洗不得删。"""
    guard = set()
    for row in rows(db, 'SELECT DISTINCT version_id FROM evidence WHERE version_id IS NOT NULL'):
        if row.get('version_id'):
            guard.add(str(row['version_id']))
    for row in rows(db, "SELECT id, metadata FROM manuscripts WHERE kind IN ('intelligence','report')"):
        try:
            meta = json.loads(row.get('metadata') or '{}')
        except ValueError:
            continue
        for doc in meta.get('source_document_ids') or []:
            guard.add('doc:' + str(doc))
    return guard


def _is_protected(item, guard):
    return ('doc:' + item['id']) in guard or item['version_id'] in guard


def _norm_title(text):
    value = str(text or '')
    value = re.sub(r'^\s*(?:\[[^\]]{0,30}\]|\([^)]{0,30}\))\s*', '', value)
    value = re.sub(r'^(?:re|fw|fwd|breaking|update|视频|快讯|突发)\s*[:：]\s*', '', value, flags=re.I)
    value = value.casefold()
    value = re.sub(r'[\W_]+', '', value)
    return value


def _body_key(content):
    return re.sub(r'\s+', '', str(content or ''))[:600]


def dedupe(db, apply):
    """同一篇稿件被多家转载（同题或同正文）时只保留一条。"""
    items = load(db)
    guard = protected_keys(db)
    groups = {}
    for item in items:
        meta = json.loads(item['metadata'] or '{}')
        title_key = _norm_title(meta.get('original_title') or item['title'])
        body_key = _body_key(item['content'])
        key = (item['project_id'], title_key, body_key[:200])
        groups.setdefault(key, []).append(item)

    drops = []
    detail = []
    for members in groups.values():
        if len(members) < 2:
            continue
        members.sort(key=lambda item: (
            _is_protected(item, guard),
            intel_filter.source_tier(json.loads(item['metadata'] or '{}').get('source') or '') == 'dedicated',
            len(item['content'] or ''),
            item['created_at'] or '',
        ), reverse=True)
        keep = members[0]
        removed = [item for item in members[1:] if not _is_protected(item, guard)]
        if not removed:
            continue
        for item in removed:
            meta = json.loads(item['metadata'] or '{}')
            drops.append((item, {'reason': 'duplicate', 'score': 0, 'matched': {}}, meta))
        detail.append('保留 %s | %s <- 去掉 %d 条重复：%s' % (
            json.loads(keep['metadata'] or '{}').get('source'),
            (keep['title'] or '')[:56], len(removed),
            ', '.join(str(json.loads(item['metadata'] or '{}').get('source')) for item in removed)))

    print('重复分组 %d 组，待删除 %d 条' % (len(detail), len(drops)))
    for line in detail[:20]:
        print('  ' + line)
    if apply and drops:
        remove(db, drops, guard, reason='重复转载')
    return drops


_PREFIX_RE = re.compile(r'^(?:(?:[\U0001F1E6-\U0001F1FF\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]\uFE0F?\s*)+)')
_LEAD_RE = re.compile(r'^\((?:lead|\d(?:st|nd|rd|th)?\s*ld|update)\)\s*', re.I)
_TAIL_RE = re.compile(r'\b(and|or|the|of|to|in|with|on|from|at|by|as|that|which|its|for|a|an|is|was|are|has|have|after|before|over|into)\s*$', re.I)


def clean_title(text, source=''):
    """去 emoji 前缀、(LEAD)/BREAKING 标记、来源尾巴，修补被截断的悬空词。"""
    value = str(text or '').strip()
    if not value:
        return value
    value = _PREFIX_RE.sub('', value)
    value = re.sub(r'^(?:breaking|urgent|update|watch|live)\s*[:：\-]\s*', '', value, flags=re.I)
    value = re.sub(r'^\s*[-–—]\s*', '', value)
    value = re.sub(r'\s*\|\s*', ' | ', value)
    value = _LEAD_RE.sub('', value)
    value = re.sub(r'^(?:re|fw|fwd)\s*[:：]\s*', '', value, flags=re.I)
    value = re.sub(r'\s+', ' ', value).strip(' -–—|')
    if source:
        value = re.sub(r'\s*[-–—|]\s*' + re.escape(str(source)) + r'\s*$', '', value, flags=re.I).strip()
    if len(value) >= 70 and _TAIL_RE.search(value):
        value = _TAIL_RE.sub('', value).rstrip(' ,;:-') + '…'
    if len(value) > 220:
        value = value[:218].rstrip() + '…'
    return value


def fix_titles(db, apply):
    items = load(db)
    changes = []
    for item in items:
        meta = json.loads(item['metadata'] or '{}')
        original = meta.get('original_title') or item['title'] or ''
        fixed = clean_title(original, meta.get('source') or '')
        if not fixed or fixed == original:
            continue
        changes.append((item, meta, original, fixed))
    print('待清洗标题 %d 条' % len(changes))
    for _item, _meta, original, fixed in changes[:15]:
        print('  [旧] %s' % original[:80])
        print('  [新] %s' % fixed[:80])
    if not apply or not changes:
        return changes
    connection = sqlite3.connect(db)
    try:
        connection.execute('BEGIN IMMEDIATE')
        for item, meta, _original, fixed in changes:
            meta['original_title'] = fixed
            connection.execute('UPDATE documents SET title=? WHERE id=?', (fixed, item['id']))
            connection.execute('UPDATE document_versions SET metadata=? WHERE id=?',
                               (json.dumps(meta, ensure_ascii=False), item['version_id']))
        connection.commit()
    finally:
        connection.close()
    print('已清洗标题 %d 条' % len(changes))
    return changes


def backup(db):
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    folder = core.RUNTIME / 'backups'
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ('intel-clean-%s.sqlite3' % stamp)
    source = sqlite3.connect(db)
    copy = sqlite3.connect(target)
    try:
        source.backup(copy)
    finally:
        copy.close()
        source.close()
    print('备份：', target)
    return target


def remove(db, drop, guard=None, reason='无关情报'):
    guard = guard or set()
    connection = sqlite3.connect(db)
    removed = 0
    kept = 0
    try:
        connection.execute('BEGIN IMMEDIATE')
        for item, _decision, _meta in drop:
            used = connection.execute('SELECT 1 FROM evidence WHERE version_id=?', (item['version_id'],)).fetchone()
            if used or _is_protected(item, guard):
                kept += 1
                continue
            connection.execute('DELETE FROM documents WHERE id=?', (item['id'],))
            connection.execute('DELETE FROM document_versions WHERE document_id=?', (item['id'],))
            connection.execute("DELETE FROM intel_imports WHERE payload LIKE ?",
                               ('%"document_id":"' + item['id'] + '"%',))
            removed += 1
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    print('已删除 %d 条%s；因存在证据或稿件引用保留 %d 条' % (removed, reason, kept))
    return removed, kept


def translate(db, keep, limit):
    titles = []
    summaries = []
    for item, _decision, meta in keep:
        if item['kind'] != 'intel':
            continue
        title = item['title'] or ''
        if not CJK.search(title) and not CJK.search(meta.get('title_zh') or ''):
            titles.append(item)
        summary = meta.get('summary') or ''
        if summary and not CJK.search(summary):
            summaries.append((item, summary))
    titles = titles[:max(0, limit)]
    summaries = summaries[:max(0, limit)]
    if not titles and not summaries:
        print('没有需要补译的内容')
        return 0
    print('待补译标题 %d 条、摘要 %d 条' % (len(titles), len(summaries)))
    connection = sqlite3.connect(db)
    done = 0
    try:
        done += _translate_batch(connection, titles, 'title')
        done += _translate_batch(connection, summaries, 'summary')
    finally:
        connection.close()
    print('已补译 %d 段文本' % done)
    return done


def _translate_batch(connection, batch, mode):
    done = 0
    for start in range(0, len(batch), 20):
        chunk = batch[start:start + 20]
        if mode == 'title':
            texts = [item['title'] for item in chunk]
            rule = '标题'
        else:
            texts = [text for _item, text in chunk]
            rule = '摘要（保留型号与机构名）'
        prompt = ('把下列英文防务新闻%s翻译成简体中文。保留型号、编号、机构名与专名的原文写法，'
                  '不加解释。只输出 JSON 对象，键为原文，值为译文。\n' % rule
                  + json.dumps(texts, ensure_ascii=False))
        try:
            text, _meta = model_gateway.chat([
                {'role': 'system', 'content': '你是防务新闻译者，只输出 JSON。'},
                {'role': 'user', 'content': prompt},
            ], max_tokens=4000)
        except Exception as exc:
            print('  跳过一批：', str(exc)[:120])
            continue
        left, right = text.find('{'), text.rfind('}')
        if left < 0 or right <= left:
            print('  跳过一批：模型未返回 JSON')
            continue
        try:
            mapping = json.loads(text[left:right + 1])
        except ValueError:
            print('  跳过一批：JSON 解析失败')
            continue
        if mode == 'title':
            for item in chunk:
                zh = str(mapping.get(item['title']) or '').strip()
                if not zh:
                    continue
                meta = json.loads(item['metadata'] or '{}')
                meta['title_zh'] = zh
                connection.execute('UPDATE document_versions SET metadata=? WHERE id=?',
                                   (json.dumps(meta, ensure_ascii=False), item['version_id']))
                done += 1
        else:
            for item, original in chunk:
                zh = str(mapping.get(original) or '').strip()
                if not zh:
                    continue
                meta = json.loads(item['metadata'] or '{}')
                meta['summary'] = zh[:600]
                meta['summary_language'] = 'zh'
                connection.execute('UPDATE document_versions SET metadata=? WHERE id=?',
                                   (json.dumps(meta, ensure_ascii=False), item['version_id']))
                done += 1
        connection.commit()
    return done


def main(argv=None):
    parser = argparse.ArgumentParser(description='情报库清洗：相关性筛选与标题补译')
    parser.add_argument('--apply', action='store_true', help='执行删除（默认只审计）')
    parser.add_argument('--translate', type=int, default=0, help='补译最多 N 条外语标题')
    parser.add_argument('--dedupe', action='store_true', help='同题/同正文的转载只保留一条')
    parser.add_argument('--fix-titles', action='store_true', help='清洗标题前缀、来源尾巴与截断')
    parser.add_argument('--db', default=str(core.DB), help='sqlite 路径，默认平台库')
    args = parser.parse_args(argv)
    results, keep, drop = audit(args.db)
    guard = protected_keys(args.db)
    if args.apply and drop:
        backup(args.db)
        remove(args.db, drop, guard, reason='无关情报')
    if args.dedupe:
        dedupe(args.db, args.apply)
    if args.fix_titles:
        fix_titles(args.db, args.apply)
    if args.translate:
        translate(args.db, keep, args.translate)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
