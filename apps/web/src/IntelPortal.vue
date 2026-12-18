<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, onUnmounted, ref, watch } from 'vue';
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUpRight, BookOpen, Check, ChevronLeft, ChevronRight, Database, Download, ExternalLink, FileText, Globe2, Layers3, Radio, Search, Telescope, Workflow } from 'lucide-vue-next';
import { api, date, label, post } from './api';
import { intelKinds, publishDate, reportKinds, type Facet, type IntelDetail, type IntelItem, type IntelPage, type PortalDataset, type Project, type Report, type ReportDetail, type ResultPage } from './portalData';
import { pageUrl, workbenchDocument, type PortalPage } from './portalRoutes';
import { manuscriptPreview } from './manuscriptPreview';
import WeaponModels from './WeaponModels.vue';
import DatasetViewer from './PortalDataset.vue';
import WeaponViewer from './WeaponViewer.vue';
import './portal.css';
import './portal-yuanting.css';

const IntelMap = defineAsyncComponent(() => import('./IntelMap.vue'));
const props = defineProps<{ page: PortalPage; params: URLSearchParams }>();
const navigation = [
  { page: 'portal', label: '门户首页' },
  { page: 'intelligence-search', label: '情报检索' },
  { page: 'weapons', label: '武器型号' },
  { page: 'global-situation', label: '全球态势' },
  { page: 'reports', label: '研报中心' },
];
const facetNames: Record<Facet, string> = { kind: '类型', topic: '主题', region: '地区', source: '来源' };
const fieldNames = [{ value: 'title', label: '标题' }, { value: 'summary', label: '摘要' }, { value: 'body', label: '正文' }];
const projects = ref<Project[]>([]);
const projectId = ref(localStorage.getItem('tq-project') || 'prj_default');
const ready = ref(false);
const loading = ref(true);
const error = ref('');
const operation = ref('');
const adding = ref(false);
const addedHref = ref('');
const latest = ref<IntelPage>();
const reports = ref<ResultPage<Report>>();
const datasets = ref<PortalDataset[]>([]);
const models3d = ref<any[]>([]);
const activeModel3d = ref<any>(null);
const MODELS_3D_RELATED: { match: RegExp; categories: string[] }[] = [
  { match: /air2air|air2ground|air_plane|air_uav|uav|air/i, categories: ['战斗机', '轰炸机', '攻击机', '无人机', '教练机', '运输机'] },
  { match: /ground|vehicle|tank/i, categories: ['主战坦克', '装甲车', '多管火箭炮', '火炮'] },
  { match: /sea|ship|boat/i, categories: ['舰船', '潜艇'] },
];
const relatedModels3d = computed(() => {
  const scene = String(datasets.value[0]?.scene || '') + ' ' + String(datasets.value[0]?.scene_label || '');
  const hit = MODELS_3D_RELATED.find(item => item.match.test(scene));
  const related = hit ? models3d.value.filter(model => hit.categories.some(name => String(model.category || '').includes(name))) : [];
  const relatedIds = new Set(related.map(model => model.id));
  // 本场景相关型号排前面，其余型号全部接在后面，横向滚动条里都能选。
  return [...related, ...models3d.value.filter(model => !relatedIds.has(model.id))];
});
const railEl = ref<HTMLElement | null>(null);
function scrollRail(direction: number) {
  const el = railEl.value;
  if (!el) return;
  el.scrollBy({ left: direction * Math.max(220, el.clientWidth * 0.7), behavior: 'smooth' });
}
async function loadModels3d() {
  try {
    const result = await api<{ items: any[] }>('/weapons/model3d');
    models3d.value = result.items || [];
    if (!activeModel3d.value) activeModel3d.value = relatedModels3d.value[0] || null;
  } catch {
    models3d.value = [];
  }
}
const intel = ref<IntelDetail>();
const report = ref<ReportDetail>();
const related = ref<IntelItem[]>([]);
const relatedReports = ref<Report[]>([]);
const text = ref('');
const fields = ref(fieldNames.map(field => field.value));
const exact = ref(false);
const reportHtml = computed(() => report.value && manuscriptPreview(report.value.content.replace(/^\s*#\s+.*\n/, '')));
const feature = computed(() => latest.value?.items[0]);
const regions = computed(() => {
  const rows = (latest.value?.facets.region || []).slice(0, 10);
  const max = Math.max(1, ...rows.map(row => row.count));
  return rows.map(row => ({ ...row, width: Math.round((row.count / max) * 100) }));
});
// 主题热力、入库趋势、来源构成：给「全球态势」「来源榜」补满内容，避免栏位留白
const topicHeat = computed(() => (latest.value?.facets.topic || []).slice(0, 8));
const timeline = computed(() => latest.value?.timeline || []);
const timelineMax = computed(() => Math.max(1, ...timeline.value.map(point => point.count)));
const timelineTotal = computed(() => timeline.value.reduce((total, point) => total + point.count, 0));
const channelMix = computed(() => latest.value?.channel_mix || []);
const channelTotal = computed(() => channelMix.value.reduce((total, row) => total + row.count, 0) || 1);
const dayCount = computed(() => {
  const points = timeline.value;
  return points.length ? points[points.length - 1].count : 0;
});
const latestRegionItem = computed(() => (latest.value?.items || []).find(item => (item.countries || []).length));
function trendHeight(count: number) { return Math.max(6, Math.round((count / timelineMax.value) * 100)); }
function channelShare(count: number) { return Math.round((count / channelTotal.value) * 100); }
const stat = computed(() => ({
  total: latest.value?.total ?? 0,
  reports: reports.value?.total ?? 0,
  sources: latest.value?.facets.source.length ?? 0,
  topics: latest.value?.facets.topic.length ?? 0,
  latestDay: (latest.value?.items?.[0]?.published_at || '').slice(0, 10) || '—',
}));
const sourceLabels: Record<string, string> = {
  web_article: '公开原站正文',
  feed_excerpt: '来源发布的正文或摘要',
  intel_excerpt: '来源发布的摘要',
  crawler_excerpt: '来源发布的摘要',
  legacy_collected_excerpt: '历史来源摘要',
  structured: '依据来源公布的信息整理',
};
function bytesText(bytes: number) {
  if (!bytes) return '—';
  if (bytes >= 1073741824) return (bytes / 1073741824).toFixed(2) + ' GB';
  return Math.max(1, Math.round(bytes / 1048576)) + ' MB';
}
function datasetScene(scene: string) {
  return scene.replace(/\.json$/i, '');
}
const articleParagraphs = computed(() => (intel.value?.content || '').split(/\n\s*\n/).map(text => text.trim()).filter(Boolean));
const isSearch = computed(() => props.page === 'intelligence-search');
const isList = computed(() => isSearch.value || props.page === 'reports');
const listing = computed(() => isSearch.value ? latest.value : reports.value);
const pageCount = computed(() => Math.max(1, Math.ceil((listing.value?.total || 0) / (listing.value?.limit || 1))));
const activeNav = computed(() => props.page === 'intel-detail' ? 'intelligence-search' : props.page === 'report-detail' ? 'reports' : props.page === 'weapon-detail' ? 'weapons' : props.page === 'dataset-detail' ? 'portal' : props.page);
const initController = new AbortController();
let request: AbortController | undefined;
let saveRequest: AbortController | undefined;

function queryParam(name: string) { return props.params.get(name) || ''; }
function intelHref(item: IntelItem, from = '') {
  return pageUrl('intel-detail', { id: item.id, project: item.project_id, from });
}
function datasetHref(item: PortalDataset) {
  return pageUrl('dataset-detail', { id: item.id, project: projectId.value });
}
function reportHref(item: Report, project = projectId.value, revision?: number) {
  return pageUrl('report-detail', { id: item.manuscript_id, project, revision });
}
function searchHref(overrides: Record<string, string | number | undefined> = {}) {
  return pageUrl(props.page === 'reports' ? 'reports' : 'intelligence-search', {
    ...Object.fromEntries(props.params), ...overrides,
  });
}
function backToIntel() {
  const from = queryParam('from');
  return /^#intelligence-search(?:\?|$)/.test(from) ? from : pageUrl('intelligence-search');
}
function submitSearch() {
  if (props.page === 'portal') {
    location.hash = pageUrl('intelligence-search', { q: text.value.trim(), sort: 'relevance' });
    return;
  }
  const search = isSearch.value ? {
    fields: fields.value.length ? fields.value.join(',') : fieldNames.map(field => field.value).join(','),
    exact: exact.value ? 'true' : undefined,
  } : {};
  const href = searchHref({ ...search, q: text.value.trim(), page: undefined });
  if (href === location.hash) void load();
  else location.hash = href;
}
function setFilter(name: string, value: string) {
  location.hash = searchHref({ [name]: value, page: undefined });
}
function setProject(event: Event) {
  projectId.value = (event.target as HTMLSelectElement).value;
  localStorage.setItem('tq-project', projectId.value);
  if (props.page === 'intel-detail' || props.page === 'report-detail') location.hash = pageUrl(activeNav.value);
  else if (isList.value && props.params.has('page')) location.hash = searchHref({ page: undefined });
  else void load();
}
function kindLabel(kind: string) { return intelKinds[kind] || kind; }
function projectName(id: string) { return projects.value.find(project => project.id === id)?.name || '所属项目'; }
function detailId() { return encodeURIComponent(queryParam('id')); }
function get<T>(path: string, params: URLSearchParams, signal: AbortSignal) {
  return api<T>('/portal/' + path + '?' + params.toString(), { signal });
}

async function load() {
  if (!ready.value) return;
  request?.abort();
  saveRequest?.abort();
  const controller = new AbortController();
  request = controller;
  const signal = controller.signal;
  operation.value = '';
  adding.value = false;
  addedHref.value = '';
  error.value = '';
  const page = props.page;
  loading.value = true;
  const project = projectId.value;
  const params = new URLSearchParams(props.params);
  params.delete('id');
  params.delete('project');
  params.delete('from');
  params.set('project_id', page.endsWith('-detail') ? queryParam('project') || project : project);
  try {
    if (page === 'portal') {
      latest.value = reports.value = undefined;
      datasets.value = [];
      const newsParams = new URLSearchParams(params); newsParams.set('limit', '14');
      const paperParams = new URLSearchParams(params); paperParams.set('limit', '6');
      const datasetParams = new URLSearchParams(params); datasetParams.set('limit', '6');
      const [news, papers, sets] = await Promise.allSettled([
        get<IntelPage>('intelligence', newsParams, signal), get<ResultPage<Report>>('reports', paperParams, signal),
        get<{ items: PortalDataset[] }>('datasets', datasetParams, signal),
      ]);
      if (signal.aborted) return;
      if (news.status === 'fulfilled') latest.value = news.value;
      if (papers.status === 'fulfilled') reports.value = papers.value;
      if (sets.status === 'fulfilled') datasets.value = sets.value.items;
      void loadModels3d();
      if (news.status === 'rejected' || papers.status === 'rejected') {
        error.value = news.status === 'rejected' && papers.status === 'rejected'
          ? '情报和研报暂时无法读取。' : news.status === 'rejected' ? '情报暂时无法读取。' : '研报暂时无法读取。';
      }
    } else if (page === 'intelligence-search') {
      const result = await get<IntelPage>('intelligence', params, signal);
      if (!signal.aborted) latest.value = result;
    } else if (page === 'reports') {
      const result = await get<ResultPage<Report>>('reports', params, signal);
      if (!signal.aborted) reports.value = result;
    } else if (page === 'intel-detail') {
      intel.value = undefined;
      related.value = [];
      const item = await get<IntelDetail>('intelligence/' + detailId(), params, signal);
      if (!signal.aborted) intel.value = item;
      if (!signal.aborted && item.topic) {
        const peer = new URLSearchParams({ project_id: project, limit: '6', topic: item.topic });
        const batch = await get<IntelPage>('intelligence', peer, signal).catch(() => undefined);
        if (!signal.aborted && batch) related.value = batch.items.filter(row => row.id !== item.id).slice(0, 5);
      }
    } else if (page === 'dataset-detail') {
      // The dataset viewer fetches its own record.
    } else if (page === 'report-detail') {
      report.value = undefined;
      relatedReports.value = [];
      const item = await get<ReportDetail>('reports/' + detailId(), params, signal);
      if (!signal.aborted) report.value = item;
      if (!signal.aborted) {
        const peer = new URLSearchParams({ project_id: project, limit: '6' });
        if (item.kind) peer.set('kind', item.kind);
        const batch = await get<ResultPage<Report>>('reports', peer, signal).catch(() => undefined);
        if (!signal.aborted && batch) relatedReports.value = batch.items.filter(row => row.manuscript_id !== item.manuscript_id).slice(0, 4);
      }
    }
  } catch (err) {
    if (!signal.aborted) error.value = (err as Error).message;
  } finally {
    if (!signal.aborted) loading.value = false;
  }
}

async function addToProject(item: IntelDetail) {
  adding.value = true;
  operation.value = '';
  const controller = new AbortController();
  saveRequest = controller;
  const project = projectId.value;
  try {
    const result = await post('/portal/intelligence/' + encodeURIComponent(item.id) + '/add', {
      source_project_id: item.project_id, project_id: project,
    });
    if (controller.signal.aborted) return;
    addedHref.value = workbenchDocument(project, result.document_id, result.version_id);
    operation.value = result.duplicate ? '当前项目已收录这条资料。' : '已加入当前项目，可在工作台摘录证据。';
  } catch (err) {
    if (!controller.signal.aborted) operation.value = (err as Error).message;
  } finally {
    if (!controller.signal.aborted) adding.value = false;
  }
}
function retry() {
  if (ready.value) void load();
  else void initialize();
}
async function initialize() {
  loading.value = true;
  error.value = '';
  try {
    projects.value = await api<Project[]>('/projects', { signal: initController.signal });
    if (!projects.value.some(project => project.id === projectId.value) && projects.value[0]) projectId.value = projects.value[0].id;
    ready.value = true;
    await load();
  } catch (err) {
    if (!initController.signal.aborted) {
      error.value = (err as Error).message;
      loading.value = false;
    }
  }
}

watch(() => [props.page, props.params.toString()], () => {
  text.value = queryParam('q');
  fields.value = queryParam('fields') ? queryParam('fields').split(',') : fieldNames.map(field => field.value);
  exact.value = queryParam('exact') === 'true';
  void load();
}, { immediate: true });
onMounted(initialize);
onUnmounted(() => { request?.abort(); saveRequest?.abort(); initController.abort(); });
</script>

<template>
  <div class="portal">
    <a class="portal-skip" href="#portal-main" @click.prevent="($event.currentTarget as HTMLElement).closest('.portal')?.querySelector<HTMLElement>('main')?.focus()">跳到正文</a>
    <header class="portal-header">
      <div class="portal-container portal-masthead">
        <a class="portal-brand" href="#portal"><span class="portal-logo"><Telescope :size="23" /></span><strong>天穹谋断<small>科研情报平台</small></strong></a>
        <nav aria-label="门户导航">
          <a v-for="item in navigation" :key="item.page" :href="pageUrl(item.page)" :aria-current="activeNav === item.page ? 'page' : undefined">{{ item.label }}</a>
        </nav>
        <div class="portal-header-actions">
          <select v-if="projects.length" :value="projectId" aria-label="当前项目" @change="setProject"><option v-for="project in projects" :key="project.id" :value="project.id">{{ project.name }}</option></select>
          <a class="portal-button portal-button-ink portal-workbench" href="#overview"><Workflow :size="16" />工作台<ArrowUpRight :size="14" /></a>
        </div>
      </div>
    </header>

    <main id="portal-main" tabindex="-1">
      <template v-if="page === 'portal'">
        <section class="portal-hero">
          <div class="portal-container portal-hero-inner">
            <div class="portal-hero-copy">
              <div class="portal-kicker"><Radio :size="15" /> 防务情报 · 实时聚合</div>
              <h1 tabindex="-1">全球防务动向，一屏可读</h1>
              <p>公开资讯、一手信源、态势数据与项目书研判，按来源与主题归并入库。</p>
              <form class="portal-searchbar" aria-label="检索情报" @submit.prevent="submitSearch">
                <Search :size="19" />
                <input v-model="text" maxlength="200" aria-label="情报关键词" placeholder="搜索主题、机构、国家或关键词">
                <button class="portal-button" type="submit">检索<ArrowRight :size="15" /></button>
              </form>
            </div>
            <dl class="portal-metrics portal-hero-metrics" aria-label="情报库概况">
              <div><dt>入库情报</dt><dd>{{ stat.total }}</dd></div>
              <div><dt>上架研报</dt><dd>{{ stat.reports }}</dd></div>
              <div><dt>活跃来源</dt><dd>{{ stat.sources }}</dd></div>
              <div><dt>最新入库</dt><dd class="portal-metrics-day">{{ stat.latestDay }}</dd></div>
            </dl>
          </div>
        </section>

        <div class="portal-container portal-home">
          <div v-if="error" class="portal-state portal-error" role="alert">{{ error }}<button class="portal-text-button" @click="retry">重试</button></div>
          <div v-if="loading" class="portal-state" role="status">正在读取项目情报与研报…</div>
          <template v-else>
            <section v-if="latest" class="portal-desk" aria-label="情报工作台">
              <div class="portal-panel portal-stream-panel">
                <header><h2>实时情报流</h2><a :href="pageUrl('intelligence-search')">全部 {{ latest.total }}<ArrowRight :size="14" /></a></header>
                <ol class="portal-stream">
                  <li v-for="(item, index) in latest.items" :key="item.id">
                    <a :href="intelHref(item)">
                      <span class="portal-stream-idx">{{ String(index + 1).padStart(2, '0') }}</span>
                      <span class="portal-stream-body"><strong>{{ item.title }}</strong><small>{{ [item.section, item.source_name || item.source].filter(Boolean).join(' · ') }}</small></span>
                      <time>{{ item.published_at ? publishDate(item.published_at) : '' }}</time>
                    </a>
                  </li>
                </ol>
                <div v-if="!latest.items.length" class="portal-state">当前项目还没有已入库的情报。<a href="#sources">前往信源与采集<ArrowRight :size="15" /></a></div>
              </div>
              <aside class="portal-panel portal-situation">
                <header><h2>全球态势</h2><a href="#global-situation">进入<ArrowUpRight :size="14" /></a></header>
                <a class="portal-globe-link portal-globe-inline" href="#global-situation">
                  <span class="portal-globe-art" aria-hidden="true"></span>
                  <span class="portal-globe-label"><Globe2 :size="19" /><span><strong>态势地图</strong><small>按区域浏览情报与设施</small></span></span>
                </a>
                <dl class="portal-metrics">
                  <div><dt>覆盖主题</dt><dd>{{ stat.topics }}</dd></div>
                  <div><dt>来源通道</dt><dd>{{ stat.sources }}</dd></div>
                  <div><dt>地区维度</dt><dd>{{ latest.facets.region.length }}</dd></div>
                  <div><dt>情报类型</dt><dd>{{ latest.facets.kind.length }}</dd></div>
                </dl>
                <div v-if="regions.length" class="portal-region-bars" aria-label="地区分布">
                  <div v-for="region in regions" :key="region.name">
                    <span :title="region.name">{{ region.name }}</span>
                    <i :style="{ width: region.width + '%' }"></i>
                    <em>{{ region.count }}</em>
                  </div>
                </div>
                <div v-if="topicHeat.length" class="portal-topic-heat" aria-label="主题热力">
                  <span class="portal-block-label">主题热力</span>
                  <div class="portal-topic-heat-chips">
                    <a v-for="topic in topicHeat" :key="topic.name" :href="pageUrl('intelligence-search', { topic: topic.name })">
                      {{ topic.name }}<span>{{ topic.count }}</span>
                    </a>
                  </div>
                </div>
                <div v-if="timeline.length" class="portal-trend" aria-label="近 14 日入库趋势">
                  <span class="portal-block-label">近 14 日入库</span>
                  <div class="portal-trend-bars">
                    <i v-for="point in timeline" :key="point.day" :style="{ height: trendHeight(point.count) + '%' }"
                      :title="point.day + ' · ' + point.count + ' 条'"></i>
                  </div>
                  <small>累计 {{ timelineTotal }} 条 · 最新一日 {{ dayCount }} 条</small>
                </div>
                <a v-if="latestRegionItem" class="portal-situation-latest" :href="intelHref(latestRegionItem)">
                  <span class="portal-block-label">最新地区动向</span>
                  <strong>{{ latestRegionItem.title }}</strong>
                  <small>{{ [(latestRegionItem.countries || [])[0], publishDate(latestRegionItem.published_at)].filter(Boolean).join(' · ') }}</small>
                </a>
              </aside>
              <aside class="portal-panel portal-rank">
                <header><h2>来源榜</h2><a :href="pageUrl('intelligence-search')">检索</a></header>
                <ol class="portal-rank-list">
                  <li v-for="(item, index) in latest.facets.source.slice(0, 12)" :key="item.name">
                    <span>{{ String(index + 1).padStart(2, '0') }}</span><b :title="item.name">{{ item.name }}</b><em>{{ item.count }}</em>
                  </li>
                </ol>
                <div v-if="channelMix.length" class="portal-channel-mix" aria-label="来源构成">
                  <span class="portal-block-label">来源构成</span>
                  <div v-for="row in channelMix" :key="row.name">
                    <span>{{ row.label }}<small v-if="row.sources">{{ row.sources }} 家</small></span>
                    <i :style="{ width: channelShare(row.count) + '%' }"></i>
                    <em>{{ row.count }}</em>
                  </div>
                </div>
                <dl class="portal-rank-facts" aria-label="来源活跃度">
                  <div><dt>最新一日入库</dt><dd>{{ dayCount }}</dd></div>
                  <div><dt>覆盖国家/地区</dt><dd>{{ latest.facets.region.length }}</dd></div>
                </dl>
                <header><h2>最新研报</h2><a href="#reports">研报中心<ArrowRight :size="14" /></a></header>
                <a v-for="item in (reports?.items || []).slice(0, 3)" :key="item.manuscript_id" class="portal-mini-report" :href="reportHref(item)">
                  <strong>{{ item.title }}</strong>
                  <small>{{ [item.topic || reportKinds[item.kind], publishDate(item.published_at)].filter(Boolean).join(' · ') }}</small>
                </a>
              </aside>
            </section>
            <section v-if="reports" class="portal-section">
              <div class="portal-section-head"><h2>精选研报</h2><a class="portal-more" href="#reports">进入研报中心<ArrowRight :size="17" /></a></div>
              <div v-if="reports.items.length" class="portal-report-grid">
                <a v-for="item in reports.items.slice(0, 6)" :key="item.manuscript_id" class="portal-card portal-report-card" :href="reportHref(item)">
                  <BookOpen :size="20" /><span class="portal-tag">{{ reportKinds[item.kind] }}</span><h3>{{ item.title }}</h3><p>{{ item.summary }}</p><small>{{ [item.topic || 'v' + item.revision, publishDate(item.published_at)].filter(Boolean).join(' · ') }}</small>
                </a>
              </div>
              <div v-else class="portal-state">项目书或专题研判上架后，将在这里展示。<a href="#proposal">前往项目书工作区<ArrowRight :size="15" /></a></div>
            </section>
            <section v-if="datasets.length" class="portal-section portal-datasets" aria-label="多模态仿真数据集">
              <div class="portal-section-head">
                <h2>多模态仿真数据集</h2>
                <a class="portal-more" href="#simulation">进入数据仿真<ArrowRight :size="17" /></a>
              </div>
              <div class="portal-dataset-layout">
              <div class="portal-dataset-grid">
                <article v-for="item in datasets" :key="item.id" class="portal-card portal-dataset-card">
                  <a class="portal-dataset-figure" :href="datasetHref(item)" :aria-label="'查看' + item.name">
                    <img v-if="item.previews.length" :src="item.previews[0].url" :alt="item.name + ' 合成数据预览'" loading="lazy">
                    <span v-else class="portal-dataset-placeholder"><Layers3 :size="26" /></span>
                    <span class="portal-dataset-frames">{{ item.frames }} 帧</span>
                  </a>
                  <div class="portal-dataset-body">
                    <h3><a :href="datasetHref(item)">{{ item.name }}</a></h3>
                    <div class="portal-dataset-modes">
                      <span v-for="mode in item.modalities" :key="mode.key" class="portal-mode">{{ mode.label }}</span>
                    </div>
                    <ul v-if="item.previews.length > 1" class="portal-dataset-thumbs">
                      <li v-for="preview in item.previews.slice(1, 4)" :key="preview.url">
                        <img :src="preview.url" :alt="item.name + ' ' + preview.label" loading="lazy"><span>{{ preview.label }}</span>
                      </li>
                    </ul>
                    <div class="portal-dataset-meta">
                      <span>{{ item.scene_label || datasetScene(item.scene) }}</span>
                      <span>{{ bytesText(item.bytes) }}</span>
                      <span>{{ item.quality_passed ? '质检通过' : '质检待复核' }}</span>
                    </div>
                    <div class="portal-dataset-actions">
                      <a class="portal-text-button" :href="datasetHref(item)">浏览样本<ArrowRight :size="14" /></a>
                      <a v-if="item.download_url" class="portal-text-button" :href="item.download_url"><Download :size="14" />下载数据包</a>
                    </div>
                  </div>
                </article>
              </div>
              <aside class="portal-dataset-3d" aria-label="关联三维模型">
                <header>
                  <strong>关联三维模型</strong>
                  <span>共 {{ models3d.length }} 个型号 · 可旋转 · 拆解 · 装配</span>
                </header>
                <div v-if="relatedModels3d.length" class="portal-dataset-3d-rail">
                  <button type="button" class="portal-dataset-3d-arrow" aria-label="向左滚动" @click="scrollRail(-1)">‹</button>
                  <div ref="railEl" class="portal-dataset-3d-chips">
                    <button v-for="model in relatedModels3d" :key="model.id" type="button"
                      :class="{ on: activeModel3d?.id === model.id }" @click="activeModel3d = model">
                      {{ model.name }}<small>{{ model.country }} · {{ model.category }}</small>
                    </button>
                  </div>
                  <button type="button" class="portal-dataset-3d-arrow" aria-label="向右滚动" @click="scrollRail(1)">›</button>
                </div>
                <WeaponViewer v-if="activeModel3d" :key="activeModel3d.id" :src="activeModel3d.model_url"
                  :category="activeModel3d.category" :credit="activeModel3d" :label="activeModel3d.name" />
                <dl v-if="activeModel3d?.params?.length" class="portal-dataset-3d-params">
                  <div v-for="param in activeModel3d.params.slice(0, 6)" :key="param.name">
                    <dt>{{ param.name }}</dt>
                    <dd>{{ param.value }}{{ param.unit ? ' ' + param.unit : '' }}</dd>
                  </div>
                  <p>参数来自维基百科信息框，只作线索；<a :href="activeModel3d.id ? '#weapon-detail?id=' + activeModel3d.id : '#weapons'">在型号页看全部</a></p>
                </dl>
                <div v-else class="portal-state">三维模型清单为空，先在武器型号页挂载模型。</div>
              </aside>
              </div>
              <div class="portal-dataset-summary">
                <span>本项目已登记 {{ datasets.length }} 个数据集版本</span>
                <span>合计 {{ datasets.reduce((total, item) => total + item.frames, 0) }} 帧</span>
                <span>{{ bytesText(datasets.reduce((total, item) => total + item.bytes, 0)) }} 合成数据</span>
                <a href="#simulation">在仿真工作台继续生成<ArrowRight :size="14" /></a>
              </div>
            </section>
            <div v-if="latest?.facets.topic.length" class="portal-topics">
              <strong>按主题浏览</strong>
              <a v-for="topic in latest.facets.topic.slice(0, 12)" :key="topic.name" :href="pageUrl('intelligence-search', { topic: topic.name })">{{ topic.name }}<span>{{ topic.count }}</span></a>
            </div>
          </template>
        </div>
      </template>

      <div v-else-if="page === 'global-situation'" class="portal-container portal-map-page">
        <h1 tabindex="-1">全球态势</h1>
        <div v-if="error" class="portal-state portal-error" role="alert">{{ error }}<button class="portal-text-button" @click="retry">重试</button></div>
        <IntelMap v-if="ready" :project-id="projectId" :portal-mode="true" />
        <div v-else-if="loading" class="portal-state" role="status">正在读取项目…</div>
      </div>

      <div v-else-if="isList" class="portal-container portal-list-page">
        <div class="portal-page-title"><h1 tabindex="-1">{{ isSearch ? '情报检索' : '研报中心' }}</h1><p>{{ isSearch ? '按来源、地区和主题查找已入库的情报。' : '阅读已上架的项目书和专题研判，回查支撑材料。' }}</p></div>
        <form class="portal-searchbar portal-search-light" @submit.prevent="submitSearch">
          <Search :size="21" /><input v-model="text" :aria-label="isSearch ? '情报关键词' : '研报关键词'" :placeholder="isSearch ? '搜索标题、摘要或正文' : '搜索标题、主题或摘要'" maxlength="200">
          <button class="portal-button portal-button-ink" type="submit">搜索<ArrowRight :size="16" /></button>
        </form>
        <form v-if="isSearch" class="portal-fields" @submit.prevent="submitSearch">
          <span>搜索范围</span>
          <label v-for="field in fieldNames" :key="field.value"><input v-model="fields" type="checkbox" :value="field.value" @change="submitSearch">{{ field.label }}</label>
          <label><input v-model="exact" type="checkbox" @change="submitSearch">完整词组</label>
        </form>
        <div v-if="isSearch" class="portal-filters portal-card">
          <label v-for="(caption, facet) in facetNames" :key="facet">{{ caption }}
            <select :value="queryParam(facet)" @change="setFilter(facet, ($event.target as HTMLSelectElement).value)">
              <option value="">全部{{ caption }}</option>
              <option v-if="queryParam(facet) && !latest?.facets[facet].some(option => option.name === queryParam(facet))" :value="queryParam(facet)">{{ facet === 'kind' ? kindLabel(queryParam(facet)) : queryParam(facet) }}</option>
              <option v-for="option in latest?.facets[facet]" :key="option.name" :value="option.name">{{ facet === 'kind' ? kindLabel(option.name) : option.name }}（{{ option.count }}）</option>
            </select>
          </label>
          <label>时间<select :value="queryParam('days')" @change="setFilter('days', ($event.target as HTMLSelectElement).value)"><option value="">不限时间</option><option value="7">近 7 天</option><option value="30">近 30 天</option><option value="90">近 90 天</option><option value="365">近一年</option></select></label>
          <label>资料范围<select :value="queryParam('scope') || 'project'" @change="setFilter('scope', ($event.target as HTMLSelectElement).value)"><option value="project">当前项目</option><option value="all">全部项目</option></select></label>
        </div>
        <div v-else class="portal-report-tabs" aria-label="研报类型">
          <a v-for="kind in ['', 'proposal', 'intelligence']" :key="kind" :href="searchHref({ kind, page: undefined })" :aria-current="queryParam('kind') === kind ? 'page' : undefined">{{ reportKinds[kind] || '全部研报' }}</a>
        </div>
        <div class="portal-result-heading">
          <strong aria-live="polite">{{ loading ? '正在搜索…' : error ? '查询状态' : (listing?.total || 0) + ' 条结果' }}</strong>
          <div v-if="isSearch">
            <label class="portal-sort">排序<select :value="queryParam('sort') || 'latest'" @change="setFilter('sort', ($event.target as HTMLSelectElement).value)"><option value="latest">发布时间</option><option value="relevance">相关性</option></select></label>
            <a v-if="params.size" href="#intelligence-search" class="portal-more">清空条件</a>
          </div>
        </div>
        <div v-if="error" class="portal-state portal-error" role="alert">{{ error }}<button class="portal-text-button" @click="retry">重试</button></div>
        <template v-else-if="!loading">
          <div v-if="!listing?.items.length" class="portal-state">{{ isSearch ? '没有符合条件的情报。可调整关键词、筛选条件或资料范围。' : '没有符合条件的已上架研报。' }}</div>
          <div v-else-if="isSearch" class="portal-results portal-card">
            <article v-for="item in latest?.items" :key="item.id" class="portal-result">
              <div class="portal-result-icon"><FileText :size="23" /></div>
              <div>
                <div class="portal-meta"><span class="portal-tag">{{ kindLabel(item.kind) }}</span><span v-if="item.source || item.source_name">{{ item.source_name || item.source }}</span><time v-if="item.published_at" :datetime="item.published_at">{{ item.scheduled ? '计划时间 ' : '' }}{{ publishDate(item.published_at) }}</time><span v-if="queryParam('scope') === 'all'">{{ projectName(item.project_id) }}</span></div>
                <h2><a :href="intelHref(item, searchHref())">{{ item.title }}</a></h2>
                <p v-if="item.snippet">{{ item.snippet }}</p>
                <div class="portal-result-tags"><a v-if="item.topic" :href="searchHref({ topic: item.topic, page: undefined })">{{ item.topic }}</a><a v-for="region in item.countries.slice(0, 4)" :key="region" :href="searchHref({ region, page: undefined })">{{ region }}</a></div>
              </div>
              <a class="portal-result-arrow" :href="intelHref(item, searchHref())" :aria-label="'阅读' + item.title"><ArrowUpRight :size="20" /></a>
            </article>
          </div>
          <div v-else class="portal-report-grid">
            <a v-for="item in reports?.items" :key="item.manuscript_id" class="portal-card portal-report-card" :href="reportHref(item)">
              <BookOpen :size="22" /><span class="portal-tag">{{ reportKinds[item.kind] }}</span><h2>{{ item.title }}</h2><p>{{ item.summary }}</p><small>{{ item.topic || 'v' + item.revision }} · {{ publishDate(item.published_at) }}</small>
            </a>
          </div>
          <nav v-if="listing && pageCount > 1" class="portal-paging" aria-label="结果分页">
            <a v-if="listing.page > 1" :href="searchHref({ page: listing.page - 1 })"><ChevronLeft :size="16" />上一页</a>
            <span>第 {{ listing.page }} / {{ pageCount }} 页</span>
            <a v-if="listing.page < pageCount" :href="searchHref({ page: listing.page + 1 })">下一页<ChevronRight :size="16" /></a>
          </nav>
        </template>
      </div>

      <WeaponModels v-else-if="page === 'weapons'" mode="list" :params="params" />

      <WeaponModels v-else-if="page === 'weapon-detail'" mode="detail" :params="params" />

      <DatasetViewer v-else-if="page === 'dataset-detail'" :key="queryParam('id') + projectId" :id="queryParam('id')" :project-id="queryParam('project') || projectId" />

      <div v-else class="portal-container portal-reading-page">
        <a class="portal-more portal-back" :href="page === 'intel-detail' ? backToIntel() : '#reports'"><ArrowLeft :size="16" />{{ page === 'intel-detail' ? '返回情报检索' : '返回研报中心' }}</a>
        <div v-if="loading" class="portal-state" role="status">正在读取详情…</div>
        <div v-else-if="error" class="portal-state portal-error" role="alert">{{ error }}<button class="portal-text-button" @click="retry">重试</button></div>
        <div v-else-if="page === 'intel-detail' && intel" class="portal-reading-grid">
          <article class="portal-card portal-reading">
            <span class="portal-tag">{{ kindLabel(intel.kind) }}</span><h1 tabindex="-1">{{ intel.title }}</h1>
            <p v-if="intel.original_title !== intel.title" class="portal-original-title">{{ intel.original_title }}</p>
            <div class="portal-meta"><span v-if="intel.source">{{ intel.source }}</span><time v-if="intel.published_at" :datetime="intel.published_at">{{ intel.scheduled ? '计划时间 ' : '' }}{{ publishDate(intel.published_at) }}</time><span v-if="intel.topic">{{ intel.topic }}</span></div>
            <div v-if="intel.snippet && intel.snippet !== intel.content" class="portal-abstract"><strong>{{ intel.summary_language === 'zh' ? '中文摘要' : '摘要' }}</strong><p>{{ intel.snippet }}</p></div>
            <template v-if="articleParagraphs.length">
              <h2>{{ intel.content_scope === 'structured' ? '情报正文' : '来源正文' }}</h2>
              <p v-if="sourceLabels[intel.content_scope]" class="portal-reading-note">{{ sourceLabels[intel.content_scope] }}</p>
              <div class="portal-source-text"><p v-for="(paragraph, index) in articleParagraphs" :key="index">{{ paragraph }}</p></div>
            </template>
            <div v-else class="portal-state">这是一条历史线索，当前资料缺少可读正文。可从来源入口继续核对。</div>
          </article>
          <aside class="portal-reading-aside">
            <section v-if="related.length" class="portal-card portal-reference">
              <h2><Radio :size="18" />同主题情报</h2>
              <a v-for="item in related" :key="item.id" :href="intelHref(item)"><span>{{ item.title }}</span><ArrowUpRight :size="14" /></a>
            </section>
            <section class="portal-card portal-reference">
              <h2><Database :size="18" />来源与采集</h2>
              <dl><div><dt>所属项目</dt><dd>{{ projectName(intel.project_id) }}</dd></div><div><dt>采集时间</dt><dd>{{ intel.collected_at ? date(intel.collected_at) : '暂无记录' }}</dd></div><div><dt>入库时间</dt><dd>{{ date(intel.imported_at) }}</dd></div><div v-if="intel.run"><dt>任务状态</dt><dd>{{ label(intel.run.status) }}</dd></div></dl>
              <a v-if="intel.url" :href="intel.url" target="_blank" rel="noopener noreferrer">打开原始来源<ExternalLink :size="15" /></a>
              <a v-if="intel.run" :href="pageUrl('runs', { project: intel.project_id, run: intel.run.id })">查看采集工作流<ArrowUpRight :size="15" /></a>
              <a v-if="intel.crawler_record" :href="pageUrl('data', { project: intel.project_id, platform: intel.crawler_record.platform, item: intel.crawler_record.item_id })">查看爬取记录<ArrowUpRight :size="15" /></a>
              <a v-if="intel.origin" :href="pageUrl('intel-detail', { project: intel.origin.project_id, id: intel.origin.document_id })">查看原项目的来源记录<ArrowUpRight :size="15" /></a>
            </section>
            <section class="portal-card portal-reference">
              <h2><BookOpen :size="18" />用于研究</h2>
              <p v-if="operation" role="status">{{ operation }}</p>
              <a v-if="intel.project_id === projectId || addedHref" class="portal-button portal-button-ink" :href="addedHref || workbenchDocument(intel.project_id, intel.id, intel.version_id)">打开资料与证据<ArrowRight :size="16" /></a>
              <button v-else class="portal-button portal-button-ink" :disabled="adding" @click="addToProject(intel)">{{ adding ? '正在加入…' : '加入当前项目' }}<ArrowRight :size="16" /></button>
            </section>
          </aside>
        </div>
        <div v-else-if="page === 'report-detail' && report" class="portal-reading-grid">
          <article class="portal-card portal-reading">
            <span class="portal-tag">{{ reportKinds[report.kind] }}</span><h1 tabindex="-1">{{ report.title }}</h1>
            <div class="portal-meta"><span>v{{ report.revision }}</span><time :datetime="report.published_at">上架于 {{ publishDate(report.published_at) }}</time><span v-if="report.topic">{{ report.topic }}</span></div>
            <div class="portal-abstract"><strong>摘要</strong><p>{{ report.summary }}</p></div>
            <div class="markdown-preview portal-markdown" v-html="reportHtml"></div>
          </article>
          <aside class="portal-reading-aside">
            <section v-if="relatedReports.length" class="portal-card portal-reference">
              <h2><BookOpen :size="18" />相关研报</h2>
              <a v-for="item in relatedReports" :key="item.manuscript_id" :href="reportHref(item)"><span>{{ item.title }}</span><ArrowUpRight :size="14" /></a>
            </section>
            <section class="portal-card portal-reference"><h2><FileText :size="18" />上架版本</h2><a v-for="edition in report.editions" :key="edition.revision" :href="reportHref(report, queryParam('project') || projectId, edition.revision)" :aria-current="edition.revision === report.revision ? 'page' : undefined">v{{ edition.revision }} · {{ publishDate(edition.published_at) }}<Check v-if="edition.revision === report.revision" :size="16" /></a></section>
            <section class="portal-card portal-reference">
              <h2><BookOpen :size="18" />证据引用</h2>
              <p v-if="!report.evidence.length">该版本未关联原文摘录。</p>
              <div v-for="item in report.evidence" :key="item.id" class="portal-citation">
                <a :href="workbenchDocument(queryParam('project') || projectId, item.document_id, item.version_id)">{{ item.title }}<ArrowUpRight :size="15" /></a>
                <blockquote>{{ item.quote }}</blockquote><p v-if="item.note">{{ item.note }}</p>
                <a v-if="item.url" :href="item.url" target="_blank" rel="noopener noreferrer">查看来源<ExternalLink :size="14" /></a>
              </div>
            </section>
            <section class="portal-card portal-reference"><h2><ArrowDown :size="18" />附件</h2><p v-if="!report.attachments.length">此版本暂无文书交付包。</p><div v-for="attachment in report.attachments" :key="attachment.id"><a :href="attachment.download_url">下载交付包 · {{ attachment.formats.join(' / ') }}<ArrowDown :size="16" /></a><small v-for="file in attachment.files" :key="file.name">{{ file.name }}</small></div></section>
          </aside>
        </div>
      </div>
    </main>

    <footer class="portal-footer"><div class="portal-container"><strong>天穹谋断</strong><span>科研情报与成果生产平台</span><a href="#overview">进入工作台<ArrowUpRight :size="14" /></a></div></footer>
  </div>
</template>

