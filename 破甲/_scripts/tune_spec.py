# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\WeaponViewer.vue'
s = io.open(p, encoding='utf-8').read()
s = s.replace(".wm-viewer-spec { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 6px 18px; margin: 0; padding: 0 14px 10px; font-size: 12px; }",
".wm-viewer-spec { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 5px 22px; margin: 0; padding: 12px 14px 12px; border-top: 1px solid #f1f3f8; font-size: 12.5px; }")
s = s.replace(".wm-viewer-spec div { display: flex; justify-content: space-between; gap: 10px; border-bottom: 1px dotted #eceff5; padding-bottom: 3px; }",
".wm-viewer-spec div { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; border-bottom: 1px dotted #eceff5; padding-bottom: 4px; white-space: nowrap; }")
s = s.replace(".wm-viewer-spec dd { margin: 0; color: #1f2d50; font-variant-numeric: tabular-nums; }",
".wm-viewer-spec dd { margin: 0; color: #1f2d50; font-variant-numeric: tabular-nums; text-align: right; overflow: hidden; text-overflow: ellipsis; }")
io.open(p, 'w', encoding='utf-8').write(s)
print('spec layout tuned')
