<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue';
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { SMAAPass } from 'three/addons/postprocessing/SMAAPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { Boxes, RotateCcw, Play, Pause } from 'lucide-vue-next';

interface PartParam { name: string; value: string | number; unit?: string }
interface Part { key: string; name: string; offset: number[]; color?: string; note?: string; params?: PartParam[] }
interface ModelParam { name: string; value: string | number; unit?: string }
interface ModelCredit { author?: string; license?: string; source_url?: string; title?: string; faces?: string | number }

const props = defineProps<{ modelKey?: string; label?: string; src?: string; category?: string; credit?: ModelCredit | null }>();

const host = ref<HTMLDivElement>();
const loading = ref(true);
const error = ref('');
const exploded = ref(0);
const spinning = ref(true);
const activePart = ref<Part | null>(null);
const parts = ref<Part[]>([]);
const modelParams = ref<ModelParam[]>([]);

function fmt(v: string | number | undefined, unit?: string) {
  if (v === undefined || v === null || v === '') return '';
  return unit ? v + ' ' + unit : String(v);
}

const scene = shallowRef<THREE.Scene>();
const camera = shallowRef<THREE.PerspectiveCamera>();
const renderer = shallowRef<THREE.WebGLRenderer>();
const controls = shallowRef<OrbitControls>();
const root = shallowRef<THREE.Object3D>();
const composerRef = shallowRef<EffectComposer>();
const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
const origins = new Map<string, THREE.Vector3>();
const partNodes = new Map<string, THREE.Object3D>();
const partCenters = new Map<string, THREE.Vector3>();
const anchorEls = ref<HTMLElement[]>([]);
const showAnchors = ref(true);
const flip = ref(false);
const assembling = ref(false);

function setAnchor(el: unknown, i: number) {
  if (el) anchorEls.value[i] = el as HTMLElement;
}

function pickPart(part: Part) {
  const node = partNodes.get(part.key);
  if (!node) return;
  let mesh: THREE.Mesh | null = null;
  node.traverse(child => { if (!mesh && (child as THREE.Mesh).isMesh) mesh = child as THREE.Mesh; });
  highlight(mesh, part);
}
let frame = 0;
let highlighted: THREE.Mesh | null = null;

function baseUrl(key: string) { return '/models/' + key + '/'; }

type ZonePart = { key: string; name: string; note: string; color: string; offset: [number, number, number]; params: { name: string; value: string }[] };

const FAMILY: Record<string, string[]> = {
  tank: ['坦克', '装甲', '自行', '步兵战车', '主战'],
  rocket: ['火箭炮', '多管', '火炮', '榴弹', '迫击'],
  air: ['战斗机', '轰炸机', '攻击机', '运输机', '教练机', '预警机', '直升机', '飞机'],
  uav: ['无人机', '无人艇'],
  ship: ['舰', '潜', '航母', '护卫', '驱逐'],
};

const ZONES: Record<string, { key: string; name: string; note: string }[]> = {
  tank: [
    { key: 'turret', name: '炮塔与武器', note: '车体上方的旋转炮塔，承载主炮、观瞄与烟幕发射器。' },
    { key: 'hull_front', name: '车体前段', note: '首上装甲与驾驶区，正面防护的主要承力段。' },
    { key: 'hull_mid', name: '车体中段', note: '战斗舱与弹药架所在的中部车体。' },
    { key: 'hull_rear', name: '动力舱', note: '发动机、传动与排气系统所在的尾部车体。' },
    { key: 'track_left', name: '左侧行动装置', note: '履带、负重轮与悬挂，决定越野与转向。' },
    { key: 'track_right', name: '右侧行动装置', note: '右侧履带与负重轮，与左履带差速实现转向。' },
  ],
  rocket: [
    { key: 'launcher', name: '发射装置', note: '定向器/发射箱与随动机构，决定射界与再装填方式。' },
    { key: 'cab', name: '驾驶与操控舱', note: '驾驶室与火控操作位，行军与放列状态在此切换。' },
    { key: 'chassis', name: '底盘车架', note: '承载发射装置与弹药的车体主结构。' },
    { key: 'wheels', name: '行动与支撑', note: '车轮、支腿与悬挂，放列时提供稳定支撑。' },
  ],
  air: [
    { key: 'nose', name: '机头段', note: '雷达罩、空速管与前置航电，影响气动与探测。' },
    { key: 'cockpit', name: '座舱段', note: '座舱盖、座椅与显控，飞行员作业区。' },
    { key: 'wing_left', name: '左机翼', note: '主承力翼面与挂点，决定升力与挂载。' },
    { key: 'wing_right', name: '右机翼', note: '右主翼与挂点，与左翼共同配平。' },
    { key: 'fuselage', name: '机身中段', note: '机身主结构、油箱与设备舱。' },
    { key: 'tail', name: '尾段与动力', note: '垂尾、平尾与发动机喷口所在尾段。' },
  ],
  uav: [
    { key: 'nose', name: '机头与载荷', note: '光电/合成孔径载荷与前置航电。' },
    { key: 'wing_left', name: '左翼', note: '长航时翼面，外侧常设翼梢小翼。' },
    { key: 'wing_right', name: '右翼', note: '右翼面与挂点。' },
    { key: 'fuselage', name: '机身', note: '任务设备舱与燃油舱。' },
    { key: 'tail', name: '尾段与推进', note: '尾翼与螺旋桨/喷口。' },
  ],
  ship: [
    { key: 'bow', name: '舰艏段', note: '首部声呐、锚机与首部结构。' },
    { key: 'superstructure', name: '上层建筑', note: '舰桥、雷达与指挥部位。' },
    { key: 'midship', name: '舯部', note: '主船体与动力舱段。' },
    { key: 'stern', name: '舰艉段', note: '推进、机库或飞行甲板所在尾段。' },
  ],
  other: [
    { key: 'front', name: '前段', note: '沿长轴的前段结构。' },
    { key: 'mid', name: '中段', note: '沿长轴的中段结构。' },
    { key: 'rear', name: '后段', note: '沿长轴的后段结构。' },
    { key: 'left', name: '左侧', note: '宽度方向的左侧部件。' },
    { key: 'right', name: '右侧', note: '宽度方向的右侧部件。' },
    { key: 'top', name: '上部', note: '高度方向的上部部件。' },
  ],
};

function family(category?: string): string {
  const text = String(category || '');
  for (const [key, words] of Object.entries(FAMILY)) {
    if (words.some(word => text.includes(word))) return key;
  }
  return 'other';
}

function zoneFor(familyKey: string, x: number, y: number, z: number): string {
  // x: 宽度(-1..1)，y: 高度(0..1)，z: 长轴(0 前 .. 1 后)
  const ax = Math.abs(x);
  if (familyKey === 'tank') {
    if (y > 0.58) return 'turret';
    if (ax > 0.62 && y < 0.5) return x < 0 ? 'track_left' : 'track_right';
    if (z < 0.3) return 'hull_front';
    if (z > 0.72) return 'hull_rear';
    return 'hull_mid';
  }
  if (familyKey === 'rocket') {
    if (y > 0.52 && z < 0.68) return 'launcher';
    if (z < 0.32) return 'cab';
    if (y < 0.28) return ax > 0.55 ? 'wheels' : 'chassis';
    return 'chassis';
  }
  if (familyKey === 'air' || familyKey === 'uav') {
    if (ax > 0.42 && z > 0.25 && z < 0.72) return x < 0 ? 'wing_left' : 'wing_right';
    if (z < 0.22) return 'nose';
    if (z < 0.4 && y > 0.35 && ax < 0.35) return 'cockpit';
    if (z > 0.74) return 'tail';
    return 'fuselage';
  }
  if (familyKey === 'ship') {
    if (z < 0.2) return 'bow';
    if (y > 0.55 && z < 0.62) return 'superstructure';
    if (z > 0.8) return 'stern';
    return 'midship';
  }
  if (z < 0.35) return 'front';
  if (z > 0.72) return 'rear';
  if (y > 0.68) return 'top';
  if (ax > 0.6) return x < 0 ? 'left' : 'right';
  return 'mid';
}

const PALETTE = ['#5eead4', '#93c5fd', '#fca5a5', '#fcd34d', '#c4b5fd', '#86efac', '#f9a8d4'];

function gboxCenter(box?: THREE.Box3): THREE.Vector3 | null {
  return box && !box.isEmpty() ? box.getCenter(new THREE.Vector3()) : null;
}

function buildZones(obj: THREE.Object3D): ZonePart[] {
  obj.updateMatrixWorld(true);
  // 只统计可见网格：展柜/底板已被上层隐藏，不能再参与分区与包围盒，否则整机取景被罩壳带偏
  const meshes: THREE.Mesh[] = [];
  obj.traverse(child => { if ((child as THREE.Mesh).isMesh && child.visible) meshes.push(child as THREE.Mesh); });
  const box = new THREE.Box3();
  for (const mesh of meshes) box.union(new THREE.Box3().setFromObject(mesh));
  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  const longest = Math.max(size.x, size.y, size.z) || 1;
  const horizontal = size.x >= size.z ? 'x' : 'z';
  const familyKey = family(props.category);
  const template = ZONES[familyKey] || ZONES.other;
  const buckets = new Map<string, THREE.Mesh[]>();
  const bounds = new Map<string, THREE.Box3>();
  for (const mesh of meshes) {
    const geometry = mesh.geometry as THREE.BufferGeometry;
    const position = geometry.getAttribute('position');
    if (!position) continue;
    const index = geometry.getIndex();
    const triangleCount = index ? index.count / 3 : position.count / 3;
    const groups = new Map<string, number[]>();
    const world = new THREE.Matrix4().copy(mesh.matrixWorld);
    const v = new THREE.Vector3();
    for (let t = 0; t < triangleCount; t += 1) {
      let cx = 0, cy = 0, cz = 0;
      for (let k = 0; k < 3; k += 1) {
        const i = index ? index.getX(t * 3 + k) : t * 3 + k;
        v.fromBufferAttribute(position, i).applyMatrix4(world);
        cx += v.x; cy += v.y; cz += v.z;
      }
      cx /= 3; cy /= 3; cz /= 3;
      const nx = size.x ? ((cx - center.x) / (size.x / 2)) : 0;
      const ny = size.y ? (cy - box.min.y) / size.y : 0;
      const nzRaw = horizontal === 'x' ? ((cx - box.min.x) / (size.x || 1)) : ((cz - box.min.z) / (size.z || 1));
      const nz = flip.value ? 1 - nzRaw : nzRaw;
      const zone = zoneFor(familyKey, nx, ny, nz);
      if (!groups.has(zone)) groups.set(zone, []);
      const target = groups.get(zone)!;
      if (index) target.push(index.getX(t * 3), index.getX(t * 3 + 1), index.getX(t * 3 + 2));
      else target.push(t * 3, t * 3 + 1, t * 3 + 2);
    }
    for (const [zone, indices] of groups) {
      const zoneBox = bounds.get(zone) || new THREE.Box3();
      const pv = new THREE.Vector3();
      for (const indexValue of indices) {
        pv.fromBufferAttribute(position, indexValue).applyMatrix4(world);
        zoneBox.expandByPoint(pv);
      }
      bounds.set(zone, zoneBox);
      const sub = new THREE.BufferGeometry();
      for (const name of Object.keys(geometry.attributes)) sub.setAttribute(name, geometry.attributes[name]);
      sub.setIndex(indices);
      const clone = new THREE.Mesh(sub, mesh.material);
      clone.position.copy(mesh.position);
      clone.quaternion.copy(mesh.quaternion);
      clone.scale.copy(mesh.scale);
      clone.name = 'z_' + zone;
      mesh.parent?.add(clone);
      if (!buckets.has(zone)) buckets.set(zone, []);
      buckets.get(zone)!.push(clone);
    }
    mesh.visible = false;
  }
  const parts: ZonePart[] = [];
  let paletteIndex = 0;
  for (const item of template) {
    const members = buckets.get(item.key);
    if (!members || !members.length) continue;
    const group = new THREE.Group();
    group.name = item.key;
    obj.add(group);
    for (const mesh of members) group.attach(mesh);
    const gbox = bounds.get(item.key) || new THREE.Box3().setFromObject(group);
    const gcenter = gbox.getCenter(new THREE.Vector3());
    const dir = gcenter.clone().sub(center);
    if (dir.lengthSq() < 1e-6) dir.set(0, 1, 0);
    dir.normalize().multiplyScalar(longest * (familyKey === 'tank' ? 0.58 : 0.72));
    const span = gbox.getSize(new THREE.Vector3());
    group.userData.center = gcenter.clone();
    parts.push({
      key: item.key, name: item.name, note: item.note,
      color: PALETTE[paletteIndex % PALETTE.length],
      offset: [dir.x, dir.y, dir.z],
      params: [{ name: '占长轴', value: Math.round(Math.max(span.x, span.y, span.z) / longest * 100) + '%' }],
    });
    paletteIndex += 1;
  }
  return parts;
}

function assemble() {
  assembling.value = true;
  const start = exploded.value;
  const startedAt = performance.now();
  const tick = () => {
    const t = Math.min(1, (performance.now() - startedAt) / 1200);
    exploded.value = Math.round(start * (1 - t));
    if (t < 1) requestAnimationFrame(tick);
    else assembling.value = false;
  };
  requestAnimationFrame(tick);
}
function creditLine(): string {
  const c = props.credit;
  if (!c) return '';
  const parts = [c.author ? '作者 ' + c.author : '', c.license || ''].filter(Boolean);
  return parts.join(' · ');
}

function applyExplode(t: number) {
  const node = root.value;
  if (!node) return;
  const byKey = new Map(parts.value.map(p => [p.key, p.offset]));
  node.traverse(obj => {
    const off = byKey.get(obj.name);
    const origin = origins.get(obj.name);
    if (!off || !origin) return;
    obj.position.set(origin.x + off[0] * t, origin.y + off[1] * t, origin.z + off[2] * t);
  });
}

function highlight(mesh: THREE.Mesh | null, part: Part | null) {
  if (highlighted) {
    const mat = highlighted.material as THREE.MeshStandardMaterial;
    if (mat && mat.emissive) mat.emissive.setHex(0x000000);
  }
  highlighted = mesh;
  activePart.value = part;
  if (mesh) {
    const mat = mesh.material as THREE.MeshStandardMaterial;
    if (mat && mat.emissive) mat.emissive.setHex(0x1c3fa0);
  }
}

function onPointerDown(event: PointerEvent) {
  const el = renderer.value?.domElement;
  const cam = camera.value;
  if (!el || !cam || !root.value) return;
  const rect = el.getBoundingClientRect();
  pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
  pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
  raycaster.setFromCamera(pointer, cam);
  const hits = raycaster.intersectObjects(root.value.children, true);
  if (!hits.length) { highlight(null, null); return; }
  let node: THREE.Object3D | null = hits[0].object;
  while (node && !parts.value.some(p => p.key === node!.name)) node = node.parent;
  if (!node) { highlight(null, null); return; }
  const part = parts.value.find(p => p.key === node!.name) || null;
  highlight(hits[0].object as THREE.Mesh, part);
}

async function boot() {
  const el = host.value;
  if (!el) return;
  loading.value = true; error.value = '';
  try {
    const external = Boolean(props.src);
    const source = external ? String(props.src) : baseUrl(String(props.modelKey)) + 'model.glb';
    const glb = await fetch(source).then(r => {
      if (!r.ok) throw new Error('模型未就绪');
      return r.arrayBuffer();
    });
    if (external) {
      parts.value = []; modelParams.value = [];
    } else {
      const [meta, spec] = await Promise.all([
        fetch(baseUrl(String(props.modelKey)) + 'parts.json').then(r => r.ok ? r.json() : []).catch(() => []),
        fetch(baseUrl(String(props.modelKey)) + 'model.json').then(r => r.ok ? r.json() : null).catch(() => null),
      ]);
      if (Array.isArray(meta)) { parts.value = meta; modelParams.value = []; }
      else { parts.value = meta.parts || []; modelParams.value = meta.model?.params || []; }
      if (!modelParams.value.length && spec && Array.isArray(spec.params)) modelParams.value = spec.params;
    }

    const width = el.clientWidth || 640;
    const height = el.clientHeight || 420;
    const s = new THREE.Scene();
    const cam = new THREE.PerspectiveCamera(38, width / height, 0.1, 5000);
    const renderer3 = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer3.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    renderer3.setSize(width, height);
    renderer3.toneMapping = THREE.ACESFilmicToneMapping;
    renderer3.toneMappingExposure = 0.92;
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
    s.environmentIntensity = 0.42;

    s.add(new THREE.AmbientLight(0xffffff, 0.35));
    const key = new THREE.DirectionalLight(0xffffff, 2.6); key.position.set(6, 8, 10); s.add(key);
    const fill = new THREE.DirectionalLight(0x9ab8ff, 0.85); fill.position.set(-8, -3, 4); s.add(fill);
    const rim = new THREE.DirectionalLight(0xdfe9ff, 0.85); rim.position.set(-5, 5, -11); s.add(rim);
    const rim2 = new THREE.DirectionalLight(0xffffff, 0.9); rim2.position.set(4, -4, -8); s.add(rim2);

    const loader = new GLTFLoader();
    loader.setMeshoptDecoder(MeshoptDecoder);
    const gltf = await loader.parseAsync(glb, '');
    const obj = gltf.scene;
    obj.updateMatrixWorld(true);

    // 外部 Sketchfab 模型常带展示玻璃罩与舞台底板：透射材质、超低面数的大平面会挡住本体，
    // 这里先隐藏（罩子）或从取景盒里剔除（底板），否则整机缩成一个点或糊成一团白。
    type MeshInfo = { mesh: THREE.Mesh; diag: number; verts: number; box: THREE.Box3 };
    const meshInfos: MeshInfo[] = [];
    obj.traverse(child => {
      if (!(child as THREE.Mesh).isMesh) return;
      const mesh = child as THREE.Mesh;
      const mats = (Array.isArray(mesh.material) ? mesh.material : [mesh.material]) as any[];
      const glass = mats.length > 0 && mats.every(m => m && (((m.transmission ?? 0) > 0.4) || (m.opacity ?? 1) < 0.06));
      const box = new THREE.Box3().setFromObject(mesh);
      const diag = box.getSize(new THREE.Vector3()).length();
      const attr = (mesh.geometry as THREE.BufferGeometry | undefined)?.attributes?.position;
      const verts = attr ? attr.count : 0;
      origins.set(child.name, child.position.clone());
      if (glass) { mesh.visible = false; return; }
      meshInfos.push({ mesh, diag, verts, box });
    });


    // 材质：环境反射与「假透明」修正。Sketchfab 常把完全不透明的材质标成 BLEND，
    // 透明排序会让整机发白、边缘发光；没有 alphaMap 与透射时按不透明处理。
    for (const info of meshInfos) {
      if (!info.mesh.visible) continue;
      const mat = info.mesh.material as THREE.MeshStandardMaterial;
      if (!mat) continue;
      mat.envMapIntensity = 1.15;
      if (mat.metalness !== undefined && mat.metalness > 0.5) mat.roughness = Math.max(0.16, (mat.roughness ?? 0.35) * 0.82);
      const anyMat = mat as any;
      // 无贴图的「素模」（Sketchfab 上大量 clay 模型）金属度偏高时会被环境反射糊成一片白，
      // 降金属度、提粗糙度，才看得清结构。
      // 有些导出把 emissiveFactor 写成纯白却没有发光贴图，整机像自带光源一样糊成白色
      if (anyMat.emissive && !anyMat.emissiveMap && anyMat.emissive.getHex() === 0xffffff) {
        anyMat.emissive.setHex(0x000000);
      }
      if (!anyMat.map && !anyMat.baseColorTexture) {
        if (mat.metalness !== undefined) mat.metalness = Math.min(mat.metalness, 0.12);
        mat.roughness = Math.max(mat.roughness ?? 0.7, 0.55);
        // 纯白素模在强光+泛光下会过曝，压到浅灰才看得出结构
        if (anyMat.color) anyMat.color.multiplyScalar(0.52);
      }
      if (anyMat.transparent && (anyMat.opacity ?? 1) >= 0.99 && !anyMat.alphaMap && !(anyMat.transmission > 0)) {
        anyMat.transparent = false;
        anyMat.depthWrite = true;
      }
      mat.needsUpdate = true;
    }

    const framed = meshInfos.filter(m => m.mesh.visible);
    const focusBox = new THREE.Box3();
    for (const info of (framed.length ? framed : meshInfos)) focusBox.union(info.box);

    if (external) {
      parts.value = buildZones(obj);
      modelParams.value = [];
      for (const part of parts.value) origins.set(part.key, new THREE.Vector3(0, 0, 0));
    }

    obj.updateMatrixWorld(true);
    for (const part of parts.value) {
      const node = obj.getObjectByName(part.key);
      if (!node) continue;
      partNodes.set(part.key, node);
      if (node.userData && node.userData.center) {
        partCenters.set(part.key, (node.userData.center as THREE.Vector3).clone());
        continue;
      }
      const b = new THREE.Box3().setFromObject(node);
      const c = b.getCenter(new THREE.Vector3());
      node.worldToLocal(c);
      partCenters.set(part.key, c);
    }

    const box = focusBox.isEmpty() ? new THREE.Box3().setFromObject(obj) : focusBox;
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    obj.position.sub(center);
    s.add(obj);


    const longest = Math.max(size.x, size.y, size.z) || 1;
    // 相机按包围盒八个角做紧贴取景：长条形目标（坦克、舰船）不会再被当成球体留出大片空白
    const dir = new THREE.Vector3(external ? 1 : 0.72, external ? 0.55 : 0.3, external ? 1.15 : 1).normalize();
    const right = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 1, 0), dir).normalize();
    const upCam = new THREE.Vector3().crossVectors(dir, right).normalize();
    const tanV = Math.tan((cam.fov * Math.PI / 180) / 2);
    const tanH = tanV * (width / height);
    let fit = 0;
    for (let i = 0; i < 8; i += 1) {
      const corner = new THREE.Vector3(
        ((i & 1) ? size.x : -size.x) / 2,
        ((i & 2) ? size.y : -size.y) / 2,
        ((i & 4) ? size.z : -size.z) / 2,
      );
      const along = corner.dot(dir);
      fit = Math.max(fit, along + Math.abs(corner.dot(right)) / tanH, along + Math.abs(corner.dot(upCam)) / tanV);
    }
    const distance = (fit || longest) * (external ? 1.06 : 1.02);
    cam.near = Math.max(distance / 400, 0.01);
    cam.far = Math.max(distance * 12, 12);
    cam.updateProjectionMatrix();
    const radius = distance;
    cam.position.copy(dir.clone().multiplyScalar(distance));
    cam.lookAt(0, 0, 0);


    const composer = new EffectComposer(renderer3);
    composer.addPass(new RenderPass(s, cam));
    const bloom = new UnrealBloomPass(new THREE.Vector2(width, height), 0.08, 0.3, 1.15);
    composer.addPass(bloom);
    const smaa = new SMAAPass();
    composer.addPass(smaa);
    composer.addPass(new OutputPass());
    composer.setSize(width, height);
    composerRef.value = composer;

    const ctrl = new OrbitControls(cam, renderer3.domElement);
    ctrl.enableDamping = true; ctrl.dampingFactor = 0.08;
    ctrl.minDistance = radius * 0.35; ctrl.maxDistance = radius * 6;

    renderer3.domElement.addEventListener('pointerdown', onPointerDown);

    scene.value = s; camera.value = cam; renderer.value = renderer3; controls.value = ctrl; root.value = obj;

    const tmp = new THREE.Vector3();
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
    loop();
    loading.value = false;
  } catch (err) {
    error.value = (err as Error).message || '模型加载失败';
    loading.value = false;
  }
}

function teardown() {
  cancelAnimationFrame(frame);
  controls.value?.dispose();
  composerRef.value?.dispose();
  renderer.value?.dispose();
  renderer.value?.domElement.remove();
  renderer.value = undefined;
  scene.value = undefined;
  camera.value = undefined;
  controls.value = undefined;
  root.value = undefined;
  composerRef.value = undefined;
  origins.clear(); partNodes.clear(); partCenters.clear();
}

function toggleFlip() {
  flip.value = !flip.value;
  teardown();
  parts.value = []; activePart.value = null; anchorEls.value = [];
  void boot();
}

function reset() {
  exploded.value = 0; applyExplode(0);
  highlight(null, null);
  const ctrl = controls.value;
  if (ctrl) { ctrl.reset(); }
}

watch(() => exploded.value, v => applyExplode(v / 100));

onMounted(() => { void boot(); });
onBeforeUnmount(() => {
  cancelAnimationFrame(frame);
  controls.value?.dispose();
  composerRef.value?.dispose();
  renderer.value?.dispose();
  renderer.value?.domElement.remove();
});
watch(() => props.modelKey, () => {
  if (renderer.value?.domElement) { renderer.value.domElement.remove(); }
  origins.clear(); partNodes.clear(); partCenters.clear();
  parts.value = []; activePart.value = null; anchorEls.value = [];
  void boot();
});
</script>

<template>
  <section class="portal-card wm-viewer">
    <header>
      <Boxes :size="16" />
      <h2>三维分解</h2>
      <small v-if="label">{{ label }}</small>
      <div class="wm-viewer-tools">
        <button type="button" @click="spinning = !spinning" :title="spinning ? '暂停旋转' : '开始旋转'">
          <Pause v-if="spinning" :size="14" /><Play v-else :size="14" />
        </button>
        <button type="button" :class="{ on: showAnchors }" @click="showAnchors = !showAnchors" title="显示/隐藏部件编号">01</button>
        <button type="button" @click="reset" title="复位"><RotateCcw :size="14" /></button>
      </div>
    </header>
    <div class="wm-viewer-body">
      <div ref="host" class="wm-viewer-canvas"></div>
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
      </div>
      <div v-if="loading" class="wm-viewer-mask">正在加载模型…</div>
      <div v-else-if="error" class="wm-viewer-mask">{{ error }}（模型资产未就绪）</div>
    </div>
    <div class="wm-viewer-bar">
      <label>分解 <input v-model.number="exploded" type="range" min="0" max="100" step="1" /></label>
      <button v-if="src" class="wm-viewer-action" type="button" :disabled="assembling" @click="assemble">装配演示</button>
      <button v-if="src" class="wm-viewer-action" type="button" @click="toggleFlip">{{ flip ? '换回轴向' : '翻转前后' }}</button>
      <span class="wm-viewer-part" v-if="activePart">
        <b>{{ activePart.name }}</b>
        <i v-if="activePart.note">{{ activePart.note }}</i>
        <em v-for="pp in (activePart.params || []).slice(0, 4)" :key="pp.name">{{ pp.name }} {{ fmt(pp.value, pp.unit) }}</em>
      </span>
      <span v-else class="wm-viewer-hint">拖动旋转 · 滚轮缩放 · 点击部件查看名称{{ src ? ' · 分解滑块可拆解' : '' }}</span>
    </div>
    <p v-if="creditLine()" class="wm-viewer-credit">
      <span>三维模型 © {{ creditLine() }}</span>
      <a v-if="credit?.source_url" :href="credit.source_url" target="_blank" rel="noopener noreferrer">来源</a>
      <em v-if="credit?.faces">面数 {{ credit.faces }}</em>
    </p>
    <dl v-if="modelParams.length" class="wm-viewer-spec">
      <div v-for="sp in modelParams" :key="sp.name"><dt>{{ sp.name }}</dt><dd>{{ fmt(sp.value, sp.unit) }}</dd></div>
    </dl>
    <ul v-if="parts.length" class="wm-viewer-parts">
      <li v-for="p in parts" :key="p.key"><em :style="{ background: p.color || '#9aa7bd' }"></em>{{ p.name }}</li>
    </ul>
  </section>
</template>

<style scoped>
.wm-viewer { margin-bottom: 14px; overflow: hidden; }
.wm-viewer > header { display: flex; align-items: center; gap: 8px; padding: 11px 14px; border-bottom: 1px solid var(--portal-line, #e5e7eb); color: var(--portal-accent, #2254f4); }
.wm-viewer h2 { font-size: 14px; color: #1f2d50; margin: 0; }
.wm-viewer-credit { display: flex; flex-wrap: wrap; gap: 6px 12px; margin: 0; padding: 8px 14px; border-top: 1px solid var(--portal-line, #e5e7eb); color: #6b7280; font-size: 12px; }
.wm-viewer-credit a { color: var(--portal-accent, #2254f4); }
.wm-viewer-credit em { font-style: normal; color: #9aa2b1; }
.wm-viewer header small { color: var(--portal-muted, #6b7280); font-size: 12px; }
.wm-viewer-tools { margin-left: auto; display: flex; gap: 6px; }
.wm-viewer-tools button { display: inline-flex; align-items: center; justify-content: center; width: 28px; height: 28px; border: 1px solid var(--portal-line, #e5e7eb); background: #fff; border-radius: 4px; cursor: pointer; color: #4b5563; }
.wm-viewer-tools button:hover { border-color: var(--portal-accent, #2254f4); color: var(--portal-accent, #2254f4); }
.wm-viewer-action { height: 28px; padding: 0 10px; border: 1px solid var(--portal-line, #e5e7eb); background: #fff; border-radius: 4px; color: #4b5563; font-size: 12px; cursor: pointer; }
.wm-viewer-action:hover { border-color: var(--portal-accent, #2254f4); color: var(--portal-accent, #2254f4); }
.wm-viewer-action:disabled { opacity: .5; cursor: default; }
.wm-viewer-body { position: relative; background: #070b14; }
.wm-viewer-canvas { width: 100%; height: 460px; }
.wm-anchors { position: absolute; inset: 0; pointer-events: none; overflow: hidden; }
.wm-anchor { position: absolute; left: 0; top: 0; width: 24px; height: 24px; border-radius: 50%;
  display: grid; place-items: center; font-size: 10.5px; font-weight: 600; letter-spacing: .2px;
  color: #cdd8e8; background: rgba(8, 14, 24, .82); border: 1.5px solid #6b7c93;
  font-variant-numeric: tabular-nums; cursor: pointer; pointer-events: auto;
  transition: color .12s, background .12s, transform .12s; will-change: transform; }
.wm-anchor:hover { color: #fff; background: rgba(28, 63, 160, .92); border-color: #6f9bff; }
.wm-anchor.on { color: #fff; background: var(--portal-accent, #2254f4); border-color: #fff; }
.wm-viewer-tools button.on { border-color: var(--portal-accent, #2254f4); color: var(--portal-accent, #2254f4); background: var(--portal-tint, #eef2ff); font-size: 11px; font-weight: 600; }
.wm-viewer-mask { position: absolute; inset: 0; display: grid; place-items: center; color: #93a7c4; font-size: 13px; background: rgba(7, 11, 20, .82); }
.wm-viewer-bar { display: flex; align-items: center; gap: 14px; padding: 10px 14px; border-top: 1px solid var(--portal-line, #e5e7eb); font-size: 12.5px; color: var(--portal-muted, #6b7280); }
.wm-viewer-bar label { display: flex; align-items: center; gap: 8px; }
.wm-viewer-bar input[type=range] { width: 148px; accent-color: var(--portal-accent, #2254f4); }
.wm-viewer-part { display: inline-flex; align-items: baseline; gap: 8px; color: #1f2d50; }
.wm-viewer-part i { font-style: normal; color: var(--portal-muted, #6b7280); font-size: 12px; }
.wm-viewer-hint { color: #9aa2b1; }
.wm-viewer-part em { font-style: normal; padding: 1px 7px; border-radius: 3px; background: #f1f4fb; color: #33415c; font-size: 11.5px; }
.wm-viewer-spec { display: grid; grid-template-columns: repeat(auto-fit, minmax(330px, 1fr)); gap: 6px 26px; margin: 0; padding: 12px 14px 12px; border-top: 1px solid #f1f3f8; font-size: 12.5px; }
.wm-viewer-spec div { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; border-bottom: 1px dotted #eceff5; padding-bottom: 4px; }
.wm-viewer-spec dt { flex: none; color: var(--portal-muted, #6b7280); }
.wm-viewer-spec dd { margin: 0; color: #1f2d50; font-variant-numeric: tabular-nums; text-align: right; word-break: break-word; line-height: 1.45; }
.wm-viewer-parts { display: flex; flex-wrap: wrap; gap: 6px 14px; margin: 0; padding: 0 14px 12px; list-style: none; font-size: 12px; color: #4b5563; }
.wm-viewer-parts li { display: inline-flex; align-items: center; gap: 6px; }
.wm-viewer-parts em { width: 8px; height: 8px; border-radius: 2px; display: inline-block; }
@media (max-width: 720px) { .wm-viewer-canvas { height: 300px; } }
</style>