# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\WeaponModels.vue'
s = io.open(p, encoding='utf-8').read()

if 'part_params' not in s:
    s = s.replace("  parts: WeaponPart[]; params: WeaponParam[]; news: IntelRow[]; docs: DocRow[]; model_key?: string;",
"""  parts: WeaponPart[]; params: WeaponParam[]; news: IntelRow[]; docs: DocRow[]; model_key?: string;
  part_params?: { key: string; name: string; params: { name: string; value: string; unit?: string; source_type?: string }[] }[];""")
    s = s.replace("""            <section class="portal-card wm-panel">
              <header><h2>相关情报</h2></header>""",
"""            <section v-if="detail.part_params && detail.part_params.length" class="portal-card wm-panel">
              <header><h2>部件参数</h2><small>公开资料</small></header>
              <div class="wm-pp">
                <div v-for="g in detail.part_params" :key="g.key" class="wm-pp-group">
                  <strong>{{ g.name }}</strong>
                  <p v-for="pp in g.params" :key="pp.name"><span>{{ pp.name }}</span><b>{{ pp.value }}{{ pp.unit ? ' ' + pp.unit : '' }}</b></p>
                </div>
              </div>
            </section>
            <section class="portal-card wm-panel">
              <header><h2>相关情报</h2></header>""")
    s = s.replace(""".wm-params dd { margin: 0; color: #1f2d50; }""",
""".wm-params dd { margin: 0; color: #1f2d50; }
.wm-pp { padding: 6px 14px 12px; max-height: 420px; overflow-y: auto; }
.wm-pp-group { padding: 8px 0; border-bottom: 1px dotted #eceff5; }
.wm-pp-group:last-child { border-bottom: 0; }
.wm-pp-group strong { display: block; font-size: 12.5px; color: #1f2d50; margin-bottom: 4px; }
.wm-pp-group p { display: flex; justify-content: space-between; gap: 10px; margin: 2px 0; font-size: 12px; color: var(--portal-muted, #6b7280); }
.wm-pp-group p b { font-weight: 500; color: #33415c; text-align: right; }""")
    io.open(p, 'w', encoding='utf-8').write(s)
    print('part params panel added', s.count('part_params'))
else:
    print('already present')
