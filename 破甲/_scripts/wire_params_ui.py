# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\WeaponViewer.vue'
s = io.open(p, encoding='utf-8').read()

s = s.replace(
"interface Part { key: string; name: string; offset: number[]; color?: string; note?: string }",
"""interface PartParam { name: string; value: string | number; unit?: string }
interface Part { key: string; name: string; offset: number[]; color?: string; note?: string; params?: PartParam[] }
interface ModelParam { name: string; value: string | number; unit?: string }""")

s = s.replace(
"const parts = ref<Part[]>([]);",
"""const parts = ref<Part[]>([]);
const modelParams = ref<ModelParam[]>([]);

function fmt(v: string | number | undefined, unit?: string) {
  if (v === undefined || v === null || v === '') return '';
  return unit ? v + ' ' + unit : String(v);
}""")

# 读取 model 级参数
s = s.replace(
"    parts.value = Array.isArray(meta) ? meta : [];",
"""    if (Array.isArray(meta)) { parts.value = meta; modelParams.value = []; }
    else { parts.value = meta.parts || []; modelParams.value = meta.model?.params || []; }""")

# 工具条显示参数
s = s.replace(
"""      <span class="wm-viewer-part" v-if="activePart">
        <b>{{ activePart.name }}</b><i v-if="activePart.note">{{ activePart.note }}</i>
      </span>""",
"""      <span class="wm-viewer-part" v-if="activePart">
        <b>{{ activePart.name }}</b>
        <i v-if="activePart.note">{{ activePart.note }}</i>
        <em v-for="pp in (activePart.params || [])" :key="pp.name">{{ pp.name }} {{ fmt(pp.value, pp.unit) }}</em>
      </span>""")

# SPEC 卡片
s = s.replace(
"""    <ul v-if="parts.length" class="wm-viewer-parts">""",
"""    <dl v-if="modelParams.length" class="wm-viewer-spec">
      <div v-for="sp in modelParams" :key="sp.name"><dt>{{ sp.name }}</dt><dd>{{ fmt(sp.value, sp.unit) }}</dd></div>
    </dl>
    <ul v-if="parts.length" class="wm-viewer-parts">""")

# 样式
s = s.replace(""".wm-viewer-parts { display: flex;""",
""".wm-viewer-part em { font-style: normal; padding: 1px 7px; border-radius: 3px; background: #f1f4fb; color: #33415c; font-size: 11.5px; }
.wm-viewer-spec { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 6px 18px; margin: 0; padding: 0 14px 10px; font-size: 12px; }
.wm-viewer-spec div { display: flex; justify-content: space-between; gap: 10px; border-bottom: 1px dotted #eceff5; padding-bottom: 3px; }
.wm-viewer-spec dt { color: var(--portal-muted, #6b7280); }
.wm-viewer-spec dd { margin: 0; color: #1f2d50; font-variant-numeric: tabular-nums; }
.wm-viewer-parts { display: flex;""")

io.open(p, 'w', encoding='utf-8').write(s)
print('viewer params wired:', s.count('modelParams'), s.count('activePart.params'))
