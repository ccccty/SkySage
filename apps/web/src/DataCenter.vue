<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { ArrowRight, ChevronLeft, ChevronRight, Database, Download, ExternalLink, FileText, Search, X } from 'lucide-vue-next';
import { api, date, label, post, size } from './api';
import { pageUrl, readHash, workbenchDocument } from './portalRoutes';

const props = defineProps<{ projectId: string }>();
const categories = {
  '': '全部', documents: '项目资料', manuscripts: '研究稿件', datasets: '仿真数据集',
  artifacts: '文件产物', crawler: '爬取记录', jobs: '任务记录',
};
type Category = Exclude<keyof typeof categories, ''>;
interface Entry { id: string; title: string; category: Category; detail: string; created_at: string; bytes: number; version: string }
interface Catalog { items: Entry[]; counts: Record<Category, number>; total: number; page: number; limit: number; crawler_ready: boolean }
interface CrawlerEntry {
  platform: string; item_id: string; title: string; content: string; url: string;
  first_seen: string; last_seen: string; importable: boolean;
}
const kind = ref<keyof typeof categories>('');
const pending = ref('');
const search = ref('');
const page = ref(1);
const data = ref<Catalog>();
const loading = ref(false);
const error = ref('');
const raw = ref<CrawlerEntry>();
const rawLoading = ref(false);
const adding = ref(false);
const rawNotice = ref('');
const rawLink = ref('');
const revising = ref(false);
const revisionNotice = ref('');
const revisionError = ref(false);
let catalogRequest: AbortController | undefined;
let sourceRequest: AbortController | undefined;
const pages = computed(() => Math.max(1, Math.ceil((data.value?.total || 0) / (data.value?.limit || 20))));

async function load() {
  catalogRequest?.abort();
  const signal = (catalogRequest = new AbortController()).signal;
  loading.value = true;
  error.value = '';
  const params = new URLSearchParams({ project_id: props.projectId, kind: kind.value, q: search.value, page: String(page.value) });
  try {
    const result = await api<Catalog>('/data-catalog?' + params, { signal });
    if (!signal.aborted) data.value = result;
  } catch (err) {
    if (!signal.aborted) error.value = (err as Error).message;
  } finally {
    if (!signal.aborted) loading.value = false;
  }
}
function filter(next: keyof typeof categories) {
  kind.value = next;
  page.value = 1;
  search.value = pending.value.trim();
  void load();
}
function turnPage(next: number) { page.value = next; void load(); }
function link(row: Entry) {
  if (row.category === 'documents') return workbenchDocument(props.projectId, row.id);
  if (row.category === 'manuscripts') return pageUrl(row.detail, { project: props.projectId, manuscript: row.id });
  if (row.category === 'datasets') return pageUrl('simulation', { project: props.projectId });
  if (row.category === 'jobs') return pageUrl('jobs', { project: props.projectId, job: row.id });
  return '/api/v1/artifacts/' + encodeURIComponent(row.id) + '/download';
}
function closeRaw() {
  sourceRequest?.abort();
  rawLoading.value = false;
  adding.value = false;
  raw.value = undefined;
  rawNotice.value = '';
  rawLink.value = '';
}
async function openRaw(platform: string, itemId: string) {
  closeRaw();
  const signal = (sourceRequest = new AbortController()).signal;
  rawLoading.value = true;
  const params = new URLSearchParams({ platform, item_id: itemId });
  try {
    const result = await api<CrawlerEntry>('/data-catalog/crawler?' + params, { signal });
    if (!signal.aborted) raw.value = result;
  } catch (err) {
    if (!signal.aborted) rawNotice.value = (err as Error).message;
  } finally {
    if (!signal.aborted) rawLoading.value = false;
  }
}
async function importRaw(item: CrawlerEntry) {
  const signal = sourceRequest?.signal;
  adding.value = true;
  rawNotice.value = '';
  try {
    const result = await post('/data-catalog/crawler/import', { project_id: props.projectId, platform: item.platform, item_id: item.item_id });
    if (signal?.aborted) return;
    rawLink.value = workbenchDocument(props.projectId, result.document_id, result.version_id);
    rawNotice.value = result.duplicate ? '该资料已在当前项目中。' : '已加入项目资料，可在门户检索并摘录证据。';
    void load();
  } catch (err) {
    if (!signal?.aborted) rawNotice.value = (err as Error).message;
  } finally {
    if (!signal?.aborted) adding.value = false;
  }
}
async function refreshReading() {
  revising.value = true;
  revisionNotice.value = '';
  revisionError.value = false;
  try {
    const completed = await post('/intel-hub/library/readability', { project_id: props.projectId, fetch_limit: 12 });
    revisionNotice.value = `已整理 ${completed.updated} 条，补抓正文 ${completed.extracted} 条，${completed.leads} 条暂存为线索。`;
    void load();
  } catch (err) {
    revisionError.value = true;
    revisionNotice.value = (err as Error).message;
  } finally {
    revising.value = false;
  }
}
onMounted(() => {
  const { params } = readHash(location.hash);
  const platform = params.get('platform');
  const item = params.get('item');
  if (platform && item) {
    kind.value = 'crawler';
    void openRaw(platform, item);
  }
  void load();
});
onUnmounted(() => { catalogRequest?.abort(); sourceRequest?.abort(); });
</script>

<template>
  <section class="panel data-catalog">
    <div class="panel-heading">
      <div><h3><Database :size="18" />平台数据库目录</h3><small>项目资料与产物按当前项目显示，爬取记录来自共享采集库。</small></div>
      <form class="data-search" @submit.prevent="filter(kind)">
        <input v-model="pending" aria-label="搜索统一数据目录" maxlength="200" placeholder="输入名称、类型或来源">
        <button class="button primary small"><Search :size="15" />查询</button>
      </form>
    </div>
    <div class="data-tabs" aria-label="数据类型">
      <button v-for="(title, category) in categories" :key="category" class="button small" :class="kind === category ? 'primary' : 'secondary'" :aria-pressed="kind === category" @click="filter(category)">{{ title }}<span v-if="category && data?.counts[category]"> {{ data.counts[category].toLocaleString() }}</span></button>
    </div>
    <div class="data-reading">
      <button class="button secondary small" :disabled="revising" @click="refreshReading">{{ revising ? '正在整理情报正文…' : '补齐情报正文' }}</button>
      <span v-if="revisionNotice" :role="revisionError ? 'alert' : 'status'">{{ revisionNotice }}</span>
    </div>
    <p v-if="data && !data.crawler_ready" class="helper data-note">爬虫由平台启动后，历史爬取记录与新数据将在同一数据库中管理。<a href="#intel-feed">打开情报流</a></p>
    <div v-if="error" class="empty compact" role="alert">{{ error }} <button class="button secondary small" @click="load">重试</button></div>
    <div v-else-if="loading" class="empty compact" role="status">正在读取数据…</div>
    <div v-else-if="!data?.items.length" class="empty compact">没有符合条件的记录。</div>
    <div v-else class="data-list">
      <article v-for="row in data.items" :key="row.category + ':' + row.detail + ':' + row.id">
        <FileText :size="17" />
        <div><strong>{{ label(row.title) }}</strong><small>{{ categories[row.category] }} · {{ label(row.detail) }}<span v-if="row.version"> · v{{ row.version }}</span><span v-if="row.bytes"> · {{ size(row.bytes) }}</span> · {{ date(row.created_at) }}</small></div>
        <button v-if="row.category === 'crawler'" class="button secondary small" @click="openRaw(row.detail, row.id)">查看<ArrowRight :size="14" /></button>
        <a v-else class="button secondary small" :href="link(row)">{{ row.category === 'artifacts' ? '下载' : '打开' }}<Download v-if="row.category === 'artifacts'" :size="14" /><ArrowRight v-else :size="14" /></a>
      </article>
    </div>
    <div v-if="data && data.total" class="data-paging">
      <span>{{ data.total.toLocaleString() }} 条记录 · 第 {{ page }} / {{ pages }} 页</span>
      <button class="button secondary small" :disabled="page <= 1 || loading" @click="turnPage(page - 1)"><ChevronLeft :size="16" />上一页</button>
      <button class="button secondary small" :disabled="page >= pages || loading" @click="turnPage(page + 1)">下一页<ChevronRight :size="16" /></button>
    </div>
  </section>
  <div v-if="raw || rawLoading || rawNotice" class="drawer-backdrop" @click.self="closeRaw">
    <aside class="drawer data-drawer" role="dialog" aria-modal="true" aria-label="爬取记录" @keydown.esc="closeRaw">
      <div class="drawer-heading"><h3>{{ raw?.title || '爬取记录' }}</h3><button class="icon-btn" aria-label="关闭爬取记录" @click="closeRaw"><X :size="19" /></button></div>
      <div class="drawer-body">
        <p v-if="rawLoading" role="status">正在读取爬取记录…</p>
        <template v-if="raw">
          <p class="helper">{{ raw.platform }} · 首次采集 {{ date(raw.first_seen) }} · 最近更新 {{ date(raw.last_seen) }}</p>
          <div class="button-row">
            <a v-if="raw.url" class="button secondary small" :href="raw.url" target="_blank" rel="noopener noreferrer">打开原始来源<ExternalLink :size="14" /></a>
            <a v-if="rawLink" class="button primary small" :href="rawLink">打开资料与证据<ArrowRight :size="14" /></a>
            <button v-else-if="raw.importable" class="button primary small" :disabled="adding" @click="importRaw(raw)">{{ adding ? '加入中…' : '加入当前项目' }}</button>
          </div>
          <pre>{{ raw.content || '没有保存正文' }}</pre>
        </template>
        <p v-if="rawNotice" role="status">{{ rawNotice }}</p>
      </div>
    </aside>
  </div>
</template>

<style scoped>
.data-catalog .panel-heading { flex-wrap: wrap; gap: 12px; }
.data-catalog h3 { display:flex; align-items:center; gap:8px; }
.data-catalog small { color:var(--text-3); }
.data-search { display:flex; gap:8px; flex-wrap:wrap; }
.data-search input { min-width:0; border:1px solid var(--line-strong); padding:7px 10px; border-radius:var(--r); }
.data-tabs, .data-paging { display:flex; flex-wrap:wrap; gap:8px; padding:12px 16px; align-items:center; }
.data-reading { display:flex; align-items:center; flex-wrap:wrap; gap:10px; margin:0 16px 12px; }
.data-note { margin:0 16px 12px; }
.data-note a { text-decoration:underline; }
.data-list article { display:grid; grid-template-columns:auto minmax(0,1fr) auto; align-items:center; gap:12px; border-top:1px solid var(--line); padding:12px 16px; }
.data-list strong { display:block; overflow-wrap:anywhere; }
.data-list small { display:block; margin-top:4px; overflow-wrap:anywhere; }
.data-paging span { margin-right:auto; }
.data-drawer { color:var(--text-1); }
.data-drawer pre { white-space:pre-wrap; overflow-wrap:anywhere; font:inherit; max-height:52vh; overflow:auto; }
</style>

