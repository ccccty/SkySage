<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { ArrowLeft, ChevronLeft, ChevronRight, Download, Pause, Play } from 'lucide-vue-next';
import { api, date } from './api';
import WeaponViewer from './WeaponViewer.vue';
import type { PortalDatasetDetail } from './portalData';
import './portal-dataset.css';

const props = defineProps<{ id: string; projectId: string }>();
const data = ref<PortalDatasetDetail>();
const models = ref<any[]>([]);
const activeModel = ref<any>(null);
const modelFilter = ref<'related' | 'all'>('related');
const error = ref('');
const loading = ref(true);
const trackKey = ref('');
const frame = ref(0);
const playing = ref(false);
let timer: number | undefined;
let controller: AbortController | undefined;

const track = computed(() => data.value?.tracks.find(item => item.key === trackKey.value) || data.value?.tracks[0]);
const total = computed(() => data.value?.tracks.reduce((most, item) => Math.max(most, item.count), 0) || 0);
const fact = computed(() => data.value?.frame_facts.find(item => item.frame === frame.value) || null);
const RELATED: { match: RegExp; categories: string[] }[] = [
  { match: /air2air|air2ground|air_plane|air_uav|uav|air/i, categories: ['战斗机', '轰炸机', '攻击机', '无人机', '教练机', '运输机'] },
  { match: /ground|vehicle|tank/i, categories: ['主战坦克', '装甲车', '多管火箭炮', '火炮'] },
  { match: /sea|ship|boat/i, categories: ['舰船', '潜艇'] },
];
const relatedModels = computed(() => {
  const scene = String(data.value?.scene || '') + ' ' + String(data.value?.scene_label || '');
  const hit = RELATED.find(item => item.match.test(scene));
  const list = hit ? models.value.filter(m => hit.categories.some(c => String(m.category || '').includes(c))) : [];
  return list.length ? list : models.value;
});
const shownModels = computed(() => (modelFilter.value === 'related' ? relatedModels.value : models.value).slice(0, 12));
const stripSource = computed(() => data.value?.tracks.find(item => item.key === 'optical') || data.value?.tracks[0]);
const labelled = computed(() => data.value?.tracks.find(item => item.key === 'optical') || data.value?.tracks.find(item => item.key !== 'preview'));
const boxesHere = computed(() => {
  const source = labelled.value;
  if (!source || !source.frames.length) return 0;
  const index = source.frames.indexOf(nearest(source.frames, frame.value));
  return source.boxes[index] ?? 0;
});
const channels = computed(() => (data.value?.tracks || []).filter(item => item.key !== 'preview').map(item => item.label));
const strip = computed(() => {
  const frames = stripSource.value?.frames || [];
  if (frames.length <= 12) return frames;
  const step = Math.ceil(frames.length / 12);
  return frames.filter((_, index) => index % step === 0);
});

function nearest(trackFrames: number[], want: number) {
  if (trackFrames.includes(want)) return want;
  return trackFrames.filter(item => item <= want).pop() ?? trackFrames[0] ?? 0;
}
function imageUrlOf(dir: string, trackFrames: number[], want: number) {
  if (!data.value) return '';
  const index = nearest(trackFrames, want);
  return '/api/v1/simulation-native/' + encodeURIComponent(props.projectId) + '/img/'
    + encodeURIComponent(data.value.job_id) + '/' + dir + '/' + String(index).padStart(6, '0') + '.png';
}
const imageUrl = computed(() => {
  const current = track.value;
  return current ? imageUrlOf(current.dir, current.frames, frame.value) : '';
});
function stripUrl(index: number) {
  const source = stripSource.value;
  return source ? imageUrlOf(source.dir, source.frames, index) : '';
}
function bytesText(bytes: number) {
  if (!bytes) return '—';
  if (bytes >= 1073741824) return (bytes / 1073741824).toFixed(2) + ' GB';
  return Math.max(1, Math.round(bytes / 1048576)) + ' MB';
}
function pad(index: number) { return String(index).padStart(3, '0'); }
function step(delta: number) {
  const frames = track.value?.frames || [];
  if (!frames.length) return;
  const position = frames.indexOf(nearest(frames, frame.value));
  frame.value = frames[(position + delta + frames.length) % frames.length];
}
function togglePlay() {
  playing.value = !playing.value;
  window.clearInterval(timer);
  if (!playing.value) return;
  timer = window.setInterval(() => step(1), 200);
}
function onKey(event: KeyboardEvent) {
  if (event.target instanceof HTMLInputElement) return;
  if (event.key === 'ArrowLeft') step(-1);
  if (event.key === 'ArrowRight') step(1);
  if (event.key === ' ') { event.preventDefault(); togglePlay(); }
}

async function loadModels() {
  try {
    const result = await api<{ items: any[] }>('/weapons/model3d');
    models.value = result.items || [];
    activeModel.value = shownModels.value[0] || null;
  } catch {
    models.value = [];
  }
}

async function load() {
  controller?.abort();
  controller = new AbortController();
  loading.value = true;
  error.value = '';
  try {
    const result = await api<PortalDatasetDetail>(
      '/portal/datasets/' + encodeURIComponent(props.id) + '?project_id=' + encodeURIComponent(props.projectId),
      { signal: controller.signal },
    );
    if (controller.signal.aborted) return;
    data.value = result;
    trackKey.value = result.tracks[0]?.key || '';
    frame.value = result.tracks[0]?.frames[Math.floor((result.tracks[0]?.frames.length || 1) / 2)] || 0;
  } catch (err) {
    if (!controller.signal.aborted) error.value = (err as Error).message;
  } finally {
    if (!controller.signal.aborted) loading.value = false;
  }
}

watch(() => [props.id, props.projectId], load);

onMounted(() => {
  void load();
  void loadModels();
  window.addEventListener('keydown', onKey);
});
onUnmounted(() => {
  controller?.abort();
  window.removeEventListener('keydown', onKey);
  window.clearInterval(timer);
});
</script>

<template>
  <div class="portal-container portal-ds">
    <nav class="portal-ds-crumbs" aria-label="位置">
      <a href="#portal"><ArrowLeft :size="14" />门户首页</a>
      <span>多模态仿真数据集</span>
    </nav>

    <div v-if="error" class="portal-state portal-error" role="alert">{{ error }}</div>
    <div v-else-if="loading" class="portal-state" role="status">正在读取数据集…</div>

    <template v-else-if="data">
      <header class="portal-ds-head">
        <div>
          <h1 tabindex="-1">{{ data.name }}</h1>
          <p class="portal-ds-sub">
            <span>{{ data.scene_label || data.scene }}</span>
            <span>{{ data.frames }} 帧 · {{ data.fps }} fps</span>
            <span>种子 {{ data.seed }}</span>
            <span>生成于 {{ date(data.created_at) }}</span>
          </p>
        </div>
        <a v-if="data.download_url" class="portal-button portal-button-ink" :href="data.download_url">
          <Download :size="15" />下载数据包 · {{ bytesText(data.bytes) }}
        </a>
      </header>

      <div class="portal-ds-tags">
        <span class="portal-tag">{{ data.status === 'GENERATED' ? '已生成' : data.status }}</span>
        <span class="portal-tag">{{ data.weather.label || '—' }}</span>
        <span class="portal-tag">{{ data.interference.label }}</span>
        <span class="portal-tag">{{ data.quality_passed ? '质检通过' : '质检待复核' }}</span>
        <span class="portal-tag">{{ channels.length }} 个成像通道 · {{ data.file_count }} 文件</span>
        <span class="portal-ds-note">合成数据，未做真实域复核</span>
      </div>

      <div class="portal-ds-layout">
        <section class="portal-ds-viewer" aria-label="样本浏览">
          <div class="portal-ds-tabs" role="tablist">
            <button v-for="item in data.tracks" :key="item.key" type="button" role="tab"
              :aria-selected="item.key === track?.key" :class="{ selected: item.key === track?.key }"
              @click="trackKey = item.key">{{ item.label }}</button>
          </div>
          <figure class="portal-ds-stage">
            <img :src="imageUrl" :alt="data.name + ' ' + (track?.label || '') + ' 第 ' + frame + ' 帧'">
            <figcaption>
              <span>{{ track?.label }}</span>
              <span>帧 {{ pad(frame) }} / {{ pad(total - 1) }}</span>
              <span v-if="fact && fact.range_m">斜距 {{ (fact.range_m / 1000).toFixed(2) }} km</span>
              <span v-if="fact && fact.target_px">目标 {{ fact.target_px.toFixed(1) }} px</span>
            </figcaption>
          </figure>
          <div class="portal-ds-controls">
            <button type="button" class="portal-ds-icon" aria-label="上一帧" @click="step(-1)"><ChevronLeft :size="18" /></button>
            <button type="button" class="portal-ds-icon" :aria-label="playing ? '暂停' : '播放'" @click="togglePlay">
              <Pause v-if="playing" :size="17" /><Play v-else :size="17" />
            </button>
            <button type="button" class="portal-ds-icon" aria-label="下一帧" @click="step(1)"><ChevronRight :size="18" /></button>
            <input class="portal-ds-range" type="range" :min="0" :max="total - 1" step="1" :value="frame"
              aria-label="帧位置" @input="frame = Number(($event.target as HTMLInputElement).value)">
            <span class="portal-ds-counter">{{ pad(frame) }}</span>
          </div>
          <ol v-if="strip.length" class="portal-ds-strip">
            <li v-for="item in strip" :key="item">
              <button type="button" :class="{ selected: item === nearest(track?.frames || [], frame) }" @click="frame = item">
                <img :src="stripUrl(item)" :alt="'第 ' + item + ' 帧缩略图'" loading="lazy">
                <span>{{ pad(item) }}</span>
              </button>
            </li>
          </ol>
        </section>

        <aside class="portal-ds-side">
          <section class="portal-ds-panel">
            <h2>数据集</h2>
            <dl>
              <div><dt>场景</dt><dd>{{ data.scene_label || data.scene }}</dd></div>
              <div><dt>帧数</dt><dd>{{ data.frames }} 帧 · {{ data.fps }} fps</dd></div>
              <div><dt>成像通道</dt><dd>{{ channels.join('、') }}</dd></div>
              <div><dt>数据量</dt><dd>{{ bytesText(data.bytes) }} · {{ data.file_count }} 文件</dd></div>
              <div><dt>随机种子</dt><dd>{{ data.seed }}</dd></div>
              <div><dt>质检</dt><dd>{{ data.quality_passed ? '通过' : '待复核' }}</dd></div>
            </dl>
          </section>
          <section class="portal-ds-panel">
            <h2>采集条件</h2>
            <dl>
              <div><dt>天气</dt><dd>{{ data.weather.label }}（云量 {{ data.weather.cloud_cover ?? '—' }}，能见度 {{ data.weather.visibility_m ? (data.weather.visibility_m / 1000) + ' km' : '—' }}）</dd></div>
              <div><dt>降水</dt><dd>{{ data.weather.rain_mmh ?? 0 }} mm/h</dd></div>
              <div><dt>太阳高度</dt><dd>{{ data.weather.sun_elev_deg ?? '—' }}°</dd></div>
              <div><dt>干扰</dt><dd>{{ data.interference.label }}</dd></div>
              <div><dt>雷达波段</dt><dd>{{ data.sensors.radar_band || '—' }}</dd></div>
              <div><dt>红外波段</dt><dd>{{ (data.sensors.ir_bands || []).join(' / ') || '—' }}</dd></div>
              <div><dt>视场</dt><dd>{{ data.sensors.optical?.fov_deg ?? '—' }}° · {{ data.sensors.optical?.width ?? '—' }}×{{ data.sensors.optical?.height ?? '—' }}</dd></div>
            </dl>
          </section>
          <section class="portal-ds-panel">
            <h2>当前帧</h2>
            <dl>
              <div><dt>帧号</dt><dd>{{ pad(frame) }}</dd></div>
              <div><dt>目标框</dt><dd>{{ boxesHere }} 个</dd></div>
              <div><dt>斜距</dt><dd>{{ fact?.range_m ? (fact.range_m / 1000).toFixed(2) + ' km' : '—' }}</dd></div>
              <div><dt>目标尺寸</dt><dd>{{ fact?.target_px ? fact.target_px.toFixed(1) + ' px' : '—' }}</dd></div>
              <div><dt>雷达点迹</dt><dd>{{ fact?.points ?? '—' }}</dd></div>
              <div><dt>信噪比</dt><dd>{{ fact?.snr_db ? fact.snr_db.toFixed(1) + ' dB' : '—' }}</dd></div>
            </dl>
          </section>
        </aside>
      </div>

      <section v-if="models.length" class="portal-ds-models" aria-label="关联三维模型">
        <div class="portal-ds-models-head">
          <h2>关联三维模型</h2>
          <span>可旋转 · 拆解 · 装配；模型来自 Sketchfab，署名见详情</span>
          <div class="portal-ds-models-filter">
            <button type="button" :class="{ on: modelFilter === 'related' }" @click="modelFilter = 'related'">本场景相关</button>
            <button type="button" :class="{ on: modelFilter === 'all' }" @click="modelFilter = 'all'">全部型号</button>
          </div>
        </div>
        <div class="portal-ds-models-grid">
          <button v-for="item in shownModels" :key="item.id" type="button"
            :class="['portal-ds-model', { on: activeModel?.id === item.id }]" @click="activeModel = item">
            <strong>{{ item.name }}</strong>
            <span>{{ item.country }} · {{ item.category }}</span>
            <small>三维模型</small>
          </button>
        </div>
        <WeaponViewer v-if="activeModel" :key="activeModel.id" :src="activeModel.model_url"
          :category="activeModel.category" :credit="activeModel" :label="activeModel.name" />
        <dl v-if="activeModel?.params?.length" class="portal-dataset-3d-params">
          <div v-for="param in activeModel.params.slice(0, 6)" :key="param.name">
            <dt>{{ param.name }}</dt><dd>{{ param.value }}{{ param.unit ? ' ' + param.unit : '' }}</dd>
          </div>
          <p>参数来自维基百科信息框，只作线索；<a :href="'#weapon-detail?id=' + activeModel.id">在型号页看全部</a></p>
        </dl>
      </section>
    </template>
  </div>
</template>
