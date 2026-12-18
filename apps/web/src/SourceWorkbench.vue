<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import { api, post } from './api';
import { AlertCircle, Check, CheckCheck, Loader2, Play, Plus, Radar, RefreshCw, Search } from 'lucide-vue-next';

const props = defineProps<{ projectId: string }>();
const emit = defineEmits<{ refresh: [] }>();

type SourceRow = {
  id: string;
  sourceId?: string;
  name: string;
  url: string;
  section: string;
  platform: string;
  items: number;
  inProject: boolean;
  kind: string;
  reachable: boolean;
  importable: boolean;
};
type JoinResult = { imported: number; skipped: number; failed: number; joinedIds: string[]; error: string };

const MAX_RENDER = 200;
const MAX_JOIN_ALL = 200;
const CHUNK = 50;

const rows = ref<SourceRow[]>([]);
const loading = ref(false);
const error = ref('');
const query = ref('');
const section = ref('');
const onlyUnjoined = ref(false);
const selected = ref<string[]>([]);
const busy = ref(false);
const progress = ref<{ done: number; total: number } | null>(null);
const collecting = ref<string[]>([]);
const notice = ref('');
const noticeTone = ref<'ok' | 'error'>('ok');
const mode = ref<'hub' | 'catalog'>('hub');
const importSupported = ref(true);
let epoch = 0;

const total = computed(() => rows.value.length);
const joinedCount = computed(() => rows.value.filter((row) => row.inProject).length);
const activeCount = computed(() => rows.value.filter((row) => row.items > 0).length);
const sectionOptions = computed(() => {
  const counts = new Map<string, number>();
  rows.value.forEach((row) => {
    if (row.section) counts.set(row.section, (counts.get(row.section) || 0) + 1);
  });
  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], 'zh-CN'))
    .slice(0, 12)
    .map(([name, count]) => ({ name, count }));
});
const filtered = computed(() => {
  const keyword = query.value.trim().toLowerCase();
  return rows.value.filter((row) => {
    if (section.value && row.section !== section.value) return false;
    if (onlyUnjoined.value && row.inProject) return false;
    if (keyword) {
      const haystack = (row.name + ' ' + row.platform).toLowerCase();
      if (!haystack.includes(keyword)) return false;
    }
    return true;
  });
});
const visible = computed(() => filtered.value.slice(0, MAX_RENDER));
const unjoinedFiltered = computed(() => filtered.value.filter((row) => !row.inProject && row.importable));
const joinAllTargets = computed(() => unjoinedFiltered.value.slice(0, MAX_JOIN_ALL));

function asText(value: unknown): string {
  if (typeof value === 'string') return value;
  if (typeof value === 'number') return String(value);
  return '';
}
function asCount(value: unknown): number {
  if (Array.isArray(value)) return value.length;
  const n = Number(value);
  return Number.isFinite(n) && n > 0 ? Math.floor(n) : 0;
}
function asBool(value: unknown): boolean {
  return value === true || value === 1 || value === '1' || value === 'true';
}
function listOf(value: any, key: string): any[] {
  if (Array.isArray(value)) return value;
  if (value && Array.isArray(value[key])) return value[key];
  if (value && Array.isArray(value.items)) return value.items;
  return [];
}
function normalizeRow(raw: any): SourceRow {
  const name = asText(raw?.name) || asText(raw?.title) || asText(raw?.id) || '未命名信源';
  return {
    id: asText(raw?.id) || asText(raw?.source_id) || name,
    sourceId: asText(raw?.source_id) || asText(raw?.sourceId) || undefined,
    name,
    url: asText(raw?.url),
    section: asText(raw?.section) || asText(raw?.category),
    platform: asText(raw?.platform),
    items: asCount(raw?.items ?? raw?.count),
    inProject: asBool(raw?.in_project ?? raw?.inProject),
    kind: asText(raw?.kind),
    reachable: raw?.reachable === undefined ? true : asBool(raw.reachable),
    importable: raw?.importable === undefined ? Boolean(asText(raw?.url)) : asBool(raw.importable),
  };
}
function dedupe(list: SourceRow[]): SourceRow[] {
  const map = new Map<string, SourceRow>();
  for (const row of list) if (!map.has(row.id)) map.set(row.id, row);
  return [...map.values()];
}
function mergeFallback(catalogRaw: any, feedsRaw: any): SourceRow[] {
  const catalog = listOf(catalogRaw, 'feeds');
  const feeds = listOf(feedsRaw, 'feeds');
  const index = new Map<string, any>();
  const remember = (key: unknown, feed: any) => {
    const text = asText(key);
    if (text && !index.has(text)) index.set(text, feed);
  };
  feeds.forEach((feed) => {
    remember(feed?.id, feed);
    remember(feed?.name, feed);
    remember(feed?.url, feed);
  });
  const used = new Set<any>();
  const merged = catalog.map((entry) => {
    const match = index.get(asText(entry?.id)) || index.get(asText(entry?.name)) || (entry?.url ? index.get(asText(entry.url)) : undefined);
    if (match) used.add(match);
    return normalizeRow({
      ...entry,
      id: asText(entry?.id) || asText(match?.id) || asText(entry?.name),
      name: asText(entry?.name) || asText(match?.name),
      url: asText(entry?.url) || asText(match?.url),
      section: asText(entry?.section) || asText(match?.section),
      platform: asText(match?.platform) || asText(entry?.platform),
      items: asCount(match?.items ?? entry?.items),
      in_project: false,
      kind: asText(match?.kind) || asText(entry?.kind) || (asText(entry?.mode) === 'webpage' ? 'webpage' : ''),
    });
  });
  feeds.forEach((feed) => {
    if (used.has(feed) || asCount(feed?.items) === 0) return;
    merged.push(normalizeRow(feed));
  });
  return dedupe(merged);
}

async function load() {
  const current = ++epoch;
  loading.value = true;
  error.value = '';
  notice.value = '';
  importSupported.value = true;
  sourceIdCache.clear();
  try {
    const data = await api<any>('/intel-hub/sources?project_id=' + encodeURIComponent(props.projectId));
    if (current !== epoch) return;
    rows.value = dedupe(listOf(data, 'sources').map(normalizeRow));
    mode.value = 'hub';
    selected.value = [];
  } catch (primaryError: any) {
    if (current !== epoch) return;
    const [catalogResult, feedsResult] = await Promise.allSettled([api<any>('/source-catalog'), api<any>('/intel-hub/feeds')]);
    if (current !== epoch) return;
    if (catalogResult.status === 'rejected') {
      rows.value = [];
      error.value = '无法读取信源目录，请检查后端服务后重试。';
    } else {
      rows.value = mergeFallback(catalogResult.value, feedsResult.status === 'fulfilled' ? feedsResult.value : []);
      mode.value = 'catalog';
      selected.value = [];
    }
  } finally {
    if (current === epoch) loading.value = false;
  }
}

function isSelected(id: string): boolean {
  return selected.value.includes(id);
}
function toggle(id: string, checked: boolean) {
  if (checked) {
    if (!selected.value.includes(id)) selected.value = [...selected.value, id];
  } else {
    selected.value = selected.value.filter((value) => value !== id);
  }
}
function onCheck(row: SourceRow, event: Event) {
  if (row.inProject || !row.importable) return;
  toggle(row.id, (event.target as HTMLInputElement).checked);
}
function resetFilters() {
  query.value = '';
  section.value = '';
  onlyUnjoined.value = false;
}
function sourceKind(row: SourceRow): 'rss' | 'webpage' {
  return row.kind === 'webpage' ? 'webpage' : 'rss';
}
function markJoined(ids: string[]) {
  if (!ids.length) return;
  const joined = new Set(ids);
  rows.value = rows.value.map((row) => (joined.has(row.id) ? { ...row, inProject: true } : row));
  selected.value = selected.value.filter((id) => !joined.has(id));
}

async function joinIds(ids: string[]): Promise<JoinResult> {
  const result: JoinResult = { imported: 0, skipped: 0, failed: 0, joinedIds: [], error: '' };
  const targets = ids.map((id) => rows.value.find((row) => row.id === id)).filter((row): row is SourceRow => Boolean(row));
  for (let start = 0; start < targets.length; start += CHUNK) {
    const chunk = targets.slice(start, start + CHUNK);
    let batchDone = false;
    if (importSupported.value) {
      try {
        const response: any = await post('/intel-hub/sources/import', { project_id: props.projectId, all: false, ids: chunk.map((row) => row.id) });
        result.imported += Number(response?.imported ?? chunk.length) || 0;
        result.skipped += Number(response?.skipped ?? 0) || 0;
        result.joinedIds.push(...chunk.map((row) => row.id));
        batchDone = true;
      } catch (batchError: any) {
        importSupported.value = false;
        result.error = batchError?.message || '批量加入接口不可用';
      }
    }
    if (!batchDone) {
      for (const row of chunk) {
        try {
          await post('/sources', { project_id: props.projectId, name: row.name, url: row.url, kind: sourceKind(row) });
          result.imported += 1;
          result.joinedIds.push(row.id);
        } catch (itemError: any) {
          result.failed += 1;
          result.skipped += 1;
          if (!result.error) result.error = itemError?.message || '信源接口不可用';
        }
      }
    }
    if (progress.value) progress.value = { done: Math.min(start + chunk.length, targets.length), total: targets.length };
  }
  return result;
}

function joinResultText(result: JoinResult): string {
  if (result.failed && !result.imported) return '加入失败：' + (result.error || '信源接口不可用');
  if (result.imported && result.skipped) return `已加入 ${result.imported} 条，跳过 ${result.skipped} 条（已存在或不可用）。`;
  if (result.imported) return `已加入 ${result.imported} 条信源。`;
  if (result.skipped) return `没有新增信源，${result.skipped} 条已存在或不可用。`;
  return '没有可加入的信源。';
}
function finishJoin(result: JoinResult) {
  markJoined(result.joinedIds);
  emit('refresh');
  if (result.failed && !result.imported) {
    noticeTone.value = 'error';
    notice.value = joinResultText(result);
  } else {
    noticeTone.value = 'ok';
    notice.value = joinResultText(result);
  }
}
async function joinSelected() {
  if (busy.value || !selected.value.length) return;
  const ids = [...selected.value];
  busy.value = true;
  notice.value = '';
  progress.value = { done: 0, total: ids.length };
  try {
    finishJoin(await joinIds(ids));
  } finally {
    busy.value = false;
    progress.value = null;
  }
}
async function joinOne(row: SourceRow) {
  if (busy.value || row.inProject || !row.importable) return;
  busy.value = true;
  notice.value = '';
  selected.value = selected.value.filter((id) => id !== row.id);
  progress.value = { done: 0, total: 1 };
  try {
    finishJoin(await joinIds([row.id]));
  } finally {
    busy.value = false;
    progress.value = null;
  }
}
async function joinAll() {
  if (busy.value) return;
  const ids = joinAllTargets.value.map((row) => row.id);
  if (!ids.length) return;
  busy.value = true;
  notice.value = '';
  progress.value = { done: 0, total: ids.length };
  try {
    finishJoin(await joinIds(ids));
  } finally {
    busy.value = false;
    progress.value = null;
  }
}
function isRss(row: SourceRow): boolean {
  if (row.kind === 'rss') return true;
  if (row.kind === 'webpage') return false;
  const url = row.url.toLowerCase();
  return url.includes('rss') || url.includes('feed') || url.includes('atom') || url.endsWith('.xml');
}
function canCollect(row: SourceRow): boolean {
  return row.inProject && isRss(row);
}
const sourceIdCache = new Map<string, string>();
async function resolveCollectId(row: SourceRow): Promise<string> {
  if (row.sourceId) return row.sourceId;
  const cached = sourceIdCache.get(row.id);
  if (cached) return cached;
  try {
    const list: any = await api(`/sources?project_id=${encodeURIComponent(props.projectId)}`);
    const items = Array.isArray(list) ? list : [];
    const match = items.find((item: any) => (item?.name && item.name === row.name) || (row.url && item?.url === row.url));
    if (match?.id) {
      sourceIdCache.set(row.id, String(match.id));
      return String(match.id);
    }
  } catch {
    // 映射失败时退回目录 id，由后端返回明确错误。
  }
  return row.id;
}
async function collect(row: SourceRow) {
  if (busy.value || collecting.value.includes(row.id)) return;
  collecting.value = [...collecting.value, row.id];
  notice.value = '';
  try {
    const targetId = await resolveCollectId(row);
    const response: any = await post(`/sources/${encodeURIComponent(targetId)}/collect`, {});
    noticeTone.value = 'ok';
    notice.value = '已提交采集任务' + (response?.id ? `（任务 ${response.id}）` : '');
    emit('refresh');
  } catch (collectError: any) {
    noticeTone.value = 'error';
    notice.value = '采集提交失败：' + (collectError?.message || '信源接口不可用');
  } finally {
    collecting.value = collecting.value.filter((id) => id !== row.id);
  }
}
function joinAllHint(): string {
  const unjoined = unjoinedFiltered.value.length;
  if (unjoined <= MAX_JOIN_ALL) return '';
  return `单次最多加入 ${MAX_JOIN_ALL} 条，还有 ${unjoined - MAX_JOIN_ALL} 条未加入，可再次提交。`;
}

watch(() => props.projectId, () => { void load(); });
onMounted(() => { void load(); });
</script>

<template>
  <section class="source-workbench">
    <div class="notice">
      <Radar :size="18" />
      <span>信源目录汇总 8700 情报流与天穹已有 RSS 配置，可批量加入当前项目；已加入的 RSS 信源可在此提交采集任务。</span>
      <span v-if="mode === 'catalog'" class="tag fallback-tag">兜底目录</span>
    </div>

    <div class="stats-strip">
      <div class="stat-card">
        <span class="eyebrow">DIRECTORY</span>
        <strong>{{ total }}</strong>
        <small>目录总数</small>
      </div>
      <div class="stat-card">
        <span class="eyebrow">IN PROJECT</span>
        <strong>{{ joinedCount }}</strong>
        <small>已加入项目</small>
      </div>
      <div class="stat-card">
        <span class="eyebrow">8700 FEED</span>
        <strong>{{ activeCount }}</strong>
        <small>有情报条目的源</small>
      </div>
    </div>

    <div class="panel toolbar">
      <div class="toolbar-row">
        <label class="search-field">
          <Search :size="16" />
          <input v-model="query" aria-label="搜索信源" placeholder="搜索信源名称或平台" />
        </label>
        <button class="button secondary small" :aria-pressed="onlyUnjoined" :class="{ selected: onlyUnjoined }" title="只显示尚未加入当前项目的信源" @click="onlyUnjoined = !onlyUnjoined">
          <CheckCheck :size="14" />只看未加入
        </button>
        <button class="button secondary small" :disabled="loading || busy" @click="load()">
          <RefreshCw :size="14" :class="{ spinning: loading }" />刷新目录
        </button>
      </div>
      <div class="section-chips">
        <button :class="['chip', { active: section === '' }]" @click="section = ''">全部</button>
        <button v-for="item in sectionOptions" :key="item.name" :class="['chip', { active: section === item.name }]" @click="section = item.name">
          {{ item.name }}<span>{{ item.count }}</span>
        </button>
      </div>
    </div>

    <p v-if="notice" :class="['notice', 'feedback', noticeTone === 'error' ? 'error-text' : 'subtle']" role="status">{{ notice }}</p>

    <section v-if="loading" class="panel list-panel" aria-label="正在读取信源目录">
      <div v-for="i in 5" :key="i" class="skeleton-row"><span class="skeleton-a"></span><span class="skeleton-b"></span><span class="skeleton-c"></span></div>
    </section>

    <section v-else-if="error" class="panel list-panel">
      <div class="empty compact">
        <AlertCircle :size="30" />
        <strong>目录读取失败</strong>
        <p>{{ error }}</p>
        <button class="button secondary small" :disabled="loading" @click="load()">重试</button>
      </div>
    </section>

    <section v-else-if="!total" class="panel list-panel">
      <div class="empty compact">
        <Radar :size="30" />
        <strong>暂无信源目录</strong>
        <p>后端信源目录为空，可刷新目录，或先在配置中维护 RSS 信源。</p>
        <button class="button secondary small" @click="load()">重试</button>
      </div>
    </section>

    <template v-else>
      <section class="panel list-panel">
        <div class="list-head">
          <span>信源</span>
          <span>板块 / 平台 / 8700 条目</span>
          <span>状态</span>
          <span>操作</span>
        </div>
        <div v-for="row in visible" :key="row.id" class="source-row">
          <input
            type="checkbox"
            class="row-check"
            :checked="isSelected(row.id) || row.inProject"
            :disabled="row.inProject || busy || !row.importable"
            :aria-label="`选择 ${row.name}`"
            @change="onCheck(row, $event)"
          />
          <div class="source-main">
            <strong>{{ row.name }}</strong>
            <small v-if="row.url">{{ row.url }}</small>
          </div>
          <div class="source-tags">
            <span v-if="row.section" class="tag">{{ row.section }}</span>
            <span v-if="row.platform" class="tag">{{ row.platform }}</span>
            <span v-if="row.items > 0" class="tag items">{{ row.items }} 条情报</span>
            <span v-if="!row.section && !row.platform && !row.items" class="tag">未标注</span>
          </div>
          <span v-if="row.inProject" class="joined"><Check :size="14" />已加入</span>
          <span v-else-if="!row.importable" class="not-joined">平台聚合</span>
          <span v-else class="not-joined">未加入</span>
          <div class="row-actions">
            <button
              v-if="row.inProject && canCollect(row)"
              class="button secondary small"
              :disabled="busy || collecting.includes(row.id)"
              :aria-label="`采集 ${row.name}`"
              @click="collect(row)"
            >
              <Loader2 v-if="collecting.includes(row.id)" :size="14" class="spinning" />
              <Play v-else :size="14" />
              {{ collecting.includes(row.id) ? '提交中' : '采集' }}
            </button>
            <button
              v-else-if="!row.inProject && row.importable"
              class="button secondary small"
              :disabled="busy"
              :aria-label="`加入 ${row.name}`"
              @click="joinOne(row)"
            >
              <Plus :size="14" />加入
            </button>
          </div>
        </div>
        <div v-if="!filtered.length" class="empty compact">
          <Search :size="28" />
          <strong>没有匹配的信源</strong>
          <p>尝试调整关键词、板块筛选，或关闭「只看未加入」。</p>
          <button class="button secondary small" @click="resetFilters">清空筛选</button>
        </div>
        <p v-if="filtered.length > MAX_RENDER" class="helper limit-hint">仅显示前 {{ MAX_RENDER }} 条（共 {{ filtered.length }} 条），请用搜索或板块筛选缩小范围。</p>
      </section>

      <div class="footer-bar">
        <span class="selection-count">已选 <strong>{{ selected.length }}</strong> 条未加入信源</span>
        <span v-if="progress" class="progress">
          正在加入 {{ progress.done }}/{{ progress.total }}
          <span class="progress-track"><span :style="{ width: (progress.total ? Math.round((progress.done / progress.total) * 100) : 0) + '%' }"></span></span>
        </span>
        <span v-else-if="joinAllHint()" class="helper inline-hint">{{ joinAllHint() }}</span>
        <div class="button-row">
          <button class="button secondary" :disabled="busy || !selected.length" @click="joinSelected">批量加入项目</button>
          <button class="button primary" :disabled="busy || !joinAllTargets.length" @click="joinAll">
            <Plus :size="15" />加入全部未加入<span v-if="joinAllTargets.length">（{{ joinAllTargets.length }}）</span>
          </button>
        </div>
      </div>
    </template>
  </section>
</template>

<style scoped>
.source-workbench{display:flex;flex-direction:column;gap:var(--s4)}
.source-workbench .notice{margin-bottom:0}
.fallback-tag{margin-left:auto;flex-shrink:0}
.stats-strip{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--s3)}
.stat-card{background:var(--bg-surface);border:1px solid var(--line);border-radius:var(--r);padding:var(--s4);display:flex;flex-direction:column;gap:var(--s2)}
.stat-card strong{font-family:var(--font-mono);font-size:var(--fs-26);font-weight:600;color:var(--text-1);letter-spacing:-.01em;font-variant-numeric:tabular-nums}
.stat-card small{font-size:var(--fs-12);color:var(--text-3)}
.toolbar{padding:var(--s4);display:flex;flex-direction:column;gap:var(--s3)}
.toolbar-row{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap}
.search-field{display:flex;align-items:center;gap:var(--s2);border:1px solid var(--line);border-radius:var(--r);padding:var(--s2) var(--s3);flex:1;min-width:220px;color:var(--text-3);background:var(--bg-surface)}
.search-field input{border:0;outline:none;width:100%;font-size:var(--fs-13);color:var(--text-1);background:transparent;padding:0}
.search-field input::placeholder{color:var(--text-4)}
.button.selected{border-color:var(--accent);background:var(--accent-wash);color:var(--accent-ink)}
.section-chips{display:flex;gap:var(--s2);flex-wrap:wrap;align-items:center}
.chip{display:inline-flex;align-items:center;gap:var(--s1);border:1px solid var(--line);background:var(--bg-surface);border-radius:var(--r-sm);padding:var(--s1) var(--s3);font-size:var(--fs-12);color:var(--text-2);line-height:1.4}
.chip:hover{border-color:var(--line-strong);color:var(--text-1)}
.chip.active{background:var(--accent-wash);border-color:var(--accent);color:var(--accent-ink)}
.chip span{font-size:var(--fs-12);color:var(--text-3)}
.chip.active span{color:var(--accent)}
.feedback{margin-bottom:0}
.list-panel{overflow:visible}
.list-head{position:sticky;top:0;z-index:2;display:grid;grid-template-columns:minmax(0,1fr) minmax(220px,.9fr) 74px 66px;gap:var(--s3);padding:var(--s3) var(--s4) var(--s3) calc(var(--s7) + var(--s4));background:var(--bg-subtle);border-bottom:1px solid var(--line);border-radius:var(--r) var(--r) 0 0;font-size:var(--fs-12);font-weight:600;letter-spacing:.04em;color:var(--text-3)}
.source-row{display:grid;grid-template-columns:20px minmax(0,1fr) minmax(160px,.9fr) 66px 66px;align-items:center;gap:var(--s3);padding:var(--s3) var(--s4);border-bottom:1px solid var(--line);min-height:48px}
.source-row:last-of-type{border-bottom:0}
.source-row:hover{background:var(--bg-subtle)}
.row-check{accent-color:var(--accent);margin:0;width:16px;height:16px}
.source-main{min-width:0}
.source-main strong{display:block;font-size:var(--fs-13);font-weight:500;color:var(--text-1);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.source-main small{display:block;margin-top:var(--s1);font-size:var(--fs-12);color:var(--text-3);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.source-tags{display:flex;gap:var(--s1);flex-wrap:wrap;justify-content:flex-end}
.source-tags .tag.items{background:var(--warn-wash);color:var(--warn)}
.source-tags .tag{max-width:150px;overflow:hidden;text-overflow:ellipsis;display:inline-block}
.joined{display:inline-flex;align-items:center;gap:var(--s1);font-size:var(--fs-12);color:var(--ok);white-space:nowrap}
.not-joined{font-size:var(--fs-12);color:var(--text-3);white-space:nowrap}
.row-actions{display:flex;justify-content:flex-end;align-items:center;min-height:32px}
.row-actions .button{padding:var(--s1) var(--s2);font-size:var(--fs-12)}
.skeleton-row{display:grid;grid-template-columns:minmax(0,1fr) 200px 60px;gap:var(--s5);padding:var(--s4);border-bottom:1px solid var(--line)}
.skeleton-row span{height:var(--s2);border-radius:var(--r-sm);background:linear-gradient(90deg,var(--bg-subtle),var(--bg-inset),var(--bg-subtle));background-size:200% 100%;animation:sw-pulse 1.3s ease-in-out infinite}
.skeleton-a{width:56%}
.skeleton-b{width:70%}
.skeleton-c{width:100%}
@keyframes sw-pulse{0%{background-position:0 0}100%{background-position:-200% 0}}
.limit-hint{margin:0;padding:var(--s2) var(--s4);border-top:1px solid var(--line);background:var(--bg-subtle)}
.footer-bar{position:sticky;bottom:0;z-index:2;display:flex;align-items:center;gap:var(--s4);flex-wrap:wrap;background:var(--bg-surface);border:1px solid var(--line);border-radius:var(--r);padding:var(--s3) var(--s4);box-shadow:0 -6px 18px rgba(8,17,31,.06)}
.selection-count{font-size:var(--fs-12);color:var(--text-3)}
.selection-count strong{color:var(--text-1);font-size:var(--fs-13);margin:0 var(--s1)}
.progress{display:flex;align-items:center;gap:var(--s2);font-size:var(--fs-12);color:var(--text-2)}
.progress-track{width:112px;height:4px;border-radius:var(--r-sm);background:var(--bg-inset);overflow:hidden;display:inline-block}
.progress-track>span{display:block;height:100%;background:var(--accent);transition:width var(--t-fast)}
.inline-hint{margin:0;max-width:360px}
.footer-bar .button-row{margin-left:auto}
@media(max-width:1000px){.stats-strip{grid-template-columns:repeat(3,minmax(0,1fr))}.list-head{grid-template-columns:minmax(0,1fr) 140px 66px 66px}.source-row{grid-template-columns:20px minmax(0,1fr) 140px 60px 60px}}
@media(max-width:760px){.stats-strip{grid-template-columns:1fr}.list-head{display:none}.source-row{grid-template-columns:20px minmax(0,1fr)}.source-tags{grid-column:2;justify-content:flex-start}.joined,.not-joined{grid-column:2}.row-actions{grid-column:2;justify-content:flex-start}.footer-bar{align-items:flex-start}.footer-bar .button-row{margin-left:0;width:100%}}
</style>
