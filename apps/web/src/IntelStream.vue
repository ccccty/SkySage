<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { api, post, date } from './api';
import { Activity, AlertCircle, CheckCircle2, ExternalLink, Play, RefreshCw, Save } from 'lucide-vue-next';
import IntelBoard from './IntelBoard.vue';
import './intel.css';

const props = defineProps<{ projectId: string }>();
const emit = defineEmits<{ refresh: []; track: [id:string] }>();

const initialBoard = typeof location !== 'undefined' && (new URLSearchParams(location.search).get('board') === '1' || location.hash === '#intel-board');
const viewMode = ref<'stream' | 'board'>(initialBoard ? 'board' : 'stream');

type Row = { name: string; count: number };
type Notice = { text: string; error: boolean };

const HOURS = [24, 72, 168];
const SYNC_TEXT: Record<string, string> = { QUEUED: '排队中', RUNNING: '采集中', SUCCEEDED: '已完成', FAILED: '失败', CANCELED: '已取消' };
const SOURCES: { key: string; label: string; note: string; hint: string }[] = [
  { key: 'crawler', label: '爬虫', note: '8700 信源', hint: '8700 本地爬虫按信源目录全量采集，不需要检索词' },
  { key: 'dsh', label: 'DSH 检索', note: '官方检索 API', hint: 'DeepSeek 官方检索接口，按检索词取线索并抓正文入库' },
  { key: 'kb', label: '知识库', note: '外部知识库', hint: '外部知识库检索接口，按检索词回捞相关资料' },
];

const hours = ref(24);
const chosen = ref<string[]>(['crawler']);
const queryText = ref('');
const watchTerms = ref<string[]>([]);
const watchDraft = ref('');
const watchOpen = ref(false);
const watchBusy = ref(false);
const category = ref('');
const topic = ref('');
const section = ref('');
const keyword = ref('');
const grouped = ref(true);

const status = ref<any>(null);
const items = ref<any[]>([]);
const feedOffline = ref(false);
const feedError = ref('');
const loading = ref(false);
const busy = ref(false);
const notice = ref<Notice | null>(null);
const sync = ref<any>(null);

const online = computed(() => status.value?.online === true);
const needCrawler = computed(() => chosen.value.includes('crawler'));
const needsQuery = computed(() => chosen.value.includes('dsh') || chosen.value.includes('kb'));
const chosenQueries = computed(() => queryText.value.split(/[;；\n]+/).map(part => part.trim()).filter(Boolean).slice(0, 6));
const queryPlan = computed(() => {
  if (!needsQuery.value) return '爬虫按信源目录全量采集，不需要检索词';
  if (chosenQueries.value.length) return '本轮使用 ' + chosenQueries.value.length + ' 条自定义检索词';
  if (watchTerms.value.length) return '未填检索词，使用关注词表 ' + watchTerms.value.length + ' 条';
  return '未填检索词，按库内近 7 天热点自动组词';
});
const sourceSummary = computed(() => {
  const report = sync.value?.report;
  const bySource = report && typeof report === 'object' ? report.by_source : null;
  if (!bySource || typeof bySource !== 'object') return [] as any[];
  return Object.entries(bySource).map(([key, value]: [string, any]) => ({
    key,
    label: value?.label || key,
    status: value?.status || '',
    fetched: amount(value?.fetched, 0),
    imported: amount(value?.imported, 0),
    skipped: amount(value?.skipped, 0),
    error: typeof value?.error === 'string' ? value.error : '',
  }));
});
function toggleSource(key: string) {
  const next = chosen.value.includes(key) ? chosen.value.filter(item => item !== key) : [...chosen.value, key];
  chosen.value = next.length ? next : ['crawler'];
}
const stats = computed<any>(() => status.value?.stats || {});
const feedCount = computed(() => items.value.length);
const collecting = computed(() => !!sync.value && ['QUEUED', 'RUNNING'].includes(sync.value.status));
const syncLabel = computed(() => SYNC_TEXT[sync.value?.status as string] || sync.value?.status || '');
const reportText = computed(() => {
  const report = sync.value?.report;
  if (!report) return '';
  try { return typeof report === 'string' ? report : JSON.stringify(report, null, 2); } catch { return ''; }
});
const syncSummary = computed(() => {
  const report = sync.value?.report;
  if (!report || typeof report === 'string') return '';
  const collect = report.collect && typeof report.collect === 'object' ? report.collect : {};
  const parts: string[] = [];
  const items = collect.items ?? report.items;
  const platforms = collect.platforms ?? report.platforms;
  if (items !== undefined && items !== null) parts.push('采集新增 ' + amount(items) + ' 条');
  if (Array.isArray(platforms)) parts.push('覆盖平台 ' + platforms.length + ' 个');
  const imported = report.import && typeof report.import === 'object' ? report.import.imported : report.imported;
  if (imported !== undefined && imported !== null) parts.push('已入库 ' + amount(imported) + ' 条');
  if (report.import?.extracted_articles) parts.push('补抓正文 ' + amount(report.import.extracted_articles) + ' 条');
  if (report.import?.leads) parts.push('留存线索 ' + amount(report.import.leads) + ' 条');
  if (report.error) parts.push('错误：' + report.error);
  return parts.join(' · ');
});
const statusText = computed(() => !status.value ? '检测中' : online.value ? '8700 在线' : '8700 离线');

type CollectPlan = { interval_hours: number; last_run_at: string | null; last_result: any; next_run_at: string | null; enabled: boolean };
const PLANS: { value: number; label: string }[] = [
  { value: 0, label: '关闭' },
  { value: 12, label: '每 12 小时' },
  { value: 24, label: '每 24 小时' },
];
const plan = ref<CollectPlan | null>(null);
const cycle = ref<any>(null);
const cycleBusy = ref(false);
const cycleError = ref('');
const planBusy = ref(false);
const planError = ref('');
const planInterval = computed(() => plan.value?.interval_hours ?? 0);
const planLast = computed(() => plan.value?.last_run_at ? date(plan.value.last_run_at) : '—');
const planResult = computed(() => {
  const result = plan.value?.last_result;
  if (!result) return '尚未执行';
  const text = typeof result === 'string' ? result : (typeof result?.text === 'string' ? result.text : '');
  if (text) return text;
  if (typeof result?.status === 'string') return result.status;
  try { return JSON.stringify(result); } catch { return '已执行'; }
});
const planNext = computed(() => {
  const current = plan.value;
  if (!current) return '—';
  if (!current.enabled) return '已关闭';
  const next = current.next_run_at;
  if (!next) return '待排期';
  const at = new Date(next).getTime();
  if (!Number.isFinite(at)) return '—';
  return at <= Date.now() ? '即刻执行' : date(next);
});

function normalizePlan(data: any): CollectPlan | null {
  if (!data || typeof data !== 'object' || Array.isArray(data)) return null;
  const interval = Number(data.interval_hours);
  const value = Number.isFinite(interval) && interval > 0 ? interval : 0;
  return {
    interval_hours: value,
    last_run_at: data.last_run_at || null,
    last_result: data.last_result ?? null,
    next_run_at: data.next_run_at || null,
    enabled: data.enabled === true || value > 0,
  };
}

async function loadCycle() {
  try {
    cycle.value = await api('/intel-hub/daily-cycle');
    cycleError.value = '';
  } catch (e: any) {
    cycleError.value = e?.message || '循环采集状态读取失败';
  }
}

async function setCycle(enabled: boolean) {
  if (cycleBusy.value) return;
  cycleBusy.value = true;
  cycleError.value = '';
  try {
    cycle.value = await api('/intel-hub/daily-cycle', { method: 'PUT', body: JSON.stringify({ enabled }) });
    message(enabled ? '循环采集已恢复' : '循环采集已暂停，后台不再抓取与入库');
  } catch (e: any) {
    cycleError.value = e?.message || '循环采集切换失败';
    message(cycleError.value, true);
  } finally {
    cycleBusy.value = false;
  }
}

async function stopCrawler() {
  if (cycleBusy.value) return;
  cycleBusy.value = true;
  cycleError.value = '';
  try {
    const result: any = await post('/intel-hub/service/stop');
    message(result?.stopped ? '爬虫服务已停止' : (result?.message || '停止请求已发送'));
    await Promise.all([loadCycle(), refreshAll()]);
  } catch (e: any) {
    cycleError.value = e?.message || '停止爬虫失败';
    message(cycleError.value, true);
  } finally {
    cycleBusy.value = false;
  }
}

let planEpoch = 0;
async function loadPlan() {
  const epoch = ++planEpoch;
  try {
    const data: any = await api('/intel-hub/collect-plan');
    if (epoch !== planEpoch) return;
    plan.value = normalizePlan(data);
    planError.value = '';
  } catch (e: any) {
    if (epoch !== planEpoch) return;
    planError.value = e?.message || '自动采集计划读取失败';
  }
}

async function setPlan(intervalHours: number) {
  if (planBusy.value) return;
  planBusy.value = true;
  planError.value = '';
  try {
    const data: any = await api('/intel-hub/collect-plan', {
      method: 'PUT',
      body: JSON.stringify({ interval_hours: intervalHours }),
    });
    planEpoch++;
    plan.value = normalizePlan(data);
    message(intervalHours > 0 ? `自动采集已设为每 ${intervalHours} 小时执行一次` : '自动采集已关闭');
  } catch (e: any) {
    planError.value = e?.message || '自动采集计划保存失败';
    message(planError.value, true);
  } finally {
    planBusy.value = false;
  }
}

function onPlanChange(event: Event) {
  const value = Number((event.target as HTMLSelectElement | null)?.value ?? 0);
  void setPlan(Number.isFinite(value) ? value : 0);
}

function rows(value: any): Row[] {
  if (!value) return [];
  if (Array.isArray(value)) {
    return value
      .map((raw: any) => typeof raw === 'string'
        ? { name: raw, count: 1 }
        : { name: String(raw?.name ?? raw?.title ?? raw?.label ?? raw?.id ?? ''), count: Number(raw?.count ?? raw?.items ?? raw?.value ?? 0) || 0 })
      .filter((row: Row) => !!row.name);
  }
  if (typeof value === 'object') return Object.entries(value).map(([name, count]) => ({ name, count: Number(count) || 0 }));
  return [];
}
function amount(value: any, fallback = 0): number {
  const n = Number(value);
  return Number.isFinite(n) && value !== null && value !== undefined && value !== '' ? n : fallback;
}

const categories = computed(() => rows(stats.value.by_category).slice(0, 12));
const topics = computed(() => rows(stats.value.by_topic).slice(0, 12));
const sections = computed(() => rows(stats.value.by_platform).slice(0, 12));
const platforms = computed(() => rows(stats.value.by_platform));
const countries = computed(() => rows(stats.value.countries));
const models = computed(() => rows(stats.value.models));

const cards = computed(() => [
  { key: 'items', name: '24h 条目', value: amount(stats.value.items, feedCount.value), unit: '条', note: `近 ${hours.value} 小时` },
  { key: 'events', name: '事件簇', value: amount(stats.value.events, feedCount.value), unit: '簇', note: grouped.value ? '已合并同事件' : '未合并同事件' },
  { key: 'sources', name: '来源', value: platforms.value.length, unit: '个', note: platforms.value.slice(0, 5).map(x => x.name).join(' · ') || '暂无来源统计' },
  { key: 'countries', name: '国家/地区', value: countries.value.length, unit: '个', note: countries.value.slice(0, 5).map(x => x.name).join(' · ') || '暂无国家统计' },
  { key: 'models', name: '型号', value: models.value.length, unit: '型', note: models.value.slice(0, 5).map(x => x.name).join(' · ') || '暂无型号统计' },
]);

function feedQuery(): string {
  const params = new URLSearchParams({ hours: String(hours.value), limit: '60', grouped: grouped.value ? '1' : '0' });
  if (category.value) params.set('category', category.value);
  if (topic.value) params.set('topic', topic.value);
  if (section.value) params.set('section', section.value);
  if (keyword.value.trim()) params.set('keyword', keyword.value.trim());
  return '/intel-hub/feed?' + params.toString();
}
function titleOf(item: any): string { return item?.title_zh || item?.title || '（无标题）'; }
function originOf(item: any): string { return item?.title_zh && item?.title && item.title_zh !== item.title ? String(item.title) : ''; }
function descOf(item: any): string { return item?.desc_zh || item?.desc || ''; }
function chipsOf(item: any): string[] {
  const raw = Array.isArray(item?.sources) ? item.sources : (item?.source ? [item.source] : []);
  return raw
    .map((s: any) => typeof s === 'string' ? s : String(s?.name ?? s?.title ?? ''))
    .filter(Boolean)
    .slice(0, 4);
}
function tagLine(item: any): string {
  return [item?.platform, item?.section, item?.category, item?.topic].filter(Boolean).join(' · ');
}

let feedEpoch = 0;
let statusEpoch = 0;
async function loadStatus() {
  const epoch = ++statusEpoch;
  try {
    const data: any = await api('/intel-hub/status');
    if (epoch !== statusEpoch) return;
    status.value = data && typeof data === 'object' ? data : { online: false, stats: {} };
  } catch (e: any) {
    if (epoch !== statusEpoch) return;
    status.value = { online: false, stats: {}, error: e?.message || '状态读取失败' };
  }
}
async function loadFeed() {
  const epoch = ++feedEpoch;
  loading.value = true;
  try {
    const data: any = await api(feedQuery());
    if (epoch !== feedEpoch) return;
    if (data && data.online === false) {
      feedOffline.value = true;
      feedError.value = data.error || '8700 情报流暂不可用';
    } else {
      feedOffline.value = false;
      feedError.value = '';
      items.value = Array.isArray(data?.items) ? data.items : [];
    }
  } catch (e: any) {
    if (epoch !== feedEpoch) return;
    feedOffline.value = true;
    feedError.value = e?.message || '情报流读取失败';
  } finally {
    if (epoch === feedEpoch) loading.value = false;
  }
}

let timer: ReturnType<typeof setTimeout> | undefined;
let keywordTimer: ReturnType<typeof setTimeout> | undefined;
let noticeTimer: ReturnType<typeof setTimeout> | undefined;
let stopped = false;

function message(text: string, error = false) {
  notice.value = { text, error };
  if (noticeTimer) clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { notice.value = null; }, error ? 9000 : 5000);
}
function stopPoll() { if (timer) { clearTimeout(timer); timer = undefined; } }
function schedule() { stopPoll(); if (!stopped) timer = setTimeout(() => { void tick(); }, 2000); }

async function refreshAll() {
  await Promise.all([loadStatus(), loadFeed(), loadPlan(), loadCycle()]);
  const last = status.value?.last_sync;
  if (!stopped && last?.id && ['QUEUED', 'RUNNING'].includes(last.status) && !sync.value) {
    sync.value = { id: last.id, status: last.status, report: null };
    schedule();
  }
}

const startingCrawler = ref(false);
const crawlerError = ref('');

async function waitOnline(timeoutMs = 60000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    await loadStatus();
    if (online.value) return true;
    await new Promise(resolve => setTimeout(resolve, 2000));
  }
  return false;
}

async function startCrawler() {
  if (startingCrawler.value) return;
  startingCrawler.value = true;
  crawlerError.value = '';
  try {
    const result: any = await post('/intel-hub/service/start');
    if (result?.started) {
      // 进程拉起只代表端口可用；首次 /intel/stats 还要预热信源，轮询到 online 再收尾。
      message('爬虫进程已启动，正在等待就绪…');
      const ready = await waitOnline(60000);
      if (ready) {
        message(result.message || '爬虫服务已启动');
        await refreshAll();
      } else {
        crawlerError.value = '进程已启动，但首次就绪较慢：稍后点「重试」即可';
      }
    } else {
      crawlerError.value = result?.message || '启动失败';
    }
  } catch (e: any) {
    crawlerError.value = e?.message || '启动失败';
  } finally {
    startingCrawler.value = false;
  }
}

async function collect() {
  if (busy.value) return;
  busy.value = true;
  try {
    const sources = chosen.value.length ? [...chosen.value] : ['crawler'];
    const result: any = await post('/intel-hub/collect', {
      project_id: props.projectId, per: 15, import_after: true,
      sources, queries: needsQuery.value ? chosenQueries.value : [], kb_top_k: 10,
    });
    if (!result?.sync_id) throw new Error('未返回采集任务编号');
    sync.value = { id: result.sync_id, status: result.status || 'RUNNING', report: null };
    schedule();
  } catch (e: any) {
    busy.value = false;
    message(e?.message || '采集启动失败', true);
  }
}

async function loadWatchTerms() {
  try {
    const data: any = await api('/intel-hub/watch-terms');
    watchTerms.value = Array.isArray(data?.terms) ? data.terms : [];
  } catch {
    watchTerms.value = [];
  }
}
function openWatchTerms() {
  watchDraft.value = watchTerms.value.join('\n');
  watchOpen.value = !watchOpen.value;
}
async function saveWatchTerms() {
  if (watchBusy.value) return;
  watchBusy.value = true;
  try {
    const terms = watchDraft.value.split(/[;；\n]+/).map(part => part.trim()).filter(Boolean).slice(0, 20);
    const data: any = await api('/intel-hub/watch-terms', { method: 'PUT', body: JSON.stringify({ terms }) });
    watchTerms.value = Array.isArray(data?.terms) ? data.terms : terms;
    message('关注词表已保存 ' + watchTerms.value.length + ' 条');
    watchOpen.value = false;
  } catch (e: any) {
    message(e?.message || '关注词表保存失败', true);
  } finally {
    watchBusy.value = false;
  }
}

async function tick() {
  const current = sync.value;
  if (!current?.id || stopped) return;
  const id = current.id;
  try {
    const data: any = await api('/intel-hub/sync/' + id);
    if (stopped || sync.value?.id !== id) return;
    const next = data?.status || 'RUNNING';
    sync.value = { ...current, status: next, report: data?.report ?? data?.result ?? null, finished_at: data?.finished_at };
    if (next === 'SUCCEEDED') {
      busy.value = false;
      message('采集完成，情报流已刷新');
      await refreshAll();
      emit('refresh');
    } else if (next === 'FAILED' || next === 'CANCELED') {
      busy.value = false;
      message(next === 'FAILED' ? '采集失败，请查看采集报告后重试' : '采集已取消', true);
    } else {
      schedule();
    }
  } catch (e: any) {
    if (stopped || sync.value?.id !== id) return;
    busy.value = false;
    message(e?.message || '采集状态查询失败', true);
  }
}

async function importToLibrary(item?: any) {
  if (busy.value) return;
  busy.value = true;
  try {
    const result: any = await post('/intel-hub/import', {
      project_id: props.projectId,
      hours: hours.value,
      limit: 200,
      category: category.value || null,
      keyword: keyword.value.trim() || null,
    });
    const imported = amount(result?.imported, 0);
    const skipped = amount(result?.skipped, 0);
    message(item
      ? `后端按当前过滤窗口批量导入：入库 ${imported} 条${skipped ? `，跳过 ${skipped} 条重复` : ''}`
      : `已入库 ${imported} 条情报${skipped ? `，跳过 ${skipped} 条重复` : ''}`);
    emit('refresh');
    await loadStatus();
  } catch (e: any) {
    message(e?.message || '导入失败', true);
  } finally {
    busy.value = false;
  }
}

function openHub() {
  window.open('http://127.0.0.1:8700/intel', '_blank');
}

watch([hours, category, topic, section, grouped], () => { void loadFeed(); });
watch(keyword, () => {
  if (keywordTimer) clearTimeout(keywordTimer);
  keywordTimer = setTimeout(() => { void loadFeed(); }, 400);
});
watch(() => props.projectId, () => { if (viewMode.value === 'stream') void refreshAll(); });

function toBoard() { viewMode.value = 'board'; }
function openBoardWindow() { if (typeof window !== 'undefined') window.open('/?board=1#intel-feed', '_blank'); }
async function toStream() { viewMode.value = 'stream'; await refreshAll(); }
function boardRefresh() { emit('refresh'); }

onMounted(() => { void refreshAll(); void loadWatchTerms(); });
onUnmounted(() => {
  stopped = true;
  feedEpoch++;
  statusEpoch++;
  stopPoll();
  if (keywordTimer) clearTimeout(keywordTimer);
  if (noticeTimer) clearTimeout(noticeTimer);
});
</script>

<template>
  <section class="intel">
    <div v-if="viewMode === 'board'" class="intel-board-view">
      <div class="intel-board-toolbar">
        <span class="intel-board-kicker">DATA VIEW · DEFENSE INTEL</span>
        <div class="intel-board-tools"><button class="intel-board-back" @click="toStream">← 返回情报流</button><button class="intel-board-back" @click="openBoardWindow">在新窗口打开大屏 ↗</button></div>
      </div>
      <IntelBoard :project-id="projectId" @refresh="boardRefresh" @track="emit('track',$event)" />
    </div>
    <template v-else>
    <header class="intel-command">
      <div class="intel-command-head">
        <div>
          <div class="eyebrow intel-eyebrow">DEFENSE INTEL STREAM</div>
          <h2 class="intel-title">防务情报流<span class="intel-state"><span :class="['intel-dot', { off: status && !online }]"></span>{{ statusText }}</span></h2>
          <p class="intel-sub">近 {{ hours }} 小时 · {{ feedCount }} 条 · 8700 爬虫聚合</p>
        </div>
        <div class="intel-actions">
          <button class="button dark small" @click="toBoard">情报大屏</button>
          <button class="button secondary small" :disabled="loading" @click="refreshAll"><RefreshCw :size="14" :class="{ spinning: loading }" />刷新</button>
          <button class="button primary small" :disabled="busy || (needCrawler && !online)" @click="collect"><Play :size="14" />采集一轮</button>
          <button class="button secondary small" :disabled="busy" @click="importToLibrary()"><Save :size="14" />导入到资料库</button>
          <button class="button dark small" @click="openHub"><ExternalLink :size="14" />打开 8700 情报流</button>
        </div>
      </div>
      <div class="intel-stats">
        <div v-for="card in cards" :key="card.key" class="intel-stat">
          <span class="intel-stat-name">{{ card.name }}</span>
          <strong>{{ card.value }}<small>{{ card.unit }}</small></strong>
          <span class="intel-stat-note" :title="card.note">{{ card.note }}</span>
        </div>
      </div>
    </header>

    <div class="intel-source-plan" aria-label="采集来源">
      <div class="intel-source-row">
        <span class="intel-filter-label">采集来源</span>
        <div class="intel-source-picker" role="group" aria-label="采集来源多选">
          <button v-for="source in SOURCES" :key="source.key" type="button"
            :class="['intel-source-chip', { on: chosen.includes(source.key) }]"
            :aria-pressed="chosen.includes(source.key)" :title="source.hint"
            @click="toggleSource(source.key)">
            <span class="intel-source-box" aria-hidden="true">{{ chosen.includes(source.key) ? '✓' : '' }}</span>
            <b>{{ source.label }}</b><small>{{ source.note }}</small>
          </button>
        </div>
        <label class="intel-field intel-source-query">检索词
          <input v-model="queryText" :disabled="!needsQuery" maxlength="600" aria-label="定向检索词"
            placeholder="多条用分号分隔，留空按热点自动组词">
        </label>
        <button class="button secondary small" @click="openWatchTerms">关注词表<small class="intel-watch-count">{{ watchTerms.length }}</small></button>
      </div>
      <p class="intel-plan-meta intel-source-hint">{{ queryPlan }}</p>
      <div v-if="watchOpen" class="intel-watch-terms">
        <textarea v-model="watchDraft" rows="4" aria-label="常驻关注词表" placeholder="每行一条，例如：乌克兰 无人机"></textarea>
        <div class="intel-watch-actions">
          <button class="button primary small" :disabled="watchBusy" @click="saveWatchTerms">保存词表</button>
          <span class="intel-plan-meta">定时采集与手动采集共用，上限 20 条</span>
        </div>
      </div>
    </div>

    <div class="intel-plan">
      <label class="intel-field intel-plan-field">自动采集
        <select :value="String(planInterval)" :disabled="planBusy" aria-label="自动采集计划" @change="onPlanChange">
          <option v-for="option in PLANS" :key="option.value" :value="String(option.value)">{{ option.label }}</option>
        </select>
      </label>
      <span class="intel-plan-meta">上次执行：{{ planLast }} · 结果：{{ planResult }}</span>
      <span class="intel-plan-meta">下次：{{ planNext }}</span>
      <span v-if="planError" class="intel-plan-error" role="alert">{{ planError }}</span>
    </div>

    <div class="intel-plan intel-cycle">
      <span class="intel-field intel-plan-field">循环采集
        <b :class="['intel-cycle-state', { on: cycle?.enabled }]">{{ cycle?.enabled ? '运行中' : '已暂停' }}</b>
      </span>
      <span class="intel-plan-meta">每 {{ cycle?.collect_minutes ?? 10 }} 分钟增量入库 · 研报与型号每 {{ cycle?.report_hours ?? 24 }} 小时</span>
      <span class="intel-plan-meta">上次采集：{{ cycle?.last_collect_at ? date(cycle.last_collect_at) : '—' }}</span>
      <button class="button secondary small" :disabled="cycleBusy" @click="setCycle(!cycle?.enabled)">{{ cycle?.enabled ? '暂停采集' : '恢复采集' }}</button>
      <button class="button secondary small" :disabled="cycleBusy || !online" @click="stopCrawler">停止爬虫服务</button>
      <span v-if="cycleError" class="intel-plan-error" role="alert">{{ cycleError }}</span>
    </div>

    <div v-if="status && !online" class="notice intel-offline">
      <AlertCircle :size="18" />
      <div class="intel-offline-body">
        <strong>8700 爬虫未启动</strong>
        <p class="helper">无法连接 http://127.0.0.1:8700。下方保留上次拉取的情报；点「启动爬虫服务」拉起本机爬虫，就绪后自动恢复。</p>
        <div class="intel-offline-actions">
          <button class="button primary small" :disabled="startingCrawler" @click="startCrawler"><RefreshCw v-if="startingCrawler" :size="14" class="spinning" /><Play v-else :size="14" />{{ startingCrawler ? '正在启动…' : '启动爬虫服务' }}</button>
          <button class="button secondary small" :disabled="loading || startingCrawler" @click="refreshAll"><RefreshCw :size="14" />重试</button>
        </div>
        <p v-if="crawlerError" class="helper intel-crawler-error" role="alert">{{ crawlerError }}</p>
      </div>
    </div>
    <div v-else-if="feedOffline" class="notice intel-offline">
      <AlertCircle :size="18" />
      <div class="intel-offline-body">
        <strong>情报流读取失败</strong>
        <p class="helper">{{ feedError || '8700 情报流暂不可用' }}；列表保留上次数据。</p>
        <button class="button secondary small" :disabled="loading" @click="refreshAll"><RefreshCw :size="14" />重试</button>
      </div>
    </div>

    <div v-if="sync" class="notice intel-sync">
      <Activity :size="18" />
      <div>
        <strong>采集任务 <span :class="['tag', sync.status]">{{ syncLabel }}</span><small class="intel-sync-id">{{ sync.id }}</small></strong>
        <p class="helper">{{ sync.status === 'SUCCEEDED' ? '采集完成，已刷新情报流。' : sync.status === 'FAILED' ? '采集失败，可稍后重试。' : '正在从 8700 采集，每 2 秒刷新一次状态…' }}</p>
        <p v-if="syncSummary" class="intel-sync-summary">{{ syncSummary }}</p>
        <ul v-if="sourceSummary.length" class="intel-source-report" aria-label="分来源采集结果">
          <li v-for="row in sourceSummary" :key="row.key">
            <span :class="['tag', row.status]">{{ row.label }}</span>
            <span>取数 {{ row.fetched }} 条</span>
            <span v-if="row.imported">入库 {{ row.imported }}</span>
            <span v-if="row.skipped">跳过 {{ row.skipped }}</span>
            <em v-if="row.error">{{ row.error }}</em>
          </li>
        </ul>
        <button class="text-button" @click="emit('track',sync.id)">查看采集与归类工作流</button>
        <details v-if="reportText" class="intel-report-details"><summary>查看原始报告</summary><pre class="intel-report">{{ reportText }}</pre></details>
      </div>
    </div>

    <div v-if="notice" :class="['notice', 'intel-message', { 'intel-message-error': notice.error }]">
      <CheckCircle2 v-if="!notice.error" :size="18" />
      <AlertCircle v-else :size="18" />
      <span>{{ notice.text }}</span>
    </div>

    <div class="intel-filters">
      <div class="intel-filter-group">
        <span class="intel-filter-label">时间</span>
        <button v-for="h in HOURS" :key="h" :class="['intel-chip', { on: hours === h }]" @click="hours = h">{{ h }} 小时</button>
      </div>
      <label class="intel-field">分类
        <select v-model="category" aria-label="分类"><option value="">全部分类</option><option v-for="o in categories" :key="o.name" :value="o.name">{{ o.name }}</option></select>
      </label>
      <label class="intel-field">主题
        <select v-model="topic" aria-label="主题"><option value="">全部主题</option><option v-for="o in topics" :key="o.name" :value="o.name">{{ o.name }}</option></select>
      </label>
      <label class="intel-field">板块
        <select v-model="section" aria-label="板块"><option value="">全部板块</option><option v-for="o in sections" :key="o.name" :value="o.name">{{ o.name }}</option></select>
      </label>
      <label class="intel-field intel-keyword">关键词
        <input v-model="keyword" aria-label="关键词" placeholder="型号、国家、装备…" @keyup.enter="loadFeed()">
      </label>
      <label class="intel-switch"><input v-model="grouped" type="checkbox" aria-label="合并同事件">合并同事件</label>
    </div>

    <section class="panel intel-list">
      <div class="panel-heading">
        <h3>情报条目<span class="count-badge">{{ feedCount }}</span></h3>
        <span class="helper">按时间倒序 · 中文标题优先，原文保留小字</span>
      </div>
      <div v-if="!items.length" class="empty compact">
        <Activity :size="30" />
        <strong>{{ loading ? '正在读取情报流' : '当前窗口没有情报条目' }}</strong>
        <p>{{ feedOffline || (status && !online) ? '8700 爬虫未就绪，可先点重试，或导入已有资料。' : '可切换时间范围、清空过滤条件，或先采集一轮。' }}</p>
      </div>
      <article v-for="(item, index) in items" :key="item.url || item.cluster_id || index" class="intel-item">
        <div class="intel-item-meta">
          <span class="intel-time">{{ date(item.time) }}</span>
          <span v-for="chip in chipsOf(item)" :key="chip" class="tag intel-chip-source">{{ chip }}</span>
          <span v-if="amount(item.count, 0) > 1" class="intel-cluster">{{ amount(item.count, 0) }} 条同事件</span>
        </div>
        <h4 class="intel-item-title">
          <a v-if="item.url" :href="item.url" target="_blank" rel="noopener noreferrer">{{ titleOf(item) }}</a>
          <template v-else>{{ titleOf(item) }}</template>
        </h4>
        <p v-if="originOf(item)" class="intel-origin">{{ originOf(item) }}</p>
        <p v-if="descOf(item)" class="intel-desc">{{ descOf(item) }}</p>
        <div class="intel-item-foot">
          <span class="helper">{{ tagLine(item) || item.source || '来源未标注' }}</span>
          <button class="button secondary small" :disabled="busy" :title="'后端按当前过滤窗口批量导入'" @click="importToLibrary(item)"><Save :size="14" />存入资料库</button>
        </div>
      </article>
    </section>
    </template>
  </section>
</template>

<style scoped>
.intel-source-plan{display:flex;flex-direction:column;gap:8px;padding:12px 14px;border:1px solid var(--line);border-radius:var(--r-sm);background:var(--bg-subtle)}
.intel-source-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.intel-source-picker{display:flex;gap:6px;flex-wrap:wrap}
.intel-source-chip{display:inline-flex;align-items:center;gap:6px;height:32px;padding:0 10px;border:1px solid var(--line);border-radius:var(--r-sm);background:var(--bg-surface);color:var(--text-2);font-size:var(--fs-12);line-height:1.2;cursor:pointer;transition:border-color var(--t-fast),color var(--t-fast),background var(--t-fast)}
.intel-source-chip b{font-weight:500;color:inherit}
.intel-source-chip small{font-size:var(--fs-11);color:var(--text-3)}
.intel-source-chip:hover{border-color:var(--line-strong);background:var(--bg-subtle);color:var(--text-1)}
.intel-source-chip.on{border-color:var(--accent);background:var(--accent-wash);color:var(--accent-ink);font-weight:500}
.intel-source-chip.on small{color:var(--accent-ink);opacity:.78}
.intel-source-box{display:inline-flex;align-items:center;justify-content:center;width:13px;height:13px;border:1px solid var(--line-strong);border-radius:3px;font-size:10px;line-height:1}
.intel-source-chip.on .intel-source-box{border-color:var(--accent);background:var(--accent);color:#fff}
.intel-source-query{flex:1;min-width:220px}
.intel-source-query input{width:100%}
.intel-watch-count{margin-left:4px;opacity:.7}
.intel-source-hint{margin:0}
.intel-watch-terms{display:flex;flex-direction:column;gap:8px;padding-top:4px;border-top:1px dashed var(--line)}
.intel-watch-terms textarea{width:100%;resize:vertical;font-family:var(--font-mono);font-size:var(--fs-12);padding:8px;border:1px solid var(--line);border-radius:var(--r-sm);background:var(--bg-surface);color:var(--text-1)}
.intel-watch-actions{display:flex;align-items:center;gap:10px}
.intel-source-report{list-style:none;margin:6px 0 0;padding:0;display:flex;flex-direction:column;gap:4px}
.intel-source-report li{display:flex;align-items:center;gap:8px;font-size:var(--fs-12);color:var(--text-dim);flex-wrap:wrap}
.intel-source-report em{color:var(--warn,#e06666);font-style:normal}
.intel-board-view{margin:0 -32px;background:var(--bg-shell);padding:var(--s3) var(--s5) var(--s5);display:flex;flex-direction:column;gap:var(--s2);min-height:calc(100vh - 250px)}
.intel-board-toolbar{display:flex;align-items:center;justify-content:space-between;gap:var(--s3);flex-wrap:wrap}
.intel-board-kicker{font-family:var(--font-mono);font-size:var(--fs-12);letter-spacing:.12em;color:var(--text-on-shell-dim)}
.intel-board-back{height:30px;padding:0 var(--s3);border:1px solid var(--line-shell);background:rgba(255,255,255,.05);color:var(--text-on-shell);font-size:var(--fs-12);border-radius:var(--r-sm);cursor:pointer;transition:background var(--t-fast),border-color var(--t-fast),color var(--t-fast)}
.intel-board-back:hover{border-color:var(--accent-glow);background:rgba(255,255,255,.09);color:var(--accent-glow)}
@media(max-width:1250px){.intel-board-view{margin:0 -24px;padding:var(--s2) var(--s4) var(--s5)}}
@media(max-width:760px){.intel-board-view{margin:0 -16px;padding:var(--s2) var(--s3) var(--s4);min-height:0}}
</style>
