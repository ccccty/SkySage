# -*- coding: utf-8 -*-
"""修正中文判定：日文假名/韩文谚文占比高时不算中文（原文把日文条目的汉字当成中文而跳过翻译）。"""
import io
p = r'D:\work\天穹谋断\backend\intel_hub.py'
s = io.open(p, encoding='utf-8').read()
old = """CJK = re.compile(r'[\\u3400-\\u4dbf\\u4e00-\\u9fff]')

def _cjk_ratio(text):
    \"\"\"标题中文占比：汉字数 / 去空白后的字符数，用于判定「标题本身中文」。\"\"\"
    value = _text(text)
    compact = re.sub(r'\\s+', '', value)
    if not compact:
        return 0.0
    return len(CJK.findall(compact)) / len(compact)"""
new = """CJK = re.compile(r'[\\u3400-\\u4dbf\\u4e00-\\u9fff]')
KANA = re.compile(r'[\\u3040-\\u30ff]')
HANGUL = re.compile(r'[\\uac00-\\ud7af]')

def _cjk_ratio(text):
    \"\"\"中文占比：汉字数 / 去空白后的字符数。日文假名或韩文谚文占比超过 6% 时判为外文，
    因为日文条目里的汉字会被误当成中文，导致日文稿件长期跳过翻译。\"\"\"
    value = _text(text)
    compact = re.sub(r'\\s+', '', value)
    if not compact:
        return 0.0
    total = len(compact)
    if len(KANA.findall(compact)) / total > 0.06 or len(HANGUL.findall(compact)) / total > 0.06:
        return 0.0
    return len(CJK.findall(compact)) / total"""
if old in s:
    s = s.replace(old, new)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('patched _cjk_ratio')
else:
    print('anchor miss')
    idx = s.find('def _cjk_ratio')
    print(repr(s[idx-120:idx+400]))
