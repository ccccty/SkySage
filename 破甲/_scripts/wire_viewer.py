# -*- coding: utf-8 -*-
import io
# 1) 后端：detail 返回 model_key
p1 = r'D:\work\天穹谋断\backend\weapons.py'
s1 = io.open(p1, encoding='utf-8').read()
if 'model_key' not in s1:
    s1 = s1.replace("""@router.get('/{model_id}')
def detail(model_id: str):""",
"""VIEWER_KEYS = (
    ('THAAD', 'thaad'), ('Tomahawk', 'tomahawk'), ('S-400', 's400_48n6'), ('S-300', 's400_48n6'),
    ('Iskander', 'iskander'), ('Kinzhal', 'iskander'), ('匕首', 'iskander'), ('伊斯坎德尔', 'iskander'),
)

def _viewer_key(name: str) -> str:
    for token, key in VIEWER_KEYS:
        if token in (name or ''):
            return key
    return ''

@router.get('/{model_id}')
def detail(model_id: str):""")
    s1 = s1.replace("""        'eqs': meta.get('eqs') or [], 'parts': parts, 'params': params, 'news': news, 'docs': docs,""",
"""        'eqs': meta.get('eqs') or [], 'parts': parts, 'params': params, 'news': news, 'docs': docs,
        'model_key': _viewer_key(row['name']),""")
    io.open(p1, 'w', encoding='utf-8').write(s1)
    print('backend model_key added')

# 2) 前端：详情页挂查看器
p2 = r'D:\work\天穹谋断\apps\web\src\WeaponModels.vue'
v = io.open(p2, encoding='utf-8').read()
if 'WeaponViewer' not in v:
    v = v.replace("import { pageUrl } from './portalRoutes';", "import { pageUrl } from './portalRoutes';\nimport WeaponViewer from './WeaponViewer.vue';")
    v = v.replace("  parts: WeaponPart[]; params: WeaponParam[]; news: IntelRow[]; docs: DocRow[];",
                  "  parts: WeaponPart[]; params: WeaponParam[]; news: IntelRow[]; docs: DocRow[]; model_key?: string;")
    v = v.replace("""        <div class="wm-columns">""",
"""        <WeaponViewer v-if="detail.model_key" :model-key="detail.model_key" :label="detail.name" />

        <div class="wm-columns">""")
    io.open(p2, 'w', encoding='utf-8').write(v)
    print('frontend viewer mounted:', v.count('WeaponViewer'))
