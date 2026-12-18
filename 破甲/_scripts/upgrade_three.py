# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\WeaponViewer.vue'
s = io.open(p, encoding='utf-8').read()

# 1) 追加 import
s = s.replace(
"import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';",
"""import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { SMAAPass } from 'three/addons/postprocessing/SMAAPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';""")

# 2) 状态：composer
s = s.replace("const root = shallowRef<THREE.Object3D>();",
"""const root = shallowRef<THREE.Object3D>();
const composerRef = shallowRef<EffectComposer>();""")

# 3) 渲染器 + 环境 + 后期
old = """    const s = new THREE.Scene();
    s.background = new THREE.Color('#070b14');
    const cam = new THREE.PerspectiveCamera(38, width / height, 0.1, 5000);
    const renderer3 = new THREE.WebGLRenderer({ antialias: true });
    renderer3.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    renderer3.setSize(width, height);
    el.appendChild(renderer3.domElement);

    s.add(new THREE.AmbientLight(0xffffff, 0.75));
    const key = new THREE.DirectionalLight(0xffffff, 2.2); key.position.set(6, 8, 10); s.add(key);
    const fill = new THREE.DirectionalLight(0x88aaff, 0.9); fill.position.set(-8, -3, 4); s.add(fill);
    const rim = new THREE.DirectionalLight(0xffffff, 1.1); rim.position.set(-4, 6, -10); s.add(rim);"""
new = """    const s = new THREE.Scene();
    const cam = new THREE.PerspectiveCamera(38, width / height, 0.1, 5000);
    const renderer3 = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer3.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    renderer3.setSize(width, height);
    renderer3.toneMapping = THREE.ACESFilmicToneMapping;
    renderer3.toneMappingExposure = 1.06;
    renderer3.outputColorSpace = THREE.SRGBColorSpace;
    el.appendChild(renderer3.domElement);

    // 背景：深蓝径向渐变，避免纯黑吃掉暗部
    const bgCanvas = document.createElement('canvas');
    bgCanvas.width = 512; bgCanvas.height = 512;
    const bgCtx = bgCanvas.getContext('2d');
    if (bgCtx) {
      const grad = bgCtx.createRadialGradient(256, 232, 30, 256, 256, 380);
      grad.addColorStop(0, '#131c2e');
      grad.addColorStop(0.55, '#0b1220');
      grad.addColorStop(1, '#05080f');
      bgCtx.fillStyle = grad;
      bgCtx.fillRect(0, 0, 512, 512);
    }
    const bgTex = new THREE.CanvasTexture(bgCanvas);
    bgTex.colorSpace = THREE.SRGBColorSpace;
    s.background = bgTex;

    // PBR 环境反射（RoomEnvironment + PMREM），金属才有真实高光
    const pmrem = new THREE.PMREMGenerator(renderer3);
    const envRT = pmrem.fromScene(new RoomEnvironment(), 0.04);
    s.environment = envRT.texture;
    s.environmentIntensity = 0.55;

    s.add(new THREE.AmbientLight(0xffffff, 0.35));
    const key = new THREE.DirectionalLight(0xffffff, 2.6); key.position.set(6, 8, 10); s.add(key);
    const fill = new THREE.DirectionalLight(0x9ab8ff, 0.85); fill.position.set(-8, -3, 4); s.add(fill);
    const rim = new THREE.DirectionalLight(0xdfe9ff, 1.9); rim.position.set(-5, 5, -11); s.add(rim);
    const rim2 = new THREE.DirectionalLight(0xffffff, 0.9); rim2.position.set(4, -4, -8); s.add(rim2);"""
if old in s:
    s = s.replace(old, new)
    print('renderer block replaced')
else:
    print('renderer anchor miss')

# 4) 材质增强
s = s.replace("        if (mat) { mat.envMapIntensity = 0.6; }",
"""        if (mat) {
          mat.envMapIntensity = 1.15;
          if (mat.metalness !== undefined && mat.metalness > 0.5) mat.roughness = Math.max(0.16, (mat.roughness ?? 0.35) * 0.82);
          mat.needsUpdate = true;
        }""")

# 5) composer 与 loop
s = s.replace("""    const ctrl = new OrbitControls(cam, renderer3.domElement);""",
"""    const composer = new EffectComposer(renderer3);
    composer.addPass(new RenderPass(s, cam));
    const bloom = new UnrealBloomPass(new THREE.Vector2(width, height), 0.34, 0.72, 0.86);
    composer.addPass(bloom);
    const smaa = new SMAAPass(width, height);
    composer.addPass(smaa);
    composer.addPass(new OutputPass());
    composer.setSize(width, height);
    composerRef.value = composer;

    const ctrl = new OrbitControls(cam, renderer3.domElement);""")

s = s.replace("      renderer3.render(s, cam);", "      composer.render();")

# 6) 卸载清理
s = s.replace("""  controls.value?.dispose();
  renderer.value?.dispose();""",
"""  controls.value?.dispose();
  composerRef.value?.dispose();
  renderer.value?.dispose();""")

io.open(p, 'w', encoding='utf-8').write(s)
print('three pipeline upgraded:', 'UnrealBloomPass' in s, 'PMREMGenerator' in s, 'composer.render()' in s)
