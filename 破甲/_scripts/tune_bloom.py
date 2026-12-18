# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\WeaponViewer.vue'
s = io.open(p, encoding='utf-8').read()
s = s.replace("renderer3.toneMappingExposure = 1.06;", "renderer3.toneMappingExposure = 0.96;")
s = s.replace("const rim = new THREE.DirectionalLight(0xdfe9ff, 1.9);", "const rim = new THREE.DirectionalLight(0xdfe9ff, 1.25);")
s = s.replace("const bloom = new UnrealBloomPass(new THREE.Vector2(width, height), 0.34, 0.72, 0.86);",
              "const bloom = new UnrealBloomPass(new THREE.Vector2(width, height), 0.16, 0.45, 1.02);")
io.open(p, 'w', encoding='utf-8').write(s)
print('tuned', '0.16, 0.45, 1.02' in s)
