<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { api, post, date } from './api';
import { AlertCircle, Globe2, Maximize2, Minimize2, Play, RefreshCw, Ruler, Search, X } from 'lucide-vue-next';
import { pageUrl } from './portalRoutes';
import 'maplibre-gl/dist/maplibre-gl.css';
import './intel-map.css';

const props = defineProps<{ projectId: string; portalMode?: boolean }>();
const emit = defineEmits<{ refresh: []; track: [id: string] }>();

type Scope = 'library' | 'live' | 'search';
const HOURS = [24, 72, 168, 720];
const MODES: { value: string; label: string }[] = [
  { value: 'hybrid', label: '综合（本地+检索+知识库）' },
  { value: 'web_only', label: '仅在线检索' },
  { value: 'kb_only', label: '仅知识库' },
  { value: 'local_only', label: '仅本地资料' },
];
const PROVIDERS: { key: string; label: string }[] = [
  { key: 'local_index', label: '本地资料' },
  { key: 'deepseek_web', label: 'DSH 检索' },
  { key: 'external_kb', label: '知识库' },
];

const scope = ref<Scope>('library');
const hours = ref(720);
const keyword = ref('');
const mode = ref('hybrid');
// 检索来源多选：本地资料 / 在线检索（DSH 检索 API）/ 知识库
const chosenProviders = ref<string[]>(['local_index', 'deepseek_web', 'external_kb']);
function toggleProvider(key: string) {
  const next = chosenProviders.value.includes(key) ? chosenProviders.value.filter(item => item !== key) : [...chosenProviders.value, key];
  chosenProviders.value = next.length ? next : ['local_index'];
}
const loading = ref(false);
const searching = ref(false);
const points = ref<any[]>([]);
const selected = ref('');
const liveOffline = ref(false);
const liveError = ref('');
const providerStatuses = ref<any[]>([]);
const resultStatus = ref('');
const searchDone = ref(false);
const fullscreen = ref(false);
const autoplay = ref(false);
const measuring = ref(false);
const toast = ref('');
const globeError = ref('');
const mapMode = ref<'3d' | '2d'>('3d');
const basemaps = {
  imagery: { url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', max: 17, credit: 'Esri、Maxar、Earthstar Geographics 及 GIS 用户社区' },
  tianditu: { url: 'https://t{s}.tianditu.gov.cn/img_w/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=img&STYLE=default&TILEMATRIXSET=w&FORMAT=tiles&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&tk={tk}', max: 18, credit: '天地图 · 国家地理信息公共服务平台' },
  local: { url: '/tiles/dark/{z}/{x}/{y}.jpg', max: 6, credit: 'Esri、HERE、Garmin、OpenStreetMap contributors' },
};
type Basemap = keyof typeof basemaps;
const BASEMAP_LABELS: Record<Basemap, string> = { imagery: '在线卫星影像', tianditu: '天地图影像', local: '本地暗色底图' };
const TDT_KEY = 'tq-tianditu-tk';
const tdtKey = ref(localStorage.getItem(TDT_KEY) || '');
function saveTdtKey(event: Event) {
  tdtKey.value = (event.target as HTMLInputElement).value.trim();
  localStorage.setItem(TDT_KEY, tdtKey.value);
  if (basemap.value === 'tianditu' && tdtKey.value) {
    pendingTdt.value = false;
    applyBasemap();
  }
}
const storedBasemap = localStorage.getItem('tq-basemap');
const basemap = ref<Basemap>(storedBasemap === 'imagery' || storedBasemap === 'tianditu' || storedBasemap === 'local' ? storedBasemap : 'imagery');
const pendingTdt = ref(false);
const mapReady = ref(false);
const mapFailed = ref(false);
const stageRoot = ref<HTMLElement | null>(null);
const mapEl = ref<HTMLElement | null>(null);

let map: any = null;
let maplibre: any = null;
let markers: any[] = [];
let tileErrors = 0;
let mounted = false;
let labelBudget = 10;
let measurePoints: [number, number][] = [];

function tdtTiles() {
  return [0, 1, 2, 3, 4, 5, 6, 7].map(index => basemaps.tianditu.url
    .replace('{s}', String(index)).replace('{tk}', tdtKey.value || 'MISSING'));
}
function tileTemplates(name: Basemap) {
  return name === 'tianditu' ? tdtTiles() : [basemaps[name].url];
}
function styleFor(name: Basemap) {
  return {
    version: 8,
    projection: { type: mapMode.value === '3d' ? 'globe' : 'mercator' },
    sources: {
      base: { type: 'raster', tiles: tileTemplates(name), tileSize: 256,
              maxzoom: basemaps[name].max, attribution: basemaps[name].credit },
    },
    layers: [
      { id: 'background', type: 'background', paint: { 'background-color': '#04070d' } },
      { id: 'base', type: 'raster', source: 'base', paint: { 'raster-fade-duration': 140 } },
    ],
  };
}
function chooseBasemap(event: Event) {
  const value = (event.target as HTMLSelectElement).value as Basemap;
  basemap.value = value;
  localStorage.setItem('tq-basemap', value);
  if (value === 'tianditu' && !tdtKey.value) {
    pendingTdt.value = true;
    setToast('天地图影像需要密钥：在左侧图层面板填入 tk 后自动加载');
    return;
  }
  pendingTdt.value = false;
  applyBasemap();
}
function applyBasemap() {
  if (!map) return;
  tileErrors = 0;
  map.setStyle(styleFor(basemap.value), { diff: false });
  map.once('styledata', () => ensureMeasureLayer());
}
function mapPadding() {
  if (window.innerWidth <= 760) return { top: 56, bottom: 12, left: 12, right: 12 };
  return { top: 72, bottom: 28, left: 286, right: 340 };
}
function applyPadding() {
  if (!map) return;
  try { map.setPadding(mapPadding()); } catch {}
}

function recoverTiles() {
  if (basemap.value === 'local') return;
  basemap.value = 'local';
  localStorage.setItem('tq-basemap', 'local');
  applyBasemap();
  setToast('在线影像瓦片不可用，已切换本地底图');
}

async function ensureLib() {
  if (maplibre) return maplibre;
  const module: any = await import('maplibre-gl');
  maplibre = module.default || module;
  return maplibre;
}

async function initMap() {
  if (!mounted || map || !mapEl.value) return;
  try {
    const lib = await ensureLib();
    if (!mounted || !mapEl.value) return;
    map = new lib.Map({
      container: mapEl.value,
      style: styleFor(basemap.value),
      center: [24, 18], zoom: 1.25, minZoom: 0.4, maxZoom: 12, maxPitch: 75,
      attributionControl: false, fadeDuration: 120, maxTileCacheSize: 320,
      antialias: false, dragRotate: true, pitchWithRotate: true,
      renderWorldCopies: true,
      canvasContextAttributes: { antialias: false, powerPreference: 'high-performance' },
    });
    map.on('load', () => {
      mapReady.value = true;
      mapFailed.value = false;
      if (mapMode.value === '3d') map.setProjection({ type: 'globe' });
      applyPadding();
      syncMarkers();
    });
    map.on('styledata', () => ensureMeasureLayer());

    map.on('zoomend', () => {
      const budget = map.getZoom() < 1.9 ? 10 : map.getZoom() < 3 ? 18 : 30;
      if (budget !== labelBudget) { labelBudget = budget; syncMarkers(); }
    });
    map.on('click', (event: any) => {
      if (measuring.value) addMeasurePoint([event.lngLat.lng, event.lngLat.lat]);
    });
    map.on('error', (event: any) => {
      const status = event?.error?.status;
      if (status === 403 || status === 404 || event?.error?.message?.includes('tile')) {
        tileErrors += 1;
        if (tileErrors >= 6) recoverTiles();
      }
    });
    map.getCanvas().addEventListener('webglcontextlost', () => {
      mapFailed.value = true;
      setToast('3D 渲染上下文丢失，请刷新页面');
    });
    window.setTimeout(() => {
      if (!mapReady.value && map) {
        mapFailed.value = true;
        recoverTiles();
      }
    }, 9000);
  } catch {
    mapFailed.value = true;
    globeError.value = '当前浏览器无法渲染 3D 地球，已改用本地底图与列表视图';
    if (basemap.value !== 'local') { basemap.value = 'local'; }
  }
}

function markerElement(point: any, labelled: boolean) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'imap-pin';
  button.title = String(point.country) + ' ' + String(point.count);
  const dot = document.createElement('span');
  dot.className = 'imap-pin-dot';
  button.appendChild(dot);
  if (labelled) {
    const label = document.createElement('span');
    label.className = 'imap-pin-label';
    label.textContent = String(point.country) + ' ' + String(point.count);
    button.appendChild(label);
  }
  button.addEventListener('click', event => {
    event.stopPropagation();
    selectCountry(String(point.country));
  });
  return button;
}

function labelSet() {
  const allowed = new Set<string>();
  if (!map || labelBudget <= 0) return allowed;
  const placed: { x: number; y: number }[] = [];
  for (const point of ranked.value) {
    if (allowed.size >= labelBudget) break;
    let projected: { x: number; y: number };
    try { projected = map.project([Number(point.lng), Number(point.lat)]); } catch { continue; }
    if (placed.some(other => Math.abs(other.x - projected.x) < 74 && Math.abs(other.y - projected.y) < 18)) continue;
    placed.push(projected);
    allowed.add(point.country);
  }
  return allowed;
}

function syncMarkers() {
  for (const marker of markers) marker.remove();
  markers = [];
  if (!map || !maplibre) return;
  const listed = labelSet();
  for (const point of points.value) {
    const element = markerElement(point, listed.has(point.country));
    const marker = new maplibre.Marker({ element, anchor: 'left' })
      .setLngLat([Number(point.lng), Number(point.lat)])
      .addTo(map);
    markers.push(marker);
  }
  paintMarkers();
}
function paintMarkers() {
  markers.forEach(marker => {
    const element = marker.getElement?.();
    if (!element) return;
    element.classList.toggle('on', element.title.startsWith(String(selected.value)));
  });
}

function updateMarkers() {
  syncMarkers();
}

function flyTo(name: string) {
  const point = points.value.find((item: any) => item.country === name);
  selected.value = name;
  paintMarkers();
  if (!point || !map) return;
  map.flyTo({
    center: [Number(point.lng), Number(point.lat)],
    zoom: Math.max(map.getZoom(), 3.1),
    pitch: mapMode.value === '3d' ? 20 : 0,
    duration: 1100,
    essential: true,
  });
}
function selectCountry(name: string) {
  selected.value = name;
  paintMarkers();
}

const drawer = ref({ open: false, loading: false, item: null as any, detail: null as any, mode: 'simple' as 'library' | 'simple', error: '' });

const total = ref(0);
const matched = ref(0);
const unmatched = ref(0);

function amount(v: any, fb = 0): number { const n = Number(v); return Number.isFinite(n) && v !== null && v !== undefined && v !== '' ? n : fb; }
function tagList(value: any, max = 8): string[] {
  const raw = Array.isArray(value) ? value : (typeof value === 'string' ? value.split(/[,，、;；|\/]+/) : []);
  const seen = new Set<string>(); const out: string[] = [];
  for (const e of raw) { const n = String(e ?? '').trim(); if (!n || seen.has(n)) continue; seen.add(n); out.push(n); if (out.length >= max) break; }
  return out;
}
function modelTags(item: any): string[] { return tagList(item?.models); }

const scopeLabel = computed(() => scope.value === 'library' ? '资料库' : scope.value === 'live' ? '8700 实时' : '在线检索');
const statusText = computed(() => {
  if (scope.value === 'library') return '资料库 ' + total.value + ' 条';
  if (scope.value === 'live') return liveOffline.value ? '8700 离线' : '8700 在线';
  return searchDone.value ? '检索完成 · ' + total.value + ' 条' : '输入关键词检索';
});
const selectedPoint = computed(() => points.value.find((p: any) => p.country === selected.value) || null);
const ranked = computed(() => [...points.value].sort((a, b) => b.count - a.count));

function toggleAutoplay() {
  if (autoplay.value) { autoplay.value = false; if (autoplayTimer) { clearInterval(autoplayTimer); autoplayTimer = null; } return; }
  if (!points.value.length) return;
  autoplay.value = true;
  let i = 0;
  const list = ranked.value;
  selectCountry(list[0].country); flyTo(list[0].country);
  autoplayTimer = setInterval(() => { i = (i + 1) % list.length; selectCountry(list[i].country); flyTo(list[i].country); }, 3200);
}
function stopAutoplay() { autoplay.value = false; if (autoplayTimer) { clearInterval(autoplayTimer); autoplayTimer = null; } }

let autoplayTimer: any = null;
let toastTimer: any = null;

function setToast(text: string) {
  toast.value = text;
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.value = ''; }, 5000);
}
function ensureMeasureLayer() {
  if (!map) return;
  if (!map.getSource('measure') && map.isStyleLoaded()) {
    map.addSource('measure', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
    map.addLayer({ id: 'measure-line', type: 'line', source: 'measure',
      paint: { 'line-color': '#22d3ee', 'line-width': 2, 'line-dasharray': [2, 1] } });
  }
}
function clearMeasure() {
  measurePoints = [];
  if (map?.getSource('measure')) {
    (map.getSource('measure') as any).setData({ type: 'FeatureCollection', features: [] });
  }
}
function addMeasurePoint(position: [number, number]) {
  measurePoints.push(position);
  if (measurePoints.length < 2) { setToast('已取第 1 点，请点第 2 点'); return; }
  const [a, b] = measurePoints;
  const km = haversineKm(a, b);
  ensureMeasureLayer();
  if (map?.getSource('measure')) {
    (map.getSource('measure') as any).setData({
      type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: [a, b] },
    });
  }
  setToast('两点距离约 ' + km.toFixed(1) + ' 公里');
  measurePoints = [];
}
function haversineKm(a: [number, number], b: [number, number]) {
  const R = 6371.0088;
  const rad = (value: number) => (value * Math.PI) / 180;
  const dLat = rad(b[1] - a[1]);
  const dLon = rad(b[0] - a[0]);
  const h = Math.sin(dLat / 2) ** 2
    + Math.cos(rad(a[1])) * Math.cos(rad(b[1])) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}
function toggleMeasure() {
  if (!map) { setToast('地图尚未就绪'); return; }
  measuring.value = !measuring.value;
  clearMeasure();
  setToast(measuring.value ? '测量距离：在地图上依次点两个点' : '已退出测量');
}

async function toggleFullscreen() {
  const el = stageRoot.value; if (!el) return;
  try {
    if (document.fullscreenElement) { await document.exitFullscreen(); fullscreen.value = false; }
    else { await el.requestFullscreen(); fullscreen.value = true; }
  } catch { fullscreen.value = false; }
}

// ---------- data ----------
let epoch = 0;
async function loadLibrary() {
  const id = ++epoch; loading.value = true; liveOffline.value = false;
  try {
    const data: any = await api('/intel-hub/map/geo?scope=library&hours=' + hours.value + '&project_id=' + encodeURIComponent(props.projectId));
    if (id !== epoch) return; applyGeo(data);
  } catch (e: any) {
    if (id !== epoch) return; points.value = []; total.value = matched.value = unmatched.value = 0; liveError.value = e?.message || '资料库地图读取失败';
  } finally { if (id === epoch) loading.value = false; }
}
async function loadLive() {
  const id = ++epoch; loading.value = true;
  try {
    const data: any = await api('/intel-hub/map/geo?scope=live&hours=' + hours.value);
    if (id !== epoch) return;
    if (data && data.online === false) { liveOffline.value = true; liveError.value = data.error || '8700 情报流暂不可用'; points.value = []; total.value = matched.value = unmatched.value = 0; }
    else { liveOffline.value = false; liveError.value = ''; applyGeo(data); }
  } catch (e: any) {
    if (id !== epoch) return; liveOffline.value = true; liveError.value = e?.message || '实时地图读取失败'; points.value = []; total.value = matched.value = unmatched.value = 0;
  } finally { if (id === epoch) loading.value = false; }
}
async function runSearch() {
  const q = keyword.value.trim(); if (!q || searching.value) return;
  const id = ++epoch; searching.value = true; searchDone.value = false; liveOffline.value = false; providerStatuses.value = [];
  try {
    const data: any = await post('/intel-hub/map/search', { query: q, sources: [...chosenProviders.value], top_k: 30, project_id: props.projectId });
    if (id !== epoch) return;
    resultStatus.value = data?.status || 'failed';
    providerStatuses.value = Array.isArray(data?.provider_statuses) ? data.provider_statuses : [];
    searchDone.value = true; applyGeo(data);
  } catch (e: any) {
    if (id !== epoch) return; searchDone.value = true; resultStatus.value = 'failed';
    providerStatuses.value = [{ provider_id: 'search', status: 'error', message: e?.message || '检索失败' }];
    points.value = []; total.value = matched.value = unmatched.value = 0;
  } finally { if (id === epoch) searching.value = false; }
}
function applyGeo(data: any) {
  const list = Array.isArray(data?.points) ? data.points : [];
  points.value = list;
  total.value = amount(data?.total, list.length);
  matched.value = amount(data?.matched, 0);
  unmatched.value = amount(data?.unmatched, 0);
  if (selected.value && !list.some((p: any) => p.country === selected.value)) selected.value = '';
  if (!selected.value && list.length) { selected.value = list[0].country; }
  void nextTick(() => { updateMarkers(); paintMarkers(); });
}

async function openItem(item: any) {
  drawer.value = { open: true, loading: true, item, detail: null, mode: 'simple', error: '' };
  if (item?.kind === 'intel' || item?.kind === 'rss') {
    try { const detail: any = await api('/intel-hub/library/item/' + encodeURIComponent(item.id)); drawer.value = { ...drawer.value, loading: false, mode: 'library', detail }; }
    catch (e: any) { drawer.value = { ...drawer.value, loading: false, mode: 'simple', error: e?.message || '详情读取失败' }; }
  } else { drawer.value = { ...drawer.value, loading: false, mode: 'simple', detail: null }; }
}
function closeDrawer() { drawer.value.open = false; drawer.value.item = null; drawer.value.detail = null; }
function drawerTitle(): string { if (drawer.value.mode === 'library' && drawer.value.detail) return drawer.value.detail.title_zh || drawer.value.detail.title || '详情'; return drawer.value.item?.title || '详情'; }
function drawerContent(): string { if (drawer.value.mode === 'library' && drawer.value.detail) return drawer.value.detail.content || ''; return drawer.value.item?.snippet || drawer.value.item?.desc || ''; }
function drawerUrl(): string { return drawer.value.detail?.url || drawer.value.item?.url || ''; }
function drawerMeta(): string[] { const d = drawer.value.detail; const it = drawer.value.item; const src = d?.source || it?.source || ''; const t = d?.published_at || it?.time || ''; return [src, t ? date(t) : ''].filter(Boolean); }

watch(scope, () => {
  selected.value = ''; points.value = []; total.value = matched.value = unmatched.value = 0; stopAutoplay();
  if (scope.value === 'search') return; void refresh();
});
watch(hours, () => { if (scope.value !== 'search') void refresh(); });
watch(() => props.projectId, () => { if (scope.value === 'library') void refresh(); });

async function refresh() {
  if (scope.value === 'live') { await loadLive(); return; }
  if (scope.value === 'search') return;
  await loadLibrary();
}

watch(mapMode, async mode => {
  if (!map) { if (mode === '3d') void initMap(); return; }
  map.setProjection({ type: mode === '3d' ? 'globe' : 'mercator' });
  map.easeTo({ pitch: mode === '3d' ? 20 : 0, duration: 450 });
  await nextTick();
  map.resize();
});

function onResize() { applyPadding(); }
onMounted(() => {
  mounted = true;
  void refresh();
  void initMap();
  window.addEventListener('resize', onResize);
});
onBeforeUnmount(() => {
  mounted = false;
  window.removeEventListener('resize', onResize);
  stopAutoplay();
  for (const marker of markers) marker.remove();
  markers = [];
  try { map?.remove(); } catch {}
  map = null; maplibre = null;
});
</script>

<template>
  <section class="imap">
    <div ref="stageRoot" class="imap-globe-wrap">
      <div class="imap-stage">
        <div ref="mapEl" class="imap-maplibre" :class="{ flat: mapMode === '2d' }" aria-label="全球态势三维地球"></div>
        <div v-if="!mapReady && !mapFailed" class="imap-map-loading" role="status">
          <span class="imap-map-spinner" aria-hidden="true"></span>
          正在加载{{ BASEMAP_LABELS[basemap] }}…
        </div>
        <div v-if="mapFailed" class="imap-map-fallback" role="status">
          3D 地球不可用，已切换本地底图；数据与列表仍可查看。
        </div>
      </div>

      <div class="imap-top">
        <div class="imap-brand">
          <strong class="imap-title">全球态势</strong>
          <span class="imap-status"><span :class="['imap-dot', { off: scope === 'live' && liveOffline }]"></span>{{ statusText }}</span>
        </div>
        <div class="imap-tools">
          <select class="imap-country-search" aria-label="搜索国家/地区" :value="selected" @change="flyTo(($event.target as HTMLSelectElement).value)">
            <option value="" disabled>搜索国家/地区</option>
            <option v-for="p in ranked" :key="p.country" :value="p.country">{{ p.country }}（{{ p.count }}）</option>
          </select>
          <select class="imap-country-search" aria-label="地图底图" :value="basemap" @change="chooseBasemap">
            <option v-for="(meta, key) in BASEMAP_LABELS" :key="key" :value="key">{{ meta }}</option>
          </select>
        <button class="imap-btn" :class="{ on: autoplay }" @click="toggleAutoplay"><Play :size="14" />{{ autoplay ? '停止轮播' : '地区轮播' }}</button>
          <button class="imap-btn" :disabled="loading" @click="refresh"><RefreshCw :size="14" :class="{ spinning: loading }" />刷新</button>
          <button class="imap-btn" @click="mapMode = mapMode === '3d' ? '2d' : '3d'">{{ mapMode === '3d' ? '2D 瓦片' : '3D 地球' }}</button>
          <button class="imap-btn" :aria-label="fullscreen ? '退出全屏' : '全屏'" @click="toggleFullscreen"><Minimize2 v-if="fullscreen" :size="14" /><Maximize2 v-else :size="14" /></button>
        </div>
      </div>

      <div class="imap-measure" role="toolbar" aria-label="测量工具">
        <button class="imap-measure-btn" :class="{ on: measuring }" title="测量两点之间距离" @click="toggleMeasure"><Ruler :size="16" /></button>
      </div>

      <div class="imap-layers">
        <div class="imap-layers-head">图层</div>
        <div class="imap-layers-body">
          <div class="imap-field">
            <span class="imap-field-label">数据源</span>
            <div class="imap-switch">
              <button v-for="s in [{v:'library',t:'资料库'},{v:'live',t:'8700 实时'},{v:'search',t:'在线检索'}]" :key="s.v" :class="['imap-switch-btn', { on: scope === (s.v as Scope) }]" @click="scope = s.v as Scope">{{ s.t }}</button>
            </div>
          </div>
          <div v-if="scope !== 'search'" class="imap-field">
            <span class="imap-field-label">时间窗</span>
            <div class="imap-switch">
              <button v-for="h in HOURS" :key="h" :class="['imap-switch-btn', { on: hours === h }]" @click="hours = h">{{ h }}h</button>
            </div>
          </div>
          <div v-if="scope === 'search'" class="imap-field">
            <span class="imap-field-label">关键词</span>
            <div class="imap-search-row">
              <input v-model="keyword" aria-label="检索关键词" placeholder="国家、装备、事件…" @keyup.enter="runSearch" />
              <button class="imap-btn on" :disabled="searching || !keyword.trim()" @click="runSearch"><Search :size="14" />{{ searching ? '…' : '检索' }}</button>
            </div>
            <div class="imap-source-picker" role="group" aria-label="检索来源多选">
              <button v-for="provider in PROVIDERS" :key="provider.key" type="button"
                :class="['imap-source-chip', { on: chosenProviders.includes(provider.key) }]"
                :aria-pressed="chosenProviders.includes(provider.key)"
                @click="toggleProvider(provider.key)">{{ provider.label }}</button>
            </div>
            <div v-if="providerStatuses.length" class="imap-provider">
              <span v-for="s in providerStatuses" :key="s.provider_id" :class="{ ok: s.status === 'success', err: s.status === 'error' }">{{ s.provider_id }}{{ s.status === 'error' ? '：' + (s.message || '失败') : '' }}</span>
            </div>
          </div>
          <div v-if="basemap === 'tianditu' || pendingTdt" class="imap-field">
            <span class="imap-field-label">天地图密钥（tk）</span>
            <input class="imap-tk-input" :value="tdtKey" placeholder="浏览器端密钥，保存在本机" aria-label="天地图密钥" @change="saveTdtKey" />
            <small v-if="!tdtKey" class="imap-tk-hint">未填写时瓦片返回 403，将回退本地底图</small>
          </div>
          <div class="imap-stat-grid">
            <div class="imap-stat"><span>覆盖国家/地区</span><strong>{{ points.length }}</strong></div>
            <div class="imap-stat"><span>命中条目</span><strong>{{ matched }}</strong></div>
            <div class="imap-stat"><span>窗口总量</span><strong>{{ total }}</strong></div>
            <div class="imap-stat"><span>未定位</span><strong>{{ unmatched }}</strong></div>
          </div>
          <div v-if="globeError" class="imap-offline"><AlertCircle :size="14" />{{ globeError }}</div>
          <div v-else-if="scope === 'live' && liveOffline" class="imap-offline"><AlertCircle :size="14" />{{ liveError || '8700 情报流暂不可用' }}</div>
        </div>
      </div>

      <div class="imap-countrylist">
        <div class="imap-countrylist-head"><span>国家/地区</span><span>{{ points.length }}</span></div>
        <div class="imap-countrylist-body">
          <button v-for="p in ranked" :key="p.country" :class="['imap-rank-item', { on: p.country === selected }]" @click="flyTo(p.country)"><span>{{ p.country }}</span><span class="imap-rank-count">{{ p.count }}</span></button>
          <div v-if="!points.length" class="imap-empty">{{ loading ? '读取中…' : '暂无定位情报' }}</div>
        </div>
      </div>

      <aside class="imap-detail">
        <div class="imap-detail-head">
          <h3><Globe2 :size="15" />{{ selectedPoint?.country || '未选择' }}<span class="imap-detail-count">{{ selectedPoint?.count ?? 0 }}</span></h3>
          <small v-if="selectedPoint">{{ selectedPoint.en }} · 最新 {{ selectedPoint.latest ? date(selectedPoint.latest) : '—' }}</small>
          <div v-if="selectedPoint?.models?.length" class="imap-models"><span v-for="m in selectedPoint.models.slice(0, 8)" :key="m.name">{{ m.name }}×{{ m.count }}</span></div>
        </div>
        <div class="imap-detail-list">
          <button v-for="(it, i) in (selectedPoint?.items || [])" :key="it.id || it.title || i" class="imap-item" @click="openItem(it)">
            <div class="imap-item-title">{{ it.title }}</div>
            <div class="imap-item-meta"><span v-if="it.source" class="imap-item-source">{{ it.source }}</span><span v-if="it.time">{{ date(it.time) }}</span></div>
          </button>
          <div v-if="!selectedPoint?.items?.length" class="imap-empty">点地球上的标记或左侧国家查看条目</div>
        </div>
      </aside>

      <small class="imap-attribution">底图 © {{ basemaps[basemap].credit }}</small>
      <div v-if="toast" class="imap-toast" role="status">{{ toast }}</div>

      <div v-if="drawer.open" class="imap-drawer-backdrop" @click.self="closeDrawer">
        <section class="imap-drawer" role="dialog" aria-label="情报详情">
          <div class="imap-drawer-head">
            <div><h3>{{ drawerTitle() }}</h3><small v-if="drawerUrl()"><a :href="drawerUrl()" target="_blank" rel="noopener noreferrer">{{ drawerUrl() }}</a></small></div>
            <button class="imap-btn" aria-label="关闭情报详情" @click="closeDrawer"><X :size="16" /></button>
          </div>
          <div class="imap-drawer-body">
            <div class="imap-drawer-meta"><span v-for="m in drawerMeta()" :key="m">{{ m }}</span><span v-for="t in modelTags(drawer.item)" :key="t" class="imap-item-source">{{ t }}</span></div>
            <p v-if="drawer.error" class="imap-offline"><AlertCircle :size="15" />{{ drawer.error }}</p>
            <pre v-else-if="drawer.loading">读取详情…</pre>
            <pre v-else>{{ drawerContent() }}</pre>
            <a v-if="portalMode && drawer.mode === 'library' && drawer.detail" class="imap-open-portal" :href="pageUrl('intel-detail', { id: drawer.item.id, project: drawer.detail.project_id || projectId })">在门户中查看来源与采集记录</a>
          </div>
        </section>
      </div>
    </div>
  </section>
</template>
