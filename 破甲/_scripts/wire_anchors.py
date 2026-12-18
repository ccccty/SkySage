# -*- coding: utf-8 -*-
import io
p = r'D:\work\天穹谋断\apps\web\src\WeaponViewer.vue'
s = io.open(p, encoding='utf-8').read()

# 1) 状态
s = s.replace("const origins = new Map<string, THREE.Vector3>();",
"""const origins = new Map<string, THREE.Vector3>();
const partNodes = new Map<string, THREE.Object3D>();
const partCenters = new Map<string, THREE.Vector3>();
const anchorEls = ref<HTMLElement[]>([]);
const showAnchors = ref(true);

function setAnchor(el: unknown, i: number) {
  if (el) anchorEls.value[i] = el as HTMLElement;
}

function pickPart(part: Part) {
  const node = partNodes.get(part.key);
  if (!node) return;
  let mesh: THREE.Mesh | null = null;
  node.traverse(child => { if (!mesh && (child as THREE.Mesh).isMesh) mesh = child as THREE.Mesh; });
  highlight(mesh, part);
}""")

# 2) 初始化：收集部件节点与局部中心
s = s.replace("""    const box = new THREE.Box3().setFromObject(obj);""",
"""    obj.updateMatrixWorld(true);
    for (const part of parts.value) {
      const node = obj.getObjectByName(part.key);
      if (!node) continue;
      partNodes.set(part.key, node);
      const b = new THREE.Box3().setFromObject(node);
      const c = b.getCenter(new THREE.Vector3());
      node.worldToLocal(c);
      partCenters.set(part.key, c);
    }

    const box = new THREE.Box3().setFromObject(obj);""")

# 3) loop 里更新锚点
s = s.replace("""    const loop = () => {
      frame = requestAnimationFrame(loop);
      if (spinning.value && ctrl) ctrl.autoRotate = true; else if (ctrl) ctrl.autoRotate = false;
      if (ctrl) { ctrl.autoRotateSpeed = 0.9; ctrl.update(); }
      composer.render();
    };
    loop();""",
"""    const tmp = new THREE.Vector3();
    const updateAnchors = () => {
      const els = anchorEls.value;
      for (let i = 0; i < parts.value.length; i += 1) {
        const el = els[i];
        if (!el) continue;
        const part = parts.value[i];
        const node = partNodes.get(part.key);
        const c = partCenters.get(part.key);
        if (!node || !c) { el.style.opacity = '0'; continue; }
        tmp.copy(c);
        node.localToWorld(tmp);
        tmp.project(cam);
        const behind = tmp.z > 1;
        el.style.opacity = behind ? '0' : showAnchors.value ? '1' : '0';
        el.style.pointerEvents = behind || !showAnchors.value ? 'none' : 'auto';
        if (!behind) {
          const x = (tmp.x * 0.5 + 0.5) * width;
          const y = (-tmp.y * 0.5 + 0.5) * height;
          el.style.transform = 'translate3d(' + x.toFixed(1) + 'px,' + y.toFixed(1) + 'px,0) translate(-50%,-50%)';
        }
      }
    };

    const loop = () => {
      frame = requestAnimationFrame(loop);
      if (spinning.value && ctrl) ctrl.autoRotate = true; else if (ctrl) ctrl.autoRotate = false;
      if (ctrl) { ctrl.autoRotateSpeed = 0.9; ctrl.update(); }
      composer.render();
      updateAnchors();
    };
    loop();""")

# 4) 清理
s = s.replace("""  origins.clear(); parts.value = []; activePart.value = null;""",
"""  origins.clear(); partNodes.clear(); partCenters.clear();
  parts.value = []; activePart.value = null; anchorEls.value = [];""")

# 5) 模板
s = s.replace("""      <div ref="host" class="wm-viewer-canvas"></div>""",
"""      <div ref="host" class="wm-viewer-canvas"></div>
      <div class="wm-anchors">
        <button
          v-for="(p, i) in parts"
          :key="'anchor-' + p.key"
          :ref="el => setAnchor(el, i)"
          type="button"
          class="wm-anchor"
          :class="{ on: activePart?.key === p.key }"
          :style="{ borderColor: p.color || '#9aa7bd' }"
          :title="p.name"
          @click.stop="pickPart(p)"
        >{{ String(i + 1).padStart(2, '0') }}</button>
      </div>""")

# 6) 工具条加编号开关
s = s.replace("""        <button type="button" @click="reset" title="复位"><RotateCcw :size="14" /></button>""",
"""        <button type="button" :class="{ on: showAnchors }" @click="showAnchors = !showAnchors" title="显示/隐藏部件编号">01</button>
        <button type="button" @click="reset" title="复位"><RotateCcw :size="14" /></button>""")

# 7) 样式
s = s.replace(""".wm-viewer-mask {""",
""".wm-anchors { position: absolute; inset: 0; pointer-events: none; overflow: hidden; }
.wm-anchor { position: absolute; left: 0; top: 0; width: 24px; height: 24px; border-radius: 50%;
  display: grid; place-items: center; font-size: 10.5px; font-weight: 600; letter-spacing: .2px;
  color: #cdd8e8; background: rgba(8, 14, 24, .82); border: 1.5px solid #6b7c93;
  font-variant-numeric: tabular-nums; cursor: pointer; pointer-events: auto;
  transition: color .12s, background .12s, transform .12s; will-change: transform; }
.wm-anchor:hover { color: #fff; background: rgba(28, 63, 160, .92); border-color: #6f9bff; }
.wm-anchor.on { color: #fff; background: var(--portal-accent, #2254f4); border-color: #fff; }
.wm-viewer-tools button.on { border-color: var(--portal-accent, #2254f4); color: var(--portal-accent, #2254f4); background: var(--portal-tint, #eef2ff); font-size: 11px; font-weight: 600; }
.wm-viewer-mask {""")

io.open(p, 'w', encoding='utf-8').write(s)
print('anchors wired:', s.count('wm-anchor'), s.count('updateAnchors'))
