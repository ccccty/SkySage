<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { ArrowLeft, ArrowUpRight, Search, Shield, Boxes } from 'lucide-vue-next';
import { api } from './api';
import { pageUrl } from './portalRoutes';
import WeaponViewer from './WeaponViewer.vue';

const props = defineProps<{ mode: 'list' | 'detail'; params: URLSearchParams }>();

interface Facet { name: string; count: number }
interface WeaponItem {
  id: string; name: string; alias: string; category: string; country: string;
  docs_count: number; parts_count: number; top_parts: { code: string; name: string; docs: number }[];
  category_level?: string; source_level?: string; summary?: string; service_year?: number | null; source_url?: string; model_key?: string | null;
}
interface WeaponPart { code: string; name: string; level1: string; level2: string; docs_count: number; path: string }
interface WeaponParam { name: string; value: string; unit?: string; source_doc?: string; source_title?: string; source_kind?: string }
interface IntelRow { id: string; title: string; url?: string; source?: string; published_at?: string; summary?: string }
interface DocRow { id: string; title: string; year?: number; outlet?: string; doi?: string; lang?: string; abstract?: string; category?: string }
interface Detail {
  id: string; name: string; alias: string; category: string; country: string;
  docs_count: number; parts_count: number; eqs: string[];
  error?: string; summary?: string; service_year?: number | null; source_level?: string; source_url?: string;
  parts: WeaponPart[]; params: WeaponParam[]; news: IntelRow[]; docs: DocRow[]; model_key?: string;
  model_url?: string;
  model3d?: { author?: string; license?: string; source_url?: string; title?: string; faces?: string | number } | null;
  part_params?: { key: string; name: string; params: { name: string; value: string; unit?: string; source_type?: string }[] }[];
}

const PAGE = 90;
const loading = ref(true);
const loadingMore = ref(false);
const error = ref('');
const items = ref<WeaponItem[]>([]);
const total = ref(0);
const facets = ref<{ category: Facet[]; country: Facet[]; level: Facet[]; modeled?: number }>({ category: [], country: [], level: [] });
const detail = ref<Detail>();
const docs = ref<DocRow[]>([]);
const docTotal = ref(0);
const docPage = ref(1);
const activePart = ref('');
const docQuery = ref('');

const q = computed(() => props.params.get('q') || '');
const category = computed(() => props.params.get('category') || '');
const country = computed(() => props.params.get('country') || '');
const level = computed(() => props.params.get('level') || '');
const hasModel = computed(() => props.params.get('has_model') === '1');
const modelId = computed(() => props.params.get('id') || '');
const maxPart = computed(() => Math.max(1, ...(detail.value?.parts || []).map(p => p.docs_count)));

const LEVEL_TXT: Record<string, string> = { missile: '导弹', aircraft: '飞机', ship: '舰船', tank: '坦克', other: '其他' };
const SRC_TXT: Record<string, string> = { high: '权威源', medium: '公开源', low: '参考源' };

function listHref(overrides: Record<string, string | undefined> = {}) {
  return pageUrl('weapons', {
    q: overrides.q !== undefined ? overrides.q : q.value || undefined,
    category: overrides.category !== undefined ? overrides.category : category.value || undefined,
    country: overrides.country !== undefined ? overrides.country : country.value || undefined,
    level: overrides.level !== undefined ? overrides.level : level.value || undefined,
    has_model: overrides.has_model !== undefined ? overrides.has_model : (hasModel.value ? '1' : undefined),
  });
}
function detailHref(id: string) { return pageUrl('weapon-detail', { id }); }
function go(id: string) { location.hash = detailHref(id); }
function submitSearch(event: Event) {
  const form = event.target as HTMLFormElement;
  const input = form.querySelector('input');
  location.hash = listHref({ q: input?.value || '' });
}

function listQuery(offset: number) {
  const params = new URLSearchParams();
  if (q.value) params.set('q', q.value);
  if (category.value) params.set('category', category.value);
  if (country.value) params.set('country', country.value);
  if (level.value) params.set('level', level.value);
  if (hasModel.value) params.set('has_model', '1');
  params.set('limit', String(PAGE));
  params.set('offset', String(offset));
  return params;
}

async function loadList(append = false) {
  if (append) loadingMore.value = true; else loading.value = true;
  error.value = '';
  try {
    const data = await api<any>('/weapons?' + listQuery(append ? items.value.length : 0).toString());
    items.value = append ? [...items.value, ...(data.items || [])] : (data.items || []);
    total.value = data.total || 0;
    facets.value = data.facets || { category: [], country: [], level: [] };
  } catch (err) {
    error.value = (err as Error).message;
  } finally {
    loading.value = false; loadingMore.value = false;
  }
}
function loadMore() { if (!loadingMore.value) void loadList(true); }

async function loadDetail() {
  if (!modelId.value) return;
  loading.value = true; error.value = '';
  try {
    detail.value = await api<Detail>('/weapons/' + encodeURIComponent(modelId.value));
    docPage.value = 1; activePart.value = ''; docQuery.value = '';
    await loadDocs();
  } catch (err) {
    error.value = (err as Error).message;
  } finally {
    loading.value = false;
  }
}

async function loadDocs() {
  if (!modelId.value) return;
  const params = new URLSearchParams({ page: String(docPage.value), size: '12' });
  if (activePart.value) params.set('part', activePart.value);
  if (docQuery.value) params.set('q', docQuery.value);
  try {
    const data = await api<any>('/weapons/' + encodeURIComponent(modelId.value) + '/docs?' + params.toString());
    docs.value = data.items || [];
    docTotal.value = data.total || 0;
  } catch (err) {
    error.value = (err as Error).message;
  }
}

function pickPart(code: string) {
  activePart.value = activePart.value === code ? '' : code;
  docPage.value = 1;
  void loadDocs();
}
function turnPage(delta: number) {
  const next = docPage.value + delta;
  if (next < 1) return;
  if (delta > 0 && next > Math.ceil(docTotal.value / 12)) return;
  docPage.value = next;
  void loadDocs();
}

watch(() => props.mode, () => { props.mode === 'detail' ? void loadDetail() : void loadList(); }, { immediate: true });
watch(() => props.params.toString(), () => { props.mode === 'detail' ? void loadDetail() : void loadList(); });
</script>

<template>
  <div class="portal-container wm-page">
    <div v-if="error" class="portal-state portal-error" role="alert">{{ error }}</div>

    <template v-if="mode === 'list'">
      <div class="portal-page-title"><h1 tabindex="-1">武器型号</h1><p>按型号查阅技术环节分布、参数记载与关联文献，数据来自快速飞行器知识库。</p></div>
      <form class="wm-search" @submit.prevent="submitSearch">
        <Search :size="18" />
        <input :value="q" placeholder="搜索型号名称或英文代号，如 萨德 / THAAD" />
        <button class="portal-button" type="submit">检索</button>
      </form>
      <div class="wm-facets">
        <div><span>类型</span><a :class="{ on: !level && !hasModel }" :href="listHref({ level: '', has_model: '' })">全部</a><a :class="{ on: hasModel }" :href="listHref({ has_model: hasModel ? '' : '1' })">有三维模型<em>{{ facets.modeled || 0 }}</em></a><a v-for="c in facets.level" :key="c.name" :class="{ on: level === c.name }" :href="listHref({ level: c.name })">{{ LEVEL_TXT[c.name] || c.name }}<em>{{ c.count }}</em></a></div>
        <div><span>类别</span><a :class="{ on: !category }" :href="listHref({ category: '' })">全部</a><a v-for="c in facets.category" :key="c.name" :class="{ on: category === c.name }" :href="listHref({ category: c.name })">{{ c.name }}<em>{{ c.count }}</em></a></div>
        <div><span>国别</span><a :class="{ on: !country }" :href="listHref({ country: '' })">全部</a><a v-for="c in facets.country" :key="c.name" :class="{ on: country === c.name }" :href="listHref({ country: c.name })">{{ c.name }}<em>{{ c.count }}</em></a></div>
      </div>
      <div class="wm-count">{{ loading ? '正在读取…' : (hasModel ? '型号建模 · ' + total + ' 个型号已建三维模型' : total + ' 个型号') }}</div>
      <div class="wm-grid">
        <a v-for="item in items" :key="item.id" class="wm-card" :href="detailHref(item.id)">
          <div class="wm-card-head"><Shield :size="16" /><strong>{{ item.name }}</strong><em v-if="item.model_key" class="wm-3d">三维</em></div>
          <div class="wm-card-meta"><span v-if="item.category">{{ item.category }}</span><span v-if="item.country">{{ item.country }}</span><em v-if="item.source_level" class="wm-src" :class="'lv-' + item.source_level">{{ SRC_TXT[item.source_level] }}</em></div>
          <p v-if="item.summary" class="wm-card-sum">{{ item.summary }}</p>
          <div class="wm-card-nums"><span>文献 <b>{{ item.docs_count }}</b></span><span>环节 <b>{{ item.parts_count }}</b></span></div>
          <div class="wm-card-parts"><span v-for="p in item.top_parts" :key="p.code" :title="p.code + ' ' + p.name">{{ p.name }}<i>{{ p.docs }}</i></span></div>
        </a>
      </div>
      <div v-if="!loading && !items.length" class="portal-state">没有匹配的型号。</div>
      <div v-if="items.length < total" class="wm-more">
        <button type="button" class="portal-button" :disabled="loadingMore" @click="loadMore">
          {{ loadingMore ? '正在读取…' : '加载更多' }}
        </button>
        <span>已显示 {{ items.length }} / {{ total }} 个型号</span>
      </div>
    </template>

    <template v-else>
      <a class="portal-more portal-back" :href="listHref()"><ArrowLeft :size="16" />返回型号列表</a>
      <div v-if="loading" class="portal-state">正在读取型号档案…</div>
      <div v-else-if="detail && !detail.error" class="wm-detail">
        <section class="portal-card wm-hero">
          <div class="wm-hero-main">
            <h1>{{ detail.name }}</h1>
            <p v-if="detail.summary" class="wm-hero-sum">{{ detail.summary }}</p>
            <div class="wm-hero-meta">
              <span v-if="detail.alias && detail.alias !== detail.name">代号 {{ detail.alias }}</span>
              <span v-if="detail.category">{{ detail.category }}</span>
              <span v-if="detail.country">{{ detail.country }}</span>
              <span>文献 {{ detail.docs_count }} 篇</span>
              <span>技术环节 {{ detail.parts_count }} 个</span>
              <span v-if="detail.service_year">服役 {{ detail.service_year }}</span>
              <a v-if="detail.source_url" :href="detail.source_url" target="_blank" rel="noopener noreferrer" class="wm-hero-src">信源 {{ SRC_TXT[detail.source_level || ''] || '公开' }} ↗</a>
            </div>
          </div>
          <div class="wm-hero-eqs"><span v-for="e in detail.eqs" :key="e">{{ e[0] }}</span></div>
        </section>

        <WeaponViewer v-if="detail.model_key || detail.model_url" :model-key="detail.model_key" :src="detail.model_url" :category="detail.category" :credit="detail.model3d" :label="detail.name" />

        <div class="wm-columns">
          <section class="portal-card wm-panel">
            <header><Boxes :size="16" /><h2>技术环节分布</h2><small>点击筛选文献</small></header>
            <div class="wm-parts">
              <button v-for="p in detail.parts" :key="p.code" class="wm-part" :class="{ on: activePart === p.code }" @click="pickPart(p.code)">
                <span class="wm-part-name" :title="p.path">{{ p.name }}</span>
                <span class="wm-part-bar"><i :style="{ width: Math.max(6, Math.round(p.docs_count / maxPart * 100)) + '%' }"></i></span>
                <em>{{ p.docs_count }}</em>
              </button>
            </div>
            <p v-if="!detail.parts.length" class="portal-state">该型号在库中暂无技术环节标引。</p>
          </section>

          <aside class="wm-side">
            <section class="portal-card wm-panel">
              <header><Shield :size="16" /><h2>参数记载</h2></header>
              <dl v-if="detail.params.length" class="wm-params">
                <div v-for="p in detail.params" :key="p.name"><dt>{{ p.name }}</dt><dd>{{ p.value }}{{ p.unit ? ' ' + p.unit : '' }}</dd></div>
              </dl>
              <p v-else class="portal-state">库内文献未记载该型号的定量参数。</p>
            </section>
            <section v-if="detail.part_params && detail.part_params.length" class="portal-card wm-panel">
              <header><h2>部件参数</h2><small>公开资料</small></header>
              <div class="wm-pp">
                <div v-for="g in detail.part_params" :key="g.key" class="wm-pp-group">
                  <strong>{{ g.name }}</strong>
                  <p v-for="pp in g.params" :key="pp.name"><span>{{ pp.name }}</span><b>{{ pp.value }}{{ pp.unit ? ' ' + pp.unit : '' }}</b></p>
                </div>
              </div>
            </section>
            <section class="portal-card wm-panel">
              <header><h2>相关情报</h2></header>
              <a v-for="n in detail.news" :key="n.id" class="wm-intel" :href="pageUrl('intel-detail', { id: n.id, project: 'prj_default' })">
                <strong>{{ n.title }}</strong>
                <small>{{ [n.source, (n.published_at || '').slice(0, 10)].filter(Boolean).join(' · ') }}</small>
              </a>
              <p v-if="!detail.news.length" class="portal-state">情报库暂无该型号的动态。</p>
            </section>
          </aside>
        </div>

        <section class="portal-card wm-panel wm-docs">
          <header>
            <h2>关联文献</h2>
            <small v-if="activePart">已筛选环节 {{ activePart }}</small>
            <input v-model="docQuery" class="wm-docs-q" placeholder="在文献题名与摘要中检索" @keyup.enter="docPage = 1; loadDocs()" />
          </header>
          <a v-for="d in docs" :key="d.id" class="wm-doc" :href="d.doi ? 'https://doi.org/' + d.doi : undefined" :target="d.doi ? '_blank' : undefined" rel="noopener noreferrer">
            <div class="wm-doc-title">{{ d.title }}</div>
            <div class="wm-doc-meta"><span v-if="d.year">{{ d.year }}</span><span v-if="d.outlet">{{ d.outlet }}</span><span v-if="d.category">{{ d.category }}</span><span v-if="d.lang" class="wm-lang">{{ d.lang }}</span></div>
            <p v-if="d.abstract">{{ d.abstract.slice(0, 220) }}…</p>
          </a>
          <p v-if="!docs.length" class="portal-state">没有匹配的文献。</p>
          <div class="wm-pager">
            <button :disabled="docPage <= 1" @click="turnPage(-1)">上一页</button>
            <span>第 {{ docPage }} / {{ Math.max(1, Math.ceil(docTotal / 12)) }} 页 · 共 {{ docTotal }} 篇</span>
            <button :disabled="docPage >= Math.ceil(docTotal / 12)" @click="turnPage(1)">下一页</button>
          </div>
        </section>
      </div>
      <div v-else class="portal-state">该型号不存在。</div>
    </template>
  </div>
</template>

<style scoped>
.wm-page { padding-block: 6px 40px; }
.wm-search { display: flex; align-items: center; gap: 10px; padding: 5px 5px 5px 14px; background: #fff; border: 1px solid var(--portal-line-strong, #d9d9d9); border-radius: 6px; max-width: 620px; }
.wm-search input { flex: 1; min-width: 0; border: 0; outline: none; font: inherit; color: inherit; background: transparent; min-height: 38px; }
.wm-facets { display: grid; gap: 8px; margin-top: 14px; font-size: 12.5px; }
.wm-facets > div { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.wm-facets span { color: var(--portal-muted, #6b7280); width: 40px; }
.wm-facets a { padding: 3px 9px; border: 1px solid var(--portal-line, #e5e7eb); border-radius: 4px; color: #4b5563; background: #fff; }
.wm-facets a.on { border-color: var(--portal-accent, #2254f4); color: var(--portal-accent, #2254f4); background: var(--portal-tint, #eef2ff); }
.wm-facets em { font-style: normal; margin-left: 4px; color: var(--portal-muted, #6b7280); font-variant-numeric: tabular-nums; }
.wm-count { margin: 16px 0 10px; color: var(--portal-muted, #6b7280); font-size: 13px; }
.wm-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(232px, 1fr)); gap: 12px; }
.wm-card { display: block; padding: 14px; background: #fff; border: 1px solid var(--portal-line, #e5e7eb); border-radius: 6px; }
.wm-card:hover { border-color: var(--portal-accent, #2254f4); box-shadow: 0 4px 14px rgba(34,84,244,.09); }
.wm-card-head { display: flex; align-items: center; gap: 7px; color: var(--portal-accent, #2254f4); }
.wm-card-head strong { color: #1f2d50; font-size: 15px; font-weight: 600; }
.wm-card-meta { display: flex; gap: 8px; margin-top: 6px; color: var(--portal-muted, #6b7280); font-size: 12px; }
.wm-card-nums { display: flex; gap: 14px; margin-top: 8px; font-size: 12px; color: #4b5563; }
.wm-card-nums b { color: #1f2d50; font-variant-numeric: tabular-nums; }
.wm-3d { margin-left: auto; font-style: normal; font-size: 10.5px; line-height: 15px; padding: 0 5px; border-radius: 3px; background: #e8f2ff; color: #1b5fbf; letter-spacing: .3px; }
.wm-src { font-style: normal; padding: 0 5px; border-radius: 3px; font-size: 11px; line-height: 15px; }
.wm-src.lv-high { background: #e8f2ff; color: #1b5fbf; }
.wm-src.lv-medium { background: #eef1f5; color: #5b6478; }
.wm-src.lv-low { background: #f5f0e6; color: #8a6d3b; }
.wm-card-sum { margin: 7px 0 0; font-size: 12px; color: #5b6478; line-height: 1.55; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.wm-card-parts { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 9px; }
.wm-card-parts span { font-size: 11px; color: #6b7280; background: #f5f7ff; border-radius: 3px; padding: 1px 6px; }
.wm-card-parts i { font-style: normal; margin-left: 4px; color: var(--portal-accent, #2254f4); }
.wm-detail { display: grid; gap: 14px; }
.wm-hero { display: flex; gap: 20px; align-items: center; justify-content: space-between; padding: 20px 22px; }
.wm-hero h1 { font-size: 24px; color: #1f2d50; margin: 0 0 8px; }
.wm-hero-sum { margin: 0 0 10px; font-size: 13px; color: #4b5563; line-height: 1.7; max-width: 900px; }
.wm-hero-src { color: var(--portal-accent, #2254f4); text-decoration: none; }
.wm-hero-src:hover { text-decoration: underline; }
.wm-hero-meta { display: flex; flex-wrap: wrap; gap: 12px; color: var(--portal-muted, #6b7280); font-size: 13px; }
.wm-hero-eqs { display: flex; flex-wrap: wrap; gap: 6px; }
.wm-hero-eqs span { font-size: 12px; padding: 3px 9px; border-radius: 4px; background: var(--portal-tint, #eef2ff); color: var(--portal-accent, #2254f4); }
.wm-columns { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(260px, .9fr); gap: 14px; }
.wm-side { display: grid; gap: 14px; align-content: start; }
.wm-panel { padding: 0; overflow: hidden; }
.wm-panel > header { display: flex; align-items: center; gap: 8px; padding: 11px 14px; border-bottom: 1px solid var(--portal-line, #e5e7eb); }
.wm-panel h2 { font-size: 14px; color: #1f2d50; margin: 0; }
.wm-panel header small { color: var(--portal-muted, #6b7280); font-size: 12px; }
.wm-parts { display: grid; gap: 6px; padding: 12px 14px; }
.wm-part { display: grid; grid-template-columns: minmax(0, 1fr) 96px 34px; gap: 10px; align-items: center; background: transparent; border: 1px solid transparent; border-radius: 4px; padding: 5px 6px; cursor: pointer; text-align: left; font: inherit; }
.wm-part:hover { background: #f8f9ff; }
.wm-part.on { border-color: var(--portal-accent, #2254f4); background: var(--portal-tint, #eef2ff); }
.wm-part-name { font-size: 13px; color: #333; line-height: 1.4; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.wm-part-bar { height: 6px; border-radius: 3px; background: #eef1f7; overflow: hidden; }
.wm-part-bar i { display: block; height: 100%; background: linear-gradient(90deg, #2254f4, #4d7cff); }
.wm-part em { font-style: normal; font-size: 12px; color: #1f2d50; text-align: right; font-variant-numeric: tabular-nums; }
.wm-params { margin: 0; padding: 10px 14px; display: grid; gap: 8px; }
.wm-params div { display: grid; grid-template-columns: 78px minmax(0, 1fr); gap: 10px; font-size: 13px; }
.wm-params dt { color: var(--portal-muted, #6b7280); }
.wm-params dd { margin: 0; color: #1f2d50; }
.wm-pp { padding: 6px 14px 12px; max-height: 420px; overflow-y: auto; }
.wm-pp-group { padding: 8px 0; border-bottom: 1px dotted #eceff5; }
.wm-pp-group:last-child { border-bottom: 0; }
.wm-pp-group strong { display: block; font-size: 12.5px; color: #1f2d50; margin-bottom: 4px; }
.wm-pp-group p { display: flex; justify-content: space-between; gap: 10px; margin: 2px 0; font-size: 12px; color: var(--portal-muted, #6b7280); }
.wm-pp-group p b { font-weight: 500; color: #33415c; text-align: right; }
.wm-intel { display: block; padding: 9px 14px; border-bottom: 1px solid #f1f2f5; }
.wm-intel:hover { background: #f8f9ff; }
.wm-intel strong { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; font-size: 13px; color: #232733; font-weight: 500; }
.wm-intel small { color: var(--portal-muted, #6b7280); font-size: 11.5px; }
.wm-docs-q { margin-left: auto; min-width: 220px; padding: 6px 10px; border: 1px solid var(--portal-line, #e5e7eb); border-radius: 4px; font: inherit; font-size: 12.5px; }
.wm-doc { display: block; padding: 11px 14px; border-bottom: 1px solid #f1f2f5; }
.wm-doc:hover { background: #f8f9ff; }
.wm-doc-title { font-size: 13.5px; color: #1f2d50; line-height: 1.5; }
.wm-doc-meta { display: flex; gap: 10px; margin-top: 3px; color: var(--portal-muted, #6b7280); font-size: 11.5px; }
.wm-lang { text-transform: uppercase; }
.wm-doc p { margin: 6px 0 0; color: #5b6478; font-size: 12.5px; line-height: 1.65; }
.wm-more { display: flex; flex-direction: column; align-items: center; gap: 8px; margin: 18px 0 4px; color: var(--portal-muted, #6b7280); font-size: 12.5px; }
.wm-more button { min-width: 132px; }
.wm-pager { display: flex; align-items: center; justify-content: center; gap: 14px; padding: 12px; font-size: 12.5px; color: var(--portal-muted, #6b7280); }
.wm-pager button { padding: 5px 12px; border: 1px solid var(--portal-line-strong, #d9d9d9); background: #fff; border-radius: 4px; cursor: pointer; font: inherit; }
.wm-pager button:disabled { opacity: .5; cursor: default; }
@media (max-width: 980px) {
  .wm-columns { grid-template-columns: 1fr; }
  .wm-hero { flex-direction: column; align-items: flex-start; }
}
</style>