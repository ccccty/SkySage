# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\WeaponModels.vue'
s = io.open(p, encoding='utf-8').read()
# 1) 类型定义
s = s.replace("  docs_count: number; parts_count: number; top_parts: { code: string; name: string; docs: number }[];",
              "  docs_count: number; parts_count: number; top_parts: { code: string; name: string; docs: number }[];\n"
              "  category_level?: string; source_level?: string; summary?: string; service_year?: number | null; source_url?: string;")
# 2) state
s = s.replace("const facets = ref<{ category: Facet[]; country: Facet[] }>({ category: [], country: [] });",
              "const facets = ref<{ category: Facet[]; country: Facet[]; level: Facet[] }>({ category: [], country: [], level: [] });")
s = s.replace("const country = computed(() => props.params.get('country') || '');",
              "const country = computed(() => props.params.get('country') || '');\nconst level = computed(() => props.params.get('level') || '');")
s = s.replace("    country: overrides.country !== undefined ? overrides.country : country.value || undefined,",
              "    country: overrides.country !== undefined ? overrides.country : country.value || undefined,\n"
              "    level: overrides.level !== undefined ? overrides.level : level.value || undefined,")
s = s.replace("    if (country.value) params.set('country', country.value);",
              "    if (country.value) params.set('country', country.value);\n    if (level.value) params.set('level', level.value);")
s = s.replace("    facets.value = data.facets || { category: [], country: [] };",
              "    facets.value = data.facets || { category: [], country: [], level: [] };")
# 3) 模板：类别筛选行
s = s.replace("""      <div class="wm-facets">
        <div><span>类别</span>""",
"""      <div class="wm-facets">
        <div><span>类型</span><a :class="{ on: !level }" :href="listHref({ level: '' })">全部</a><a v-for="c in facets.level" :key="c.name" :class="{ on: level === c.name }" :href="listHref({ level: c.name })">{{ LEVEL_TXT[c.name] || c.name }}<em>{{ c.count }}</em></a></div>
        <div><span>类别</span>""")
# 4) 卡片加徽标与摘要
s = s.replace("""          <div class="wm-card-meta"><span v-if="item.category">{{ item.category }}</span><span v-if="item.country">{{ item.country }}</span></div>""",
"""          <div class="wm-card-meta"><span v-if="item.category">{{ item.category }}</span><span v-if="item.country">{{ item.country }}</span><em v-if="item.source_level" class="wm-src" :class="'lv-' + item.source_level">{{ SRC_TXT[item.source_level] }}</em></div>
          <p v-if="item.summary" class="wm-card-sum">{{ item.summary }}</p>""")
# 5) 常量与样式
s = s.replace("function listHref(overrides: Record<string, string | undefined> = {}) {",
"""const LEVEL_TXT: Record<string, string> = { missile: '导弹', aircraft: '飞机', ship: '舰船', tank: '坦克', other: '其他' };
const SRC_TXT: Record<string, string> = { high: '权威源', medium: '公开源', low: '参考源' };

function listHref(overrides: Record<string, string | undefined> = {}) {""")
s = s.replace(".wm-card-parts { display: flex;",
""".wm-src { font-style: normal; padding: 0 5px; border-radius: 3px; font-size: 11px; line-height: 15px; }
.wm-src.lv-high { background: #e8f2ff; color: #1b5fbf; }
.wm-src.lv-medium { background: #eef1f5; color: #5b6478; }
.wm-src.lv-low { background: #f5f0e6; color: #8a6d3b; }
.wm-card-sum { margin: 7px 0 0; font-size: 12px; color: #5b6478; line-height: 1.55; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.wm-card-parts { display: flex;""")
io.open(p, 'w', encoding='utf-8').write(s)
print('catalog ui patched:', s.count('LEVEL_TXT'), s.count('wm-card-sum'), s.count('facets.level'))