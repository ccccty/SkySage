# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\WeaponModels.vue'
s = io.open(p, encoding='utf-8').read()
# 详情 hero 下加摘要与信源
s = s.replace("""            <div class="wm-hero-meta">""",
"""            <p v-if="detail.summary" class="wm-hero-sum">{{ detail.summary }}</p>
            <div class="wm-hero-meta">""")
s = s.replace("""              <span>技术环节 {{ detail.parts_count }} 个</span>""",
"""              <span>技术环节 {{ detail.parts_count }} 个</span>
              <span v-if="detail.service_year">服役 {{ detail.service_year }}</span>
              <a v-if="detail.source_url" :href="detail.source_url" target="_blank" rel="noopener noreferrer" class="wm-hero-src">信源 {{ SRC_TXT[detail.source_level || ''] || '公开' }} ↗</a>""")
s = s.replace(".wm-hero-meta { display: flex;",
""".wm-hero-sum { margin: 0 0 10px; font-size: 13px; color: #4b5563; line-height: 1.7; max-width: 900px; }
.wm-hero-src { color: var(--portal-accent, #2254f4); text-decoration: none; }
.wm-hero-src:hover { text-decoration: underline; }
.wm-hero-meta { display: flex;""")
io.open(p, 'w', encoding='utf-8').write(s)
print('detail summary added:', s.count('wm-hero-sum'), s.count('wm-hero-src'))