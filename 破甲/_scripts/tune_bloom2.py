# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\WeaponViewer.vue'
s = io.open(p, encoding='utf-8').read()
s = s.replace("renderer3.toneMappingExposure = 0.96;", "renderer3.toneMappingExposure = 0.92;")
s = s.replace("s.environmentIntensity = 0.55;", "s.environmentIntensity = 0.42;")
s = s.replace("const rim = new THREE.DirectionalLight(0xdfe9ff, 1.25);", "const rim = new THREE.DirectionalLight(0xdfe9ff, 0.85);")
s = s.replace("const bloom = new UnrealBloomPass(new THREE.Vector2(width, height), 0.16, 0.45, 1.02);",
              "const bloom = new UnrealBloomPass(new THREE.Vector2(width, height), 0.08, 0.3, 1.15);")
io.open(p, 'w', encoding='utf-8').write(s)
print('tuned2', '0.08, 0.3, 1.15' in s)
