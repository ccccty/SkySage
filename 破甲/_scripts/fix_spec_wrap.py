# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\WeaponViewer.vue'
s = io.open(p, encoding='utf-8').read()
old_spec = '.wm-viewer-spec { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 5px 22px; margin: 0; padding: 12px 14px 12px; border-top: 1px solid #f1f3f8; font-size: 12.5px; }'
new_spec = '.wm-viewer-spec { display: grid; grid-template-columns: repeat(auto-fit, minmax(330px, 1fr)); gap: 6px 26px; margin: 0; padding: 12px 14px 12px; border-top: 1px solid #f1f3f8; font-size: 12.5px; }'
s = s.replace(old_spec, new_spec)
old_div = '.wm-viewer-spec div { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; border-bottom: 1px dotted #eceff5; padding-bottom: 4px; white-space: nowrap; }'
new_div = '.wm-viewer-spec div { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; border-bottom: 1px dotted #eceff5; padding-bottom: 4px; }'
s = s.replace(old_div, new_div)
old_dd = '.wm-viewer-spec dd { margin: 0; color: #1f2d50; font-variant-numeric: tabular-nums; text-align: right; overflow: hidden; text-overflow: ellipsis; }'
new_dd = '.wm-viewer-spec dd { margin: 0; color: #1f2d50; font-variant-numeric: tabular-nums; text-align: right; word-break: break-word; line-height: 1.45; }'
s = s.replace(old_dd, new_dd)
# dt 不收缩，让长值换行而不是把 label 挤掉
s = s.replace('.wm-viewer-spec dt { color: var(--portal-muted, #6b7280); }', '.wm-viewer-spec dt { flex: none; color: var(--portal-muted, #6b7280); }')
io.open(p, 'w', encoding='utf-8').write(s)
print('spec wrap fixed:', 'minmax(330px' in s, 'text-overflow: ellipsis; }' not in s.split('.wm-viewer-spec dd')[1][:200])