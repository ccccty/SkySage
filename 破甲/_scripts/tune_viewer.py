# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\WeaponViewer.vue'
s = io.open(p, encoding='utf-8').read()
s = s.replace("""    const radius = Math.max(size.x, size.y, size.z) * 1.15;
    cam.position.set(radius * 1.35, radius * 0.55, radius * 1.45);""",
"""    const longest = Math.max(size.x, size.y, size.z);
    const radius = longest * 1.15;
    cam.position.set(longest * 0.92, longest * 0.34, longest * 1.02);""")
s = s.replace(".wm-viewer-canvas { width: 100%; height: 420px; }", ".wm-viewer-canvas { width: 100%; height: 460px; }")
io.open(p, 'w', encoding='utf-8').write(s)
print('camera tuned', 'longest' in s)
