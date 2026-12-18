<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { api, post, date } from './api';
import { AlertCircle, ExternalLink, Languages, Maximize2, Minimize2, Play, RefreshCw, Search, ShieldCheck, Tags, Timer, X } from 'lucide-vue-next';
import './intel-board.css';

const props = defineProps<{ projectId: string }>();
const emit = defineEmits<{ refresh: []; track: [id:string] }>();

type Mode = 'library' | 'live';
type Row = { name: string; count: number };
type Notice = { text: string; error: boolean };
type TrendRow = { name: string; count: number; note: string };

const HOURS: { value: number; label: string }[] = [
  { value: 24, label: '24h' },
  { value: 72, label: '72h' },
  { value: 168, label: '7d' },
  { value: 720, label: '30d' },
];
const KINDS: { value: string; label: string }[] = [
  { value: '', label: '全部' },
  { value: 'intel', label: '情报' },
  { value: 'rss', label: 'RSS' },
];
const KIND_TEXT: Record<string, string> = { intel: '情报', rss: 'RSS' };

const mode = ref<Mode>('library');
const hours = ref(720);
const kind = ref('');
const section = ref('');
const category = ref('');
const keyword = ref('');
const sourceQuery = ref('');

const loading = ref(false);
const busy = ref(false);
const notice = ref<Notice | null>(null);

const library = ref<any>(null);
const libraryError = ref('');
const trending = ref<any[]>([]);

const status = ref<any>(null);
const sync = ref<any>(null);
const liveItems = ref<any[]>([]);
const liveOffline = ref(false);
const liveError = ref('');

const drawer = ref({ open: false, loading: false, mode: 'library' as Mode, item: null as any, detail: null as any, error: '' });

// 顶栏动作：翻译未译 / 补标签 / 全屏 / 自动刷新。
const AUTO_REFRESH_MS = 60000;
const QUOTE_CHARS = 160;
const translating = ref(false);
const enriching = ref(false);
const autoRefresh = ref(false);
const fullscreen = ref(false);
const boardRoot = ref<HTMLElement | null>(null);

// 详情抽屉内的「建为证据」表单。
const quote = ref('');
const quoteEdited = ref(false);
const savingEvidence = ref(false);
const evidenceSaved = ref(false);
const evidenceError = ref('');

function amount(value: any, fallback = 0): number {
  const n = Number(value);
  return Number.isFinite(n) && value !== null && value !== undefined && value !== '' ? n : fallback;
}
function rows(value: any): Row[] {
  if (!value) return [];
  if (Array.isArray(value)) {
    return value
      .map((raw: any) => typeof raw === 'string'
        ? { name: raw, count: 1 }
        : { name: String(raw?.name ?? raw?.title ?? raw?.label ?? raw?.id ?? ''), count: amount(raw?.count ?? raw?.items ?? raw?.value, 0) })
      .filter((row: Row) => !!row.name);
  }
  if (typeof value === 'object') return Object.entries(value).map(([name, count]) => ({ name, count: amount(count, 0) }));
  return [];
}
function cap(list: Row[], max: number): Row[] {
  return list.slice(0, max);
}
// 国家/型号标签：兼容数组与「美国、日本」这类字符串，去重后最多 3 个；无值不占位。
function tagList(value: any, max = 3): string[] {
  const raw = Array.isArray(value)
    ? value
    : (typeof value === 'string' ? value.split(/[,，、;；|\/]+/) : []);
  const seen = new Set<string>();
  const out: string[] = [];
  for (const entry of raw) {
    const name = String(entry ?? '').trim();
    if (!name || seen.has(name)) continue;
    seen.add(name);
    out.push(name);
    if (out.length >= max) break;
  }
  return out;
}
function countriesOf(item: any): string[] { return tagList(item?.countries); }
function modelsOf(item: any): string[] { return tagList(item?.models); }

const online = computed(() => status.value?.online === true);
const liveStats = computed<any>(() => status.value?.stats || {});
const facets = computed<any>(() => library.value?.facets || {});
const hoursLabel = computed(() => HOURS.find(h => h.value === hours.value)?.label || hours.value + 'h');
const untranslated = computed(() => amount(library.value?.stats?.untranslated));

const libCards = computed(() => {
  const s = library.value?.stats || {};
  const sources = rows(facets.value.sources);
  const categories = rows(facets.value.categories);
  const topics = rows(facets.value.topics);
  return [
    { key: 'documents', name: '已入库资料', value: amount(s.documents), unit: '条', note: `共 ${amount(library.value?.total)} 条命中当前筛选` },
    { key: 'today', name: '今日新增', value: amount(s.today), unit: '条', note: `情报 ${amount(s.intel)} · RSS ${amount(s.rss)}` },
    { key: 'sources', name: '有情报来源', value: sources.length, unit: '个', note: sources.slice(0, 4).map(x => x.name).join(' · ') || '暂无来源统计' },
    { key: 'categories', name: '分类数', value: categories.length, unit: '类', note: categories.slice(0, 4).map(x => x.name).join(' · ') || '暂无分类统计' },
    { key: 'topics', name: '主题数', value: topics.length, unit: '个', note: topics.slice(0, 4).map(x => x.name).join(' · ') || '暂无主题统计' },
  ];
});
const livePlatforms = computed(() => rows(liveStats.value.by_platform));
const liveCountries = computed(() => rows(liveStats.value.countries));
const liveModels = computed(() => rows(liveStats.value.models));
const liveCards = computed(() => {
  const s = liveStats.value;
  return [
    { key: 'items', name: '24h 条目', value: amount(s.items), unit: '条', note: '8700 近 24 小时采集' },
    { key: 'events', name: '事件簇', value: amount(s.events), unit: '簇', note: '同事件已合并' },
    { key: 'sources', name: '来源', value: livePlatforms.value.length, unit: '个', note: livePlatforms.value.slice(0, 4).map(x => x.name).join(' · ') || '暂无来源统计' },
    { key: 'countries', name: '国家/地区', value: liveCountries.value.length, unit: '个', note: liveCountries.value.slice(0, 4).map(x => x.name).join(' · ') || '暂无国家统计' },
    { key: 'models', name: '型号', value: liveModels.value.length, unit: '型', note: liveModels.value.slice(0, 4).map(x => x.name).join(' · ') || '暂无型号统计' },
  ];
});
const cards = computed(() => mode.value === 'library' ? libCards.value : liveCards.value);

const liveSections = computed<Row[]>(() => {
  const counts = new Map<string, number>();
  for (const item of liveItems.value) {
    const name = String(item?.section || '').trim();
    if (!name) continue;
    counts.set(name, (counts.get(name) || 0) + 1);
  }
  const fromFeed = [...counts.entries()].map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count);
  return cap(fromFeed.length ? fromFeed : livePlatforms.value, 8);
});
const sectionRows = computed<Row[]>(() => mode.value === 'library' ? cap(rows(facets.value.sections), 8) : liveSections.value);
const sectionTotal = computed(() => mode.value === 'library' ? amount(library.value?.total) : amount(liveStats.value.items));

const categoryRows = computed<Row[]>(() => {
  const list = mode.value === 'library' ? rows(facets.value.categories) : rows(liveStats.value.by_category);
  return cap(list, 12);
});
const sourceRows = computed<Row[]>(() => {
  const list = mode.value === 'library' ? rows(facets.value.sources) : livePlatforms.value;
  return cap(list, 20);
});
const filteredSources = computed(() => {
  const q = sourceQuery.value.trim().toLowerCase();
  return q ? sourceRows.value.filter(row => row.name.toLowerCase().includes(q)) : sourceRows.value;
});
const matrixRows = computed<Row[]>(() => {
  const list = mode.value === 'library' ? rows(facets.value.sources) : livePlatforms.value;
  return cap(list, 24);
});
const trendingRows = computed<TrendRow[]>(() => {
  if (mode.value === 'live') {
    return cap(rows(liveStats.value.top_events), 6).map(row => ({ name: row.name, count: row.count, note: '' }));
  }
  return cap(Array.isArray(trending.value) ? trending.value : [], 6).map((cluster: any) => ({
    name: String(cluster?.title || cluster?.name || '（未命名事件）'),
    count: amount(cluster?.count, 0),
    note: Array.isArray(cluster?.sources) ? cluster.sources.slice(0, 3).filter(Boolean).join(' · ') : '',
  }));
});

const visibleItems = computed<any[]>(() => mode.value === 'library'
  ? (Array.isArray(library.value?.items) ? library.value.items : [])
  : liveItems.value);

const statusText = computed(() => {
  if (mode.value === 'library') {
    if (!library.value) return loading.value ? '读取资料库' : '资料库待连接';
    return `${amount(library.value?.stats?.documents)} 条资料`;
  }
  return !status.value ? '检测中' : online.value ? '8700 在线' : '8700 离线';
});
const statusOff = computed(() => {
  if (mode.value === 'library') return !!libraryError.value;
  return !!(status.value && !online.value);
});
const subtitle = computed(() => mode.value === 'library'
  ? `资料库聚合 · 近 ${hoursLabel.value} · 命中 ${amount(library.value?.total)} 条 · 分类 ${rows(facets.value.categories).length} 类`
  : `8700 爬虫聚合 · 近 ${hoursLabel.value} · ${liveItems.value.length} 条 · 来源 ${livePlatforms.value.length} 个`);

const isEmptyLibrary = computed(() => !!library.value && amount(library.value?.total) === 0);
const emptyTitle = computed(() => {
  if (loading.value) return '正在读取…';
  if (mode.value === 'library') {
    if (libraryError.value) return '资料库读取失败';
    return isEmptyLibrary.value ? '资料库暂无已采集情报' : '当前筛选没有匹配资料';
  }
  if (liveOffline.value || (status.value && !online.value)) return '8700 情报流暂不可用';
  return '当前窗口没有情报条目';
});
const emptyHint = computed(() => {
  if (mode.value === 'library') {
    if (libraryError.value) return '检查后端服务是否在线后点「刷新」重试；已读取的资料会保留。';
    return isEmptyLibrary.value
      ? '先在「情报流」采集一轮，或把 8700 情报导入资料库后回到这里。'
      : '可切换时间档、清空分类或关键词，或切到「8700 实时」查看原始情报。';
  }
  if (liveOffline.value || (status.value && !online.value)) return '启动本机 8700 爬虫后点「刷新」重试。';
  return '可切换时间档或清空关键词后重试。';
});

function libraryQuery(): string {
  const params = new URLSearchParams({ hours: String(hours.value), limit: '120' });
  if (section.value) params.set('section', section.value);
  if (category.value) params.set('category', category.value);
  if (keyword.value.trim()) params.set('keyword', keyword.value.trim());
  if (kind.value) params.set('kind', kind.value);
  return '/intel-hub/library?' + params.toString();
}
function feedQuery(): string {
  const params = new URLSearchParams({ hours: String(hours.value), limit: '60', grouped: '1' });
  if (section.value) params.set('section', section.value);
  if (category.value) params.set('category', category.value);
  if (keyword.value.trim()) params.set('keyword', keyword.value.trim());
  return '/intel-hub/feed?' + params.toString();
}
function titleOf(item: any): string { return item?.title_zh || item?.title || '（无标题）'; }
function originOf(item: any): string {
  if (item?.title_zh && item?.title && item.title_zh !== item.title) return String(item.title);
  return '';
}
function descOf(item: any): string { return item?.desc_zh || item?.desc || ''; }
function sourceName(item: any): string {
  if (item?.source) return String(item.source);
  const list = Array.isArray(item?.sources) ? item.sources : [];
  return list.map((s: any) => typeof s === 'string' ? s : String(s?.name ?? s?.title ?? '')).filter(Boolean).slice(0, 2).join(' · ');
}
function snippetOf(item: any): string { return String(item?.desc_zh || item?.snippet || descOf(item) || ''); }
function kindLabel(value: string): string { return KIND_TEXT[value] || value; }
function countOf(item: any): number { return amount(item?.count, 0); }
function itemKey(item: any, index: number): string { return String(item?.id || item?.url || item?.cluster_id || index); }
function initials(value: string): string {
  const text = String(value || '').trim();
  if (!text) return '?';
  if (/[\u4e00-\u9fa5]/.test(text)) return text.slice(0, 2);
  const parts = text.split(/[^A-Za-z0-9]+/).filter(Boolean);
  return (parts.slice(0, 2).map(part => part[0]).join('') || text.slice(0, 2)).toUpperCase();
}

let stopped = false;
let libraryEpoch = 0;
let trendEpoch = 0;
let statusEpoch = 0;
let feedEpoch = 0;
let keywordTimer: ReturnType<typeof setTimeout> | undefined;
let syncTimer: ReturnType<typeof setTimeout> | undefined;
let noticeTimer: ReturnType<typeof setTimeout> | undefined;
let autoTimer: ReturnType<typeof setInterval> | undefined;
let quiet = false;

function message(text: string, error = false) {
  notice.value = { text, error };
  if (noticeTimer) clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { notice.value = null; }, error ? 9000 : 5000);
}

async function loadLibrary() {
  const epoch = ++libraryEpoch;
  loading.value = true;
  try {
    const data: any = await api(libraryQuery());
    if (epoch !== libraryEpoch) return;
    library.value = data && typeof data === 'object' ? data : { total: 0, items: [], facets: {}, stats: {} };
    libraryError.value = '';
  } catch (e: any) {
    if (epoch !== libraryEpoch) return;
    libraryError.value = e?.message || '资料库读取失败';
  } finally {
    if (epoch === libraryEpoch) loading.value = false;
  }
  void loadTrending();
}
async function loadTrending() {
  const epoch = ++trendEpoch;
  try {
    const params = new URLSearchParams({ hours: String(hours.value), limit: '6' });
    const data: any = await api('/intel-hub/library/trending?' + params.toString());
    if (epoch !== trendEpoch) return;
    trending.value = Array.isArray(data?.clusters) ? data.clusters : [];
  } catch {
    if (epoch === trendEpoch) trending.value = [];
  }
}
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
      liveOffline.value = true;
      liveError.value = data.error || '8700 情报流暂不可用';
    } else {
      liveOffline.value = false;
      liveError.value = '';
      liveItems.value = Array.isArray(data?.items) ? data.items : [];
    }
  } catch (e: any) {
    if (epoch !== feedEpoch) return;
    liveOffline.value = true;
    liveError.value = e?.message || '情报流读取失败';
  } finally {
    if (epoch === feedEpoch) loading.value = false;
  }
}

async function reload() {
  if (mode.value === 'library') { await loadLibrary(); return; }
  await Promise.all([loadStatus(), loadFeed()]);
}
function setMode(next: Mode) {
  if (mode.value === next) return;
  quiet = true;
  mode.value = next;
  section.value = '';
  category.value = '';
  trending.value = [];
  quiet = false;
  drawer.value = { ...drawer.value, open: false };
  void reload();
}

const startingCrawler = ref(false);
const crawlerError = ref('');

async function startCrawler() {
  if (startingCrawler.value) return;
  startingCrawler.value = true;
  crawlerError.value = '';
  try {
    const result: any = await post('/intel-hub/service/start');
    if (result?.started) {
      message(result.message || '爬虫服务已启动');
      await reload();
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
    const result: any = await post('/intel-hub/collect', { project_id: props.projectId, per: 15, import_after: true });
    if (!result?.sync_id) throw new Error('未返回采集任务编号');
    sync.value = { id: result.sync_id, status: result.status || 'RUNNING' };
    message('已触发 8700 采集，完成后自动刷新');
    scheduleSync();
  } catch (e: any) {
    busy.value = false;
    message(e?.message || '采集启动失败', true);
  }
}
function scheduleSync() {
  if (syncTimer) clearTimeout(syncTimer);
  if (!stopped) syncTimer = setTimeout(() => { void tickSync(); }, 2000);
}
async function tickSync() {
  const current = sync.value;
  if (!current?.id || stopped) return;
  const id = current.id;
  try {
    const data: any = await api('/intel-hub/sync/' + id);
    if (stopped || sync.value?.id !== id) return;
    const next = data?.status || 'RUNNING';
    sync.value = { ...current, status: next };
    if (next === 'SUCCEEDED') {
      busy.value = false;
      message('采集完成，情报大屏已刷新');
      emit('refresh');
      await reload();
    } else if (next === 'FAILED' || next === 'CANCELED') {
      busy.value = false;
      message(next === 'FAILED' ? '采集失败，请稍后重试' : '采集已取消', true);
    } else {
      scheduleSync();
    }
  } catch (e: any) {
    if (stopped || sync.value?.id !== id) return;
    busy.value = false;
    message(e?.message || '采集状态查询失败', true);
  }
}

function openItem(item: any) {
  const libraryMode = mode.value === 'library';
  drawer.value = { open: true, loading: libraryMode && !!item?.id, mode: mode.value, item, detail: null, error: '' };
  evidenceSaved.value = false;
  evidenceError.value = '';
  quoteEdited.value = false;
  prefillQuote();
  if (libraryMode && item?.id) void loadDetail(item.id);
}
async function loadDetail(id: string) {
  const target = drawer.value;
  try {
    const data: any = await api('/intel-hub/library/item/' + encodeURIComponent(id));
    if (drawer.value !== target) return;
    drawer.value = { ...target, loading: false, detail: data, error: '' };
    if (!quoteEdited.value) prefillQuote();
  } catch (e: any) {
    if (drawer.value !== target) return;
    drawer.value = { ...target, loading: false, detail: target.detail, error: e?.message || '详情读取失败' };
  }
}
function closeDrawer() { drawer.value = { ...drawer.value, open: false }; }
const drawerTitle = computed(() => drawer.value.detail?.title || titleOf(drawer.value.item));
const drawerText = computed(() => {
  const d = drawer.value;
  if (d.mode === 'library') {
    if (d.error) return '';
    return String(d.detail?.content || d.item?.snippet || '（无正文）');
  }
  return [descOf(d.item), originOf(d.item)].filter(Boolean).join('\n\n') || '（无摘要）';
});
const drawerUrl = computed(() => {
  const d = drawer.value;
  return String((d.mode === 'library' ? d.detail?.url : '') || d.item?.url || '');
});
const drawerTags = computed(() => {
  const item = drawer.value.item || {};
  const detail = drawer.value.detail || {};
  const tags = [
    KIND_TEXT[detail.kind || item.kind] || '',
    detail.source || item.source || sourceName(item),
    detail.section || item.section || '',
    detail.category || item.category || '',
    detail.topic || item.topic || '',
  ];
  return tags.map(tag => String(tag || '')).filter(Boolean);
});
function openHub() { window.open('http://127.0.0.1:8700/intel', '_blank'); }

// ---- 翻译未译 / 补标签（组件内 toast，不碰 App 全局提示） ----
async function translateMissing() {
  if (translating.value) return;
  translating.value = true;
  try {
    const result: any = await post('/intel-hub/library/translate', { limit: 20, kind: 'rss' });
    const done = amount(result?.translated, 0);
    const remain = result?.remaining === undefined || result?.remaining === null
      ? amount(library.value?.stats?.untranslated)
      : amount(result.remaining);
    message(`已翻译 ${done} 条，剩 ${remain} 条`);
    await loadLibrary();
  } catch (e: any) {
    message(e?.message || '翻译失败，请检查模型配置', true);
  } finally {
    translating.value = false;
  }
}
async function enrichTags() {
  if (enriching.value) return;
  enriching.value = true;
  try {
    const result: any = await post('/intel-hub/library/enrich', { limit: 800 });
    message(`更新 ${amount(result?.updated, 0)} 条标签`);
    await loadLibrary();
  } catch (e: any) {
    message(e?.message || '补标签失败', true);
  } finally {
    enriching.value = false;
  }
}

// ---- 全屏：对看板根元素 requestFullscreen / exitFullscreen ----
const fullscreenSupported = computed(() => {
  if (typeof document === 'undefined') return false;
  const el: any = boardRoot.value || document.documentElement;
  return typeof el?.requestFullscreen === 'function' && typeof document.exitFullscreen === 'function';
});
function syncFullscreen() { fullscreen.value = !!document.fullscreenElement; }
async function toggleFullscreen() {
  if (!fullscreenSupported.value) { message('当前浏览器不支持全屏', true); return; }
  const active = fullscreen.value || !!document.fullscreenElement;
  const el: any = boardRoot.value || document.documentElement;
  try {
    if (active) {
      await document.exitFullscreen();
      fullscreen.value = false;
    } else {
      await el.requestFullscreen();
      fullscreen.value = true;
    }
  } catch (e: any) {
    message(e?.message || '全屏切换失败', true);
    syncFullscreen();
  }
}

// ---- 自动刷新（60s）：实时模式保持不自动拉资料库 ----
function stopAutoRefresh() {
  if (autoTimer) { clearInterval(autoTimer); autoTimer = undefined; }
}
function setAutoRefresh(on: boolean) {
  autoRefresh.value = on;
  stopAutoRefresh();
  if (on && !stopped) {
    autoTimer = setInterval(() => {
      if (mode.value === 'library') void loadLibrary();
    }, AUTO_REFRESH_MS);
  }
}
function toggleAutoRefresh() { setAutoRefresh(!autoRefresh.value); }

// ---- 建为证据 ----
const evidenceVersion = computed(() => String(drawer.value.detail?.version_id || drawer.value.item?.version_id || ''));
function drawerGeo(kind: 'countries' | 'models'): string[] {
  const detail = drawer.value.detail || {};
  const item = drawer.value.item || {};
  const fromDetail = tagList(detail[kind]);
  return fromDetail.length ? fromDetail : tagList(item[kind]);
}
const drawerCountries = computed(() => drawerGeo('countries'));
const drawerModels = computed(() => drawerGeo('models'));
function evidenceBody(): string {
  const d = drawer.value;
  return String(d.detail?.content || d.item?.snippet || '');
}
function prefillQuote() { quote.value = evidenceBody().slice(0, QUOTE_CHARS); }
async function createEvidence() {
  if (savingEvidence.value) return;
  const versionId = evidenceVersion.value;
  if (!versionId) { evidenceError.value = '未取到资料版本编号，无法建证据'; message(evidenceError.value, true); return; }
  if (!quote.value.trim()) { evidenceError.value = '摘录不能为空'; message(evidenceError.value, true); return; }
  savingEvidence.value = true;
  evidenceError.value = '';
  try {
    await post('/evidence', { project_id: props.projectId, version_id: versionId, quote: quote.value, note: '情报流摘录' });
    evidenceSaved.value = true;
    message('已建为证据');
  } catch (e: any) {
    evidenceError.value = e?.message || '建证据失败';
    message(evidenceError.value, true);
  } finally {
    savingEvidence.value = false;
  }
}
function gotoLibraryEvidence() {
  location.hash = 'library';
  if (typeof window !== 'undefined' && typeof window.dispatchEvent === 'function') {
    try { window.dispatchEvent(new HashChangeEvent('hashchange')); }
    catch { window.dispatchEvent(new Event('hashchange')); }
  }
}

watch([hours, section, category, kind], () => { if (quiet) return; void reload(); }, { flush: 'sync' });
watch(keyword, () => {
  if (keywordTimer) clearTimeout(keywordTimer);
  keywordTimer = setTimeout(() => { void reload(); }, 400);
});
watch(() => props.projectId, () => { void reload(); });

onMounted(() => {
  document.addEventListener('fullscreenchange', syncFullscreen);
  void reload();
});
onUnmounted(() => {
  stopped = true;
  libraryEpoch++;
  trendEpoch++;
  statusEpoch++;
  feedEpoch++;
  if (keywordTimer) clearTimeout(keywordTimer);
  if (syncTimer) clearTimeout(syncTimer);
  if (noticeTimer) clearTimeout(noticeTimer);
  stopAutoRefresh();
  document.removeEventListener('fullscreenchange', syncFullscreen);
});
</script>

<template>
  <section ref="boardRoot" class="ib">
    <header class="ib-top">
      <div class="ib-brand">
        <span class="ib-kicker">DEFENSE INTEL CENTER</span>
        <div class="ib-title-row">
          <h2>防务情报大屏</h2>
          <span class="ib-status"><i :class="['ib-dot', { off: statusOff }]"></i>{{ statusText }}</span>
        </div>
        <p class="ib-sub">{{ subtitle }}</p>
      </div>
      <div class="ib-top-right">
        <div class="ib-switch" role="group" aria-label="数据源">
          <button :class="['ib-switch-btn', { on: mode === 'library' }]" @click="setMode('library')">资料库</button>
          <button :class="['ib-switch-btn', { on: mode === 'live' }]" @click="setMode('live')">8700 实时</button>
        </div>
        <div class="ib-actions">
          <button class="ib-btn" :disabled="loading" @click="reload"><RefreshCw :size="13" :class="{ spinning: loading }" />刷新</button>
          <button class="ib-btn accent" :disabled="busy" @click="collect"><Play :size="13" />采集一轮</button>
          <button v-if="sync?.id" class="ib-btn" @click="emit('track',sync.id)">查看工作流</button>
          <button class="ib-btn ghost" @click="openHub"><ExternalLink :size="13" />打开 8700</button>
        </div>
        <div class="ib-actions ib-actions-tools" role="group" aria-label="资料增强">
          <button class="ib-btn" data-act="translate" :disabled="translating" :title="'翻译 RSS 未译标题与摘要（每次 20 条）'" @click="translateMissing">
            <Languages :size="13" :class="{ spinning: translating }" />翻译未译<em v-if="untranslated > 0" class="ib-badge">{{ untranslated }}</em>
          </button>
          <button class="ib-btn" data-act="enrich" :disabled="enriching" title="匹配 8700 情报并抽取国家/型号标签（最多 800 条）" @click="enrichTags">
            <Tags :size="13" :class="{ spinning: enriching }" />补标签
          </button>
          <button class="ib-btn ghost" data-act="fullscreen" :disabled="!fullscreenSupported" :title="fullscreenSupported ? '看板全屏显示' : '当前浏览器不支持全屏'" @click="toggleFullscreen">
            <Minimize2 v-if="fullscreen" :size="13" /><Maximize2 v-else :size="13" />{{ fullscreen ? '退出全屏' : '全屏' }}
          </button>
          <button :class="['ib-btn', 'ghost', 'ib-auto', { on: autoRefresh }]" data-act="auto" :aria-pressed="autoRefresh" :title="'每 60 秒重拉资料库'" @click="toggleAutoRefresh">
            <Timer :size="13" />自动刷新<em class="ib-badge subtle">60s</em>
          </button>
        </div>
      </div>
    </header>

    <div class="ib-stats">
      <div v-for="card in cards" :key="card.key" class="ib-stat">
        <span class="ib-stat-name">{{ card.name }}</span>
        <strong>{{ card.value }}<small>{{ card.unit }}</small></strong>
        <span class="ib-stat-note" :title="card.note">{{ card.note }}</span>
      </div>
    </div>

    <div v-if="notice" :class="['ib-notice', { error: notice.error }]">
      <AlertCircle :size="14" /><span>{{ notice.text }}</span>
    </div>

    <div v-if="mode === 'library' && libraryError" class="ib-alert">
      <AlertCircle :size="15" />
      <div><strong>资料库读取失败</strong><p>{{ libraryError }}；下方保留上次读取的资料。</p></div>
      <button class="ib-btn" :disabled="loading" @click="reload">重试</button>
    </div>
    <div v-else-if="mode === 'live' && status && !online" class="ib-alert">
      <AlertCircle :size="15" />
      <div><strong>8700 爬虫未启动</strong><p>无法连接 http://127.0.0.1:8700；点「启动爬虫服务」拉起本机爬虫，就绪后自动刷新。<span v-if="crawlerError" class="ib-crawler-error">{{ crawlerError }}</span></p></div>
      <button class="ib-btn accent" :disabled="startingCrawler || loading" @click="startCrawler">{{ startingCrawler ? '正在启动…' : '启动爬虫服务' }}</button>
      <button class="ib-btn" :disabled="loading || startingCrawler" @click="reload">重试</button>
    </div>
    <div v-else-if="mode === 'live' && liveOffline" class="ib-alert">
      <AlertCircle :size="15" />
      <div><strong>8700 情报流读取失败</strong><p>{{ liveError || '8700 情报流暂不可用' }}；列表保留上次数据。</p></div>
      <button class="ib-btn" :disabled="loading" @click="reload">重试</button>
    </div>

    <nav class="ib-sections" aria-label="栏目">
      <button :class="['ib-tab', { on: !section }]" @click="section = ''">全部<em>{{ sectionTotal }}</em></button>
      <button v-for="row in sectionRows" :key="row.name" :class="['ib-tab', { on: section === row.name }]" @click="section = section === row.name ? '' : row.name">{{ row.name }}<em>{{ row.count }}</em></button>
    </nav>

    <div class="ib-grid">
      <aside class="ib-col ib-left">
        <section class="ib-panel">
          <div class="ib-panel-head"><h3>分类计数</h3><span>{{ categoryRows.length }}</span></div>
          <button v-for="row in categoryRows" :key="row.name" :class="['ib-row', { on: category === row.name }]" @click="category = category === row.name ? '' : row.name">
            <span class="ib-row-name">{{ row.name }}</span><span class="ib-row-count">{{ row.count }}</span>
          </button>
          <p v-if="!categoryRows.length" class="ib-hint">暂无分类统计</p>
        </section>
        <section class="ib-panel">
          <div class="ib-panel-head"><h3>信源计数</h3><span>{{ filteredSources.length }}</span></div>
          <label class="ib-search">
            <Search :size="12" />
            <input v-model="sourceQuery" aria-label="信源搜索" placeholder="搜索信源">
          </label>
          <div v-for="row in filteredSources" :key="row.name" class="ib-row static">
            <span class="ib-row-name">{{ row.name }}</span><span class="ib-row-count">{{ row.count }}</span>
          </div>
          <p v-if="!filteredSources.length" class="ib-hint">没有匹配的信源</p>
        </section>
      </aside>

      <section class="ib-col ib-center">
        <div class="ib-toolbar">
          <label class="ib-field">
            <Search :size="12" />
            <input v-model="keyword" aria-label="关键词" placeholder="关键词：型号、国家、装备…" @keyup.enter="reload">
          </label>
          <div class="ib-chips" role="group" aria-label="时间档">
            <button v-for="option in HOURS" :key="option.value" :class="['ib-chip', { on: hours === option.value }]" @click="hours = option.value">{{ option.label }}</button>
          </div>
          <div v-if="mode === 'library'" class="ib-chips" role="group" aria-label="类型">
            <button v-for="option in KINDS" :key="option.value || 'all'" :class="['ib-chip', { on: kind === option.value }]" @click="kind = option.value">{{ option.label }}</button>
          </div>
          <span class="ib-count">{{ visibleItems.length }} 条</span>
        </div>

        <div class="ib-feed">
          <div v-if="!visibleItems.length" class="ib-empty">
            <strong>{{ emptyTitle }}</strong>
            <p>{{ emptyHint }}</p>
          </div>
          <button v-for="(item, index) in visibleItems" :key="itemKey(item, index)" class="ib-card" @click="openItem(item)">
            <div class="ib-card-meta">
              <span class="ib-time">{{ date(item.published_at || item.imported_at || item.time) }}</span>
              <span v-if="sourceName(item)" class="ib-src">{{ sourceName(item) }}</span>
              <span v-if="item.kind" class="ib-tag kind">{{ kindLabel(item.kind) }}</span>
              <span v-if="item.category" class="ib-tag">{{ item.category }}</span>
              <span v-if="item.topic" class="ib-tag">{{ item.topic }}</span>
              <span v-for="tag in countriesOf(item)" :key="'c-' + tag" class="ib-tag geo">{{ tag }}</span>
              <span v-for="tag in modelsOf(item)" :key="'m-' + tag" class="ib-tag model">{{ tag }}</span>
              <span v-if="countOf(item) > 1" class="ib-tag cluster">{{ countOf(item) }} 条同事件</span>
            </div>
            <h4 class="ib-card-title">{{ titleOf(item) }}</h4>
            <p v-if="originOf(item)" class="ib-card-origin">{{ originOf(item) }}</p>
            <p v-if="snippetOf(item)" class="ib-card-snippet">{{ snippetOf(item) }}</p>
            <div class="ib-card-foot">
              <span>{{ item.section || '未分板块' }}<template v-if="item.chars"> · {{ item.chars }} 字符</template></span>
              <span class="ib-more">展开详情 →</span>
            </div>
          </button>
        </div>
      </section>

      <aside class="ib-col ib-right">
        <section class="ib-panel">
          <div class="ib-panel-head"><h3>重点事件</h3><span>{{ trendingRows.length }}</span></div>
          <div v-for="(row, index) in trendingRows" :key="index + row.name" class="ib-trend">
            <span class="ib-trend-rank">{{ String(index + 1).padStart(2, '0') }}</span>
            <div class="ib-trend-body">
              <strong>{{ row.name }}</strong>
              <small v-if="row.note">{{ row.note }}</small>
            </div>
            <span class="ib-trend-count">{{ row.count }}</span>
          </div>
          <p v-if="!trendingRows.length" class="ib-hint">暂无事件簇统计</p>
        </section>
        <section class="ib-panel">
          <div class="ib-panel-head"><h3>信源矩阵</h3><span>{{ matrixRows.length }}</span></div>
          <div class="ib-matrix">
            <div v-for="row in matrixRows" :key="row.name" class="ib-cell" :title="row.name + ' · ' + row.count">
              <span>{{ initials(row.name) }}</span><em>{{ row.count }}</em>
            </div>
          </div>
          <p v-if="!matrixRows.length" class="ib-hint">暂无信源统计</p>
        </section>
      </aside>
    </div>

    <div v-if="drawer.open" class="ib-drawer-mask" @click.self="closeDrawer">
      <aside class="ib-drawer" role="dialog" aria-label="情报详情">
        <header class="ib-drawer-head">
          <div>
            <span class="ib-kicker">INTEL DETAIL</span>
            <h3>{{ drawerTitle }}</h3>
            <div class="ib-drawer-meta">
              <span v-for="tag in drawerTags" :key="tag" class="ib-tag">{{ tag }}</span>
              <span v-for="tag in drawerCountries" :key="'dc-' + tag" class="ib-tag geo">{{ tag }}</span>
              <span v-for="tag in drawerModels" :key="'dm-' + tag" class="ib-tag model">{{ tag }}</span>
              <span v-if="drawer.item?.published_at || drawer.item?.time" class="ib-time">{{ date(drawer.item?.published_at || drawer.item?.time) }}</span>
            </div>
          </div>
          <button class="ib-btn ib-close" aria-label="关闭详情" @click="closeDrawer"><X :size="14" /></button>
        </header>
        <div class="ib-drawer-body">
          <p v-if="drawer.loading" class="ib-hint">正在读取全文…</p>
          <template v-else>
          <p v-if="drawer.error" class="ib-alert-text">{{ drawer.error }}</p>
          <section v-if="drawer.mode === 'library'" class="ib-evidence" aria-label="建为证据">
            <div class="ib-evidence-head">
              <h4>建为证据</h4>
              <span class="ib-hint">摘录须与原文完全一致</span>
            </div>
            <textarea v-model="quote" class="ib-quote" aria-label="证据摘录" rows="4" placeholder="从正文中摘录一句可定位的证据" @input="quoteEdited = true"></textarea>
            <p v-if="!evidenceVersion" class="ib-hint">未取到资料版本编号（version_id），暂不能建证据。</p>
            <p v-if="evidenceError" class="ib-alert-text">{{ evidenceError }}</p>
            <div class="ib-evidence-foot">
              <button class="ib-btn accent" data-act="evidence" :disabled="!evidenceVersion || savingEvidence" @click="createEvidence">
                <ShieldCheck :size="13" />{{ savingEvidence ? '正在保存…' : '建为证据' }}
              </button>
              <button v-if="evidenceSaved" class="ib-btn" data-act="evidence-goto" @click="gotoLibraryEvidence">去资料与证据查看</button>
              <span class="ib-hint">note：情报流摘录</span>
            </div>
          </section>
          <pre v-if="!drawer.error" class="ib-drawer-text">{{ drawerText }}</pre>
          </template>
        </div>
        <footer class="ib-drawer-foot">
          <a v-if="drawerUrl" :href="drawerUrl" target="_blank" rel="noopener noreferrer" class="ib-btn accent">打开原文链接</a>
          <span class="ib-hint">{{ drawer.mode === 'library' ? '资料库正文' : '8700 实时摘要' }}</span>
        </footer>
      </aside>
    </div>
  </section>
</template>
