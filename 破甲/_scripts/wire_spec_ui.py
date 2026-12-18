# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\WeaponViewer.vue'
s = io.open(p, encoding='utf-8').read()

old = """    const [glb, meta] = await Promise.all([
      fetch(baseUrl(props.modelKey) + 'model.glb').then(r => { if (!r.ok) throw new Error('模型未生成'); return r.arrayBuffer(); }),
      fetch(baseUrl(props.modelKey) + 'parts.json').then(r => r.ok ? r.json() : []).catch(() => []),
    ]);
    if (Array.isArray(meta)) { parts.value = meta; modelParams.value = []; }
    else { parts.value = meta.parts || []; modelParams.value = meta.model?.params || []; }"""
new = """    const [glb, meta, spec] = await Promise.all([
      fetch(baseUrl(props.modelKey) + 'model.glb').then(r => { if (!r.ok) throw new Error('模型未生成'); return r.arrayBuffer(); }),
      fetch(baseUrl(props.modelKey) + 'parts.json').then(r => r.ok ? r.json() : []).catch(() => []),
      fetch(baseUrl(props.modelKey) + 'model.json').then(r => r.ok ? r.json() : null).catch(() => null),
    ]);
    if (Array.isArray(meta)) { parts.value = meta; modelParams.value = []; }
    else { parts.value = meta.parts || []; modelParams.value = meta.model?.params || []; }
    if (!modelParams.value.length && spec && Array.isArray(spec.params)) modelParams.value = spec.params;"""
if old in s:
    s = s.replace(old, new)
    print('model.json params wired')
else:
    print('anchor miss')

# 部件参数可能带 source 字段，展示只取 name/value/unit；同时避免过长，最多 4 条
s = s.replace("""        <em v-for="pp in (activePart.params || [])" :key="pp.name">{{ pp.name }} {{ fmt(pp.value, pp.unit) }}</em>""",
"""        <em v-for="pp in (activePart.params || []).slice(0, 4)" :key="pp.name">{{ pp.name }} {{ fmt(pp.value, pp.unit) }}</em>""")
io.open(p, 'w', encoding='utf-8').write(s)
print('ok', 'spec.params' in s)
