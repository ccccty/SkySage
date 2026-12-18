# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\WeaponModels.vue'
s = io.open(p, encoding='utf-8').read()

# 1) 类型与状态
s = s.replace("  category_level?: string; source_level?: string; summary?: string; service_year?: number | null; source_url?: string;",
              "  category_level?: string; source_level?: string; summary?: string; service_year?: number | null; source_url?: string; model_key?: string | null;")
s = s.replace("const facets = ref<{ category: Facet[]; country: Facet[]; level: Facet[] }>({ category: [], country: [], level: [] });",
              "const facets = ref<{ category: Facet[]; country: Facet[]; level: Facet[]; modeled?: number }>({ category: [], country: [], level: [] });")
s = s.replace("const level = computed(() => props.params.get('level') || '');",
              "const level = computed(() => props.params.get('level') || '');\nconst hasModel = computed(() => props.params.get('has_model') === '1');")

# 2) listHref 支持 has_model
s = s.replace("    level: overrides.level !== undefined ? overrides.level : level.value || undefined,",
              "    level: overrides.level !== undefined ? overrides.level : level.value || undefined,\n    has_model: overrides.has_model !== undefined ? overrides.has_model : (hasModel.value ? '1' : undefined),")
s = s.replace("    if (level.value) params.set('level', level.value);",
              "    if (level.value) params.set('level', level.value);\n    if (hasModel.value) params.set('has_model', '1');")
s = s.replace("    facets.value = data.facets || { category: [], country: [], level: [] };",
              "    facets.value = data.facets || { category: [], country: [], level: [] };")

# 3) 类型行加 chip
old_row = '<div><span>类型</span><a :class="{ on: !level }" :href="listHref({ level: \'\' })">全部</a>'
new_row = ('<div><span>类型</span><a :class="{ on: !level && !hasModel }" :href="listHref({ level: \'\', has_model: \'\' })">全部</a>'
           '<a :class="{ on: hasModel }" :href="listHref({ has_model: hasModel ? \'\' : \'1\' })">有三维模型<em>{{ facets.modeled || 0 }}</em></a>')
if old_row in s:
    s = s.replace(old_row, new_row)
    print('filter chip added')

# 4) 卡片徽标
s = s.replace('<div class="wm-card-head"><Shield :size="16" /><strong>{{ item.name }}</strong></div>',
              '<div class="wm-card-head"><Shield :size="16" /><strong>{{ item.name }}</strong><em v-if="item.model_key" class="wm-3d">三维</em></div>')
s = s.replace(".wm-src { font-style: normal;",
              ".wm-3d { margin-left: auto; font-style: normal; font-size: 10.5px; line-height: 15px; padding: 0 5px; border-radius: 3px; background: #e8f2ff; color: #1b5fbf; letter-spacing: .3px; }\n.wm-src { font-style: normal;")
io.open(p, 'w', encoding='utf-8').write(s)
print('ui patched:', 'wm-3d' in s, 'hasModel' in s)