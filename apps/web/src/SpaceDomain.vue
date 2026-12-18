<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { AlertCircle, BookMarked, CheckCircle2, ChevronDown, FileText, Layers3, Radar, RefreshCw, Satellite, Sparkles } from 'lucide-vue-next';
import { api, date, post } from './api';

const props = defineProps<{ projectId: string }>();

interface DomainRow { code: string; name: string; count: number; share: number }
interface NodeRow { id: string; name: string; domain: string; domain_name: string; count: number }
interface TopicRow { id: string; title: string; node_ids: string[]; evidence_count: number }
interface Overview {
  generated_at: string;
  totals: { documents: number; space_documents: number };
  domains: DomainRow[];
  nodes: NodeRow[];
  sources: { space_feeds: number; total: number };
  topics: TopicRow[];
}
interface TaxonomyDomain { code: string; name: string; description: string }
interface TaxonomyNode {
  id: string; domain: string; level2: string; name: string; boundary: string;
  keywords_zh: string[]; keywords_en: string[]; systems: string[]; intel_types: string[]; confusions: string[];
}
interface Taxonomy { domains: TaxonomyDomain[]; nodes: TaxonomyNode[] }
interface TopicSection { title: string; points: string[] }
interface TopicDetail {
  id: string; title: string; question: string[]; node_ids: string[]; keywords_zh: string[]; keywords_en: string[];
  countries: string[]; outline: TopicSection[]; indicators: string[];
}
interface EvidenceItem {
  document_id: string; title: string; source: string; published: string;
  space_domain: string; space_nodes: string[]; summary: string; url: string;
}
interface EvidencePayload {
  topic: TopicDetail;
  items: EvidenceItem[];
  counts: { by_node: { id: string; name: string; count: number }[]; by_country: { name: string; count: number }[]; by_month: { month: string; count: number }[] };
}
interface RunResult {
  status: 'model' | 'evidence_only'; mode: string; manuscript_id: string; title: string;
  body_preview: string; evidence_count: number; error: string;
}

const WINDOWS = [
  { label: '近 30 天', hours: 720 },
  { label: '近 90 天', hours: 2160 },
  { label: '近 1 年', hours: 8760 },
];
const windowHours = ref(2160);
const windowLabel = computed(() => WINDOWS.find(row => row.hours === windowHours.value)?.label || '近 1 年');
const DOMAIN_ORDER = ['SSA', 'SPT', 'CSW', 'ENB', 'POL'];
const EVIDENCE_LIMIT = 20;
const CARD_LIMIT = 12;

const overview = ref<Overview>();
const topics = ref<TopicDetail[]>([]);
const loading = ref(false);
const refreshing = ref(false);
const error = ref('');
const nodeQuery = ref('');
const openTopic = ref('');
const evidence = ref<Record<string, EvidencePayload>>({});
const evidenceLoading = ref('');
const evidenceError = ref('');
const runs = ref<Record<string, RunResult>>({});
const running = ref('');
const runError = ref('');
const taxonomy = ref<Taxonomy>();
const taxonomyOpen = ref(false);
const taxonomyLoading = ref(false);
const taxonomyError = ref('');

let epoch = 0;

async function load() {
  const current = ++epoch;
  loading.value = !overview.value;
  refreshing.value = true;
  error.value = '';
  const params = new URLSearchParams({ project_id: props.projectId, hours: String(windowHours.value) });
  try {
    const [next, catalog] = await Promise.all([
      api<Overview>('/space/overview?' + params.toString()),
      api<{ topics: TopicDetail[] }>('/space/topics'),
    ]);
    if (current !== epoch) return;
    overview.value = next;
    topics.value = catalog?.topics || [];
    evidence.value = {};
    evidenceError.value = '';
    if (!next?.topics?.some(row => row.id === openTopic.value)) openTopic.value = '';
    else await loadEvidence(openTopic.value);
  } catch (err) {
    if (current !== epoch) return;
    error.value = (err as Error).message;
  } finally {
    if (current === epoch) {
      loading.value = false;
      refreshing.value = false;
    }
  }
}

const spaceDocuments = computed(() => overview.value?.totals?.space_documents || 0);
const isEmpty = computed(() => !!overview.value && !error.value && spaceDocuments.value === 0);

const domainRows = computed(() => {
  const source = overview.value?.domains || [];
  const sum = source.reduce((total, row) => total + (row.count || 0), 0);
  const base = spaceDocuments.value || sum;
  const codes = [...DOMAIN_ORDER];
  source.forEach(row => { if (!codes.includes(row.code)) codes.push(row.code); });
  return codes.map(code => {
    const row = source.find(item => item.code === code);
    const count = row?.count || 0;
    const raw = row && Number.isFinite(row.share) ? row.share : (base ? count / base : 0);
    const percent = Math.min(100, Math.max(0, raw > 1 ? raw : raw * 100));
    return { code, name: row?.name || code, count, percent };
  });
});

function percentText(value: number) {
  return value.toFixed(1).replace(/\.0$/, '') + '%';
}

const filteredNodes = computed(() => {
  const query = nodeQuery.value.trim().toLowerCase();
  const rows = overview.value?.nodes || [];
  if (!query) return rows;
  return rows.filter(row => row.id.toLowerCase().includes(query) || row.name.toLowerCase().includes(query));
});

const nodeGroups = computed(() => {
  const labels = new Map(domainRows.value.map(row => [row.code, row.name] as const));
  const buckets = new Map<string, NodeRow[]>();
  filteredNodes.value.forEach(row => {
    const key = row.domain || 'OTHER';
    const bucket = buckets.get(key);
    if (bucket) bucket.push(row);
    else buckets.set(key, [row]);
  });
  return [...buckets.entries()].map(([code, rows]) => ({
    code,
    name: labels.get(code) || rows[0]?.domain_name || code,
    rows: [...rows].sort((left, right) => (right.count || 0) - (left.count || 0)),
    total: rows.reduce((total, row) => total + (row.count || 0), 0),
  }));
});

const topicDetails = computed(() => new Map(topics.value.map(item => [item.id, item] as const)));
const currentTopic = computed(() => (openTopic.value ? topicDetails.value.get(openTopic.value) : undefined));

const topicCards = computed(() => (overview.value?.topics || []).slice(0, CARD_LIMIT).map(row => ({
  id: row.id,
  title: row.title || topicDetails.value.get(row.id)?.title || row.id,
  node_ids: row.node_ids || [],
  evidence_count: row.evidence_count || 0,
})));

const kpis = computed(() => [
  { key: 'documents', label: '太空条目数', value: spaceDocuments.value, unit: '条', note: '计入太空域的资料条目' },
  { key: 'nodes', label: '涉及节点数', value: overview.value?.nodes?.length || 0, unit: '个', note: '窗口内有条目命中的节点' },
  { key: 'feeds', label: '航天信源数', value: overview.value?.sources?.space_feeds || 0, unit: '个', note: '供应该域的启用信源' },
  { key: 'topics', label: '专题数', value: overview.value?.topics?.length || 0, unit: '个', note: '可生成研判的专题卡' },
]);

const taxonomyGroups = computed(() => {
  const payload = taxonomy.value;
  if (!payload) return [];
  const domains = [...(payload.domains || [])];
  const rows = payload.nodes || [];
  rows.forEach(node => { if (!domains.some(item => item.code === node.domain)) domains.push({ code: node.domain, name: node.domain, description: '' }); });
  return domains.map(domain => ({
    code: domain.code,
    name: domain.name || domain.code,
    description: domain.description,
    rows: rows.filter(node => node.domain === domain.code),
  }));
});

function evidenceOf(id: string) { return evidence.value[id]; }
function runOf(id: string) { return runs.value[id]; }

async function toggleTopic(id: string) {
  if (openTopic.value === id) { openTopic.value = ''; return; }
  openTopic.value = id;
  evidenceError.value = '';
  runError.value = '';
  if (!evidence.value[id]) await loadEvidence(id);
}

async function loadEvidence(id: string) {
  evidenceLoading.value = id;
  evidenceError.value = '';
  const params = new URLSearchParams({ project_id: props.projectId, limit: String(EVIDENCE_LIMIT) });
  try {
    const payload = await api<EvidencePayload>('/space/topics/' + encodeURIComponent(id) + '/evidence?' + params.toString());
    evidence.value = { ...evidence.value, [id]: payload };
  } catch (err) {
    if (evidenceLoading.value === id) evidenceError.value = (err as Error).message;
  } finally {
    if (evidenceLoading.value === id) evidenceLoading.value = '';
  }
}

async function runTopic(id: string) {
  running.value = id;
  runError.value = '';
  try {
    const result = await post('/space/topics/' + encodeURIComponent(id) + '/run', { project_id: props.projectId, publish: false }) as RunResult;
    runs.value = { ...runs.value, [id]: result };
  } catch (err) {
    runError.value = (err as Error).message;
  } finally {
    if (running.value === id) running.value = '';
  }
}

async function toggleTaxonomy() {
  taxonomyOpen.value = !taxonomyOpen.value;
  if (!taxonomyOpen.value || taxonomy.value || taxonomyLoading.value) return;
  taxonomyLoading.value = true;
  taxonomyError.value = '';
  try {
    taxonomy.value = await api<Taxonomy>('/space/taxonomy');
  } catch (err) {
    taxonomyError.value = (err as Error).message;
  } finally {
    taxonomyLoading.value = false;
  }
}

onMounted(() => { void load(); });
</script>

<template>
  <div class="space-page" :aria-busy="loading || refreshing">
    <section class="space-toolbar">
      <div class="space-toolbar-text">
        <span class="space-kicker"><Satellite :size="15" />太空态势与防护</span>
        <p>采集窗口 {{ windowLabel }}（{{ windowHours }} 小时） · 生成时间 {{ overview ? date(overview.generated_at) : '—' }} · 项目 {{ projectId }}</p>
        <div class="space-windows" role="group" aria-label="统计窗口">
          <button v-for="row in WINDOWS" :key="row.hours" type="button"
            :class="['space-window', { on: row.hours === windowHours }]"
            @click="windowHours = row.hours; load()">{{ row.label }}</button>
        </div>
      </div>
      <button class="button secondary" :disabled="loading || refreshing" @click="load">
        <RefreshCw :size="15" :class="{ spinning: loading || refreshing }" />{{ loading || refreshing ? '刷新中' : '手动刷新' }}
      </button>
    </section>

    <section v-if="error" class="panel space-state" role="alert">
      <AlertCircle :size="20" />
      <strong>太空态势数据读取失败</strong>
      <p>{{ error }}</p>
      <button class="button secondary" @click="load">重试</button>
    </section>

    <div v-else-if="!overview" class="space-skeleton" role="status" aria-label="正在读取太空态势">
      <div class="space-skeleton-card" v-for="n in 4" :key="'k' + n" />
      <div class="space-skeleton-row" v-for="n in 5" :key="'r' + n" />
    </div>

    <template v-else>
      <section class="space-kpi">
        <article v-for="card in kpis" :key="card.key" class="space-kpi-card">
          <span class="space-kpi-label">{{ card.label }}</span>
          <strong class="space-kpi-value">{{ card.value.toLocaleString() }}<small>{{ card.unit }}</small></strong>
          <p>{{ card.note }}</p>
        </article>
      </section>

      <section v-if="isEmpty" class="panel space-state" role="status">
        <Radar :size="22" />
        <strong>尚未采集到太空条目</strong>
        <p>当前项目在{{ windowLabel }}窗口内没有可归入 SSA/SPT/CSW/ENB/POL 的条目。先添加航天类信源并采集入库，条目会按域与节点自动归类；已入库条目也可在资料与证据里补录后再刷新本页。</p>
        <div class="button-row">
          <a class="button secondary small" href="#sources">前往信源与采集</a>
          <a class="button secondary small" href="#intel-feed">打开情报流</a>
        </div>
      </section>

      <section class="panel space-domains">
        <div class="panel-heading">
          <div><h3>域分布</h3><small>五个太空域的条目计数与占比；口径为标题＋摘要的域标签，由 scripts/backfill_space_tags.py 回填</small></div>
          <span class="space-mono">{{ spaceDocuments.toLocaleString() }} 条</span>
        </div>
        <div class="space-domain-list">
          <div v-for="row in domainRows" :key="row.code" :class="['space-domain-row', { empty: !row.count }]">
            <span class="space-domain-code space-mono">{{ row.code }}</span>
            <span class="space-domain-name">{{ row.name }}</span>
            <span class="space-domain-track"><i :style="{ width: row.percent + '%' }" /></span>
            <span class="space-domain-count space-mono">{{ row.count.toLocaleString() }}</span>
            <span class="space-domain-share space-mono">{{ percentText(row.percent) }}</span>
          </div>
        </div>
        </section>

      <template v-if="!isEmpty">
        <section class="panel space-nodes">
          <div class="panel-heading">
            <div><h3><Layers3 :size="18" />节点计数</h3><small>按域分组，行数等于窗口内命中条目的节点数</small></div>
            <input v-model="nodeQuery" class="space-search" type="search" aria-label="搜索太空节点" placeholder="按编号或名称搜索节点" maxlength="60">
          </div>
          <p v-if="!filteredNodes.length" class="empty compact">{{ nodeQuery ? '没有匹配的节点，清空搜索词再试。' : '当前窗口内没有节点计数。' }}</p>
          <div v-else class="space-node-groups">
            <div v-for="group in nodeGroups" :key="group.code" class="space-node-group">
              <div class="space-group-title">
                <span class="space-mono">{{ group.code }}</span>
                <strong>{{ group.name }}</strong>
                <span class="space-group-total space-mono">{{ group.rows.length }} 节点 · {{ group.total.toLocaleString() }} 条</span>
              </div>
              <table class="space-node-table">
                <thead><tr><th scope="col">编号</th><th scope="col">节点</th><th scope="col">所属域</th><th scope="col" class="num">条目数</th></tr></thead>
                <tbody>
                  <tr v-for="node in group.rows" :key="node.id">
                    <td class="space-mono">{{ node.id }}</td>
                    <td class="space-node-name">{{ node.name }}</td>
                    <td>{{ node.domain_name || group.name }}</td>
                    <td class="num space-mono">{{ node.count.toLocaleString() }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </section>

        <section class="panel space-topics">
          <div class="panel-heading">
            <div><h3><Radar :size="18" />研判专题</h3><small>共 {{ (overview?.topics || []).length }} 个专题，本页展示前 {{ CARD_LIMIT }} 个；候选证据按锚词与专题词在标题、摘要与正文前 1200 字内匹配，口径宽于域标签</small></div>
          </div>
          <div class="space-topic-grid">
            <article v-for="card in topicCards" :key="card.id" :class="['space-topic-card', { expanded: openTopic === card.id }]">
              <button class="space-topic-head" :aria-expanded="openTopic === card.id" :aria-controls="'space-topic-' + card.id" @click="toggleTopic(card.id)">
                <span class="space-topic-code space-mono">{{ card.id }}</span>
                <strong>{{ card.title }}</strong>
                <span class="space-topic-nodes space-mono">{{ card.node_ids.join(' · ') || '未绑定节点' }}</span>
                <span class="space-topic-count space-mono">{{ card.evidence_count }} 条候选证据</span>
                <ChevronDown :size="16" :class="['space-chevron', { flipped: openTopic === card.id }]" />
              </button>
              <div v-if="openTopic === card.id" :id="'space-topic-' + card.id" class="space-topic-detail">
                <div v-if="currentTopic?.question?.length" class="space-question">
                  <p v-for="line in currentTopic.question" :key="line">{{ line }}</p>
                </div>
                <div class="space-detail-grid">
                  <div>
                    <h4>研判提纲</h4>
                    <ol v-if="currentTopic?.outline?.length" class="space-outline">
                      <li v-for="section in currentTopic.outline" :key="section.title">
                        <strong>{{ section.title }}</strong>
                        <ul v-if="section.points?.length"><li v-for="point in section.points" :key="point">{{ point }}</li></ul>
                      </li>
                    </ol>
                    <p v-else class="space-meta">该专题未登记提纲。</p>
                  </div>
                  <div>
                    <h4>观察指标</h4>
                    <ul v-if="currentTopic?.indicators?.length" class="space-indicators">
                      <li v-for="line in currentTopic.indicators" :key="line">{{ line }}</li>
                    </ul>
                    <p v-else class="space-meta">该专题未登记指标。</p>
                  </div>
                  <div>
                    <h4>检索词</h4>
                    <p class="space-keywords">
                      <span v-for="word in currentTopic?.keywords_zh || []" :key="'z' + word">{{ word }}</span>
                      <span v-for="word in currentTopic?.keywords_en || []" :key="'e' + word" class="space-mono">{{ word }}</span>
                    </p>
                    <p v-if="currentTopic?.countries?.length" class="space-meta">覆盖国别：{{ currentTopic.countries.join('、') }}</p>
                  </div>
                </div>
                <div class="space-evidence">
                  <div class="space-detail-title">
                    <h4>候选证据清单</h4>
                    <span class="space-mono">{{ evidenceOf(card.id)?.items.length || 0 }} 条</span>
                  </div>
                  <p v-if="evidenceLoading === card.id" class="space-meta" role="status">正在读取证据…</p>
                  <p v-else-if="evidenceError" class="space-error" role="alert">{{ evidenceError }}</p>
                  <ol v-else-if="evidenceOf(card.id)?.items.length" class="space-evidence-list">
                    <li v-for="item in evidenceOf(card.id)?.items || []" :key="item.document_id" class="space-evidence-item">
                      <strong>{{ item.title }}</strong>
                      <small>{{ item.source }} · {{ date(item.published) }} · {{ item.space_domain }}<template v-if="item.space_nodes.length"> · {{ item.space_nodes.join(' / ') }}</template></small>
                      <p>{{ item.summary }}</p>
                    </li>
                  </ol>
                  <p v-else class="space-meta">该专题在当前项目内没有命中证据，可在资料与证据中补录原文后刷新。</p>
                </div>
                <div class="space-run">
                  <button class="button primary small" :disabled="running === card.id" @click="runTopic(card.id)">
                    <Sparkles :size="15" />{{ running === card.id ? '生成中…' : '生成研判' }}
                  </button>
                  <p v-if="runError" class="space-error" role="alert">{{ runError }}</p>
                  <div v-if="runOf(card.id)" class="space-run-result" role="status">
                    <template v-if="runOf(card.id)?.status === 'model'">
                      <p><CheckCircle2 :size="15" />已生成稿件 <span class="space-mono">{{ runOf(card.id)?.manuscript_id }}</span> · {{ runOf(card.id)?.title }}</p>
                      <p class="space-meta">模式 {{ runOf(card.id)?.mode }} · 引用证据 {{ runOf(card.id)?.evidence_count }} 条</p>
                    </template>
                    <template v-else>
                      <p><FileText :size="15" />模型未配置，已产出证据研判卡</p>
                      <p class="space-meta">模式 {{ runOf(card.id)?.mode }} · 引用证据 {{ runOf(card.id)?.evidence_count }} 条</p>
                      <pre class="space-preview">{{ runOf(card.id)?.body_preview }}</pre>
                    </template>
                  </div>
                </div>
              </div>
            </article>
          </div>
        </section>
      </template>

      <section class="panel space-taxonomy">
        <div class="panel-heading">
          <div><h3><BookMarked :size="18" />太空域词表</h3><small>域与节点的编号、边界、检索关键词与易误命中说明，默认折叠</small></div>
          <button class="button secondary small" :aria-expanded="taxonomyOpen" @click="toggleTaxonomy">{{ taxonomyOpen ? '收起词表' : '展开词表' }}</button>
        </div>
        <div v-if="taxonomyOpen" class="space-taxonomy-body">
          <p v-if="taxonomyLoading" class="space-meta" role="status">正在读取词表…</p>
          <p v-else-if="taxonomyError" class="space-error" role="alert">{{ taxonomyError }}</p>
          <p v-else-if="!taxonomyGroups.length" class="space-meta">词表为空，后端尚未登记域与节点。</p>
          <div v-else class="space-taxonomy-groups">
            <div v-for="group in taxonomyGroups" :key="group.code" class="space-taxonomy-group">
              <div class="space-group-title">
                <span class="space-mono">{{ group.code }}</span>
                <strong>{{ group.name }}</strong>
                <span class="space-group-total space-mono">{{ group.rows.length }} 个节点</span>
              </div>
              <p class="space-meta">{{ group.description }}</p>
              <table class="space-taxonomy-table">
                <thead><tr><th scope="col">编号</th><th scope="col">名称</th><th scope="col">边界</th><th scope="col">关键词</th></tr></thead>
                <tbody>
                  <tr v-for="node in group.rows" :key="node.id">
                    <td class="space-mono">{{ node.id }}</td>
                    <td>{{ node.name }}<small v-if="node.level2">{{ node.level2 }}</small></td>
                    <td>{{ node.boundary }}</td>
                    <td>
                      <span class="space-keywords"><span v-for="word in node.keywords_zh" :key="'z' + word">{{ word }}</span><span v-for="word in node.keywords_en" :key="'e' + word" class="space-mono">{{ word }}</span></span>
                      <small v-if="node.confusions?.length">易误命中：{{ node.confusions.join('；') }}</small>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.space-page { display: flex; flex-direction: column; gap: var(--s4); }
.space-mono { font-family: var(--font-mono); font-variant-numeric: tabular-nums; letter-spacing: .01em; }

.space-toolbar { display: flex; align-items: center; gap: var(--s4); flex-wrap: wrap; padding: var(--s3) var(--s4); background: var(--bg-surface); border: 1px solid var(--line); border-radius: var(--r-sm); }
.space-toolbar-text { display: flex; flex-direction: column; gap: var(--s1); min-width: 0; }
.space-toolbar-text p { margin: 0; color: var(--text-3); font-size: var(--fs-12); }
.space-kicker { display: inline-flex; align-items: center; gap: var(--s2); color: var(--text-1); font-size: var(--fs-14); font-weight: 600; }
.space-kicker svg { color: var(--accent); }
.space-toolbar .button { margin-left: auto; }

.space-kpi { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--s3); }
.space-kpi-card { padding: var(--s4); background: var(--bg-surface); border: 1px solid var(--line); border-radius: var(--r-sm); }
.space-kpi-label { display: block; color: var(--text-3); font-size: var(--fs-12); }
.space-kpi-value { display: flex; align-items: baseline; gap: var(--s1); margin: var(--s2) 0 var(--s1); color: var(--text-1); font-family: var(--font-mono); font-variant-numeric: tabular-nums; font-size: var(--fs-26); font-weight: 600; }
.space-kpi-value small { color: var(--text-3); font-size: var(--fs-12); font-weight: 500; }
.space-kpi-card p { margin: 0; color: var(--text-3); font-size: var(--fs-12); }

.space-state { display: flex; flex-direction: column; align-items: flex-start; gap: var(--s2); padding: var(--s5) var(--s4); }
.space-state svg { color: var(--accent); }
.space-state strong { color: var(--text-1); font-size: var(--fs-15); }
.space-state p { max-width: 78ch; margin: 0; color: var(--text-2); font-size: var(--fs-14); line-height: 1.65; }

.space-domains .panel-heading, .space-nodes .panel-heading, .space-topics .panel-heading, .space-taxonomy .panel-heading { align-items: flex-start; gap: var(--s3); }
.space-domains h3, .space-nodes h3, .space-topics h3, .space-taxonomy h3 { display: inline-flex; align-items: center; gap: var(--s2); }

.space-domain-list { display: flex; flex-direction: column; }
.space-domain-row { display: grid; grid-template-columns: 4.5ch 12ch minmax(80px, 1fr) 8ch 7ch; align-items: center; gap: var(--s3); min-height: 48px; padding: 0 var(--s4); border-top: 1px solid var(--line); }
.space-domain-row:first-child { border-top: 0; }
.space-domain-code { color: var(--text-1); font-size: var(--fs-13); font-weight: 600; }
.space-domain-name { color: var(--text-2); font-size: var(--fs-14); }
.space-domain-track { position: relative; height: 8px; background: var(--bg-inset); border-radius: var(--r-sm); overflow: hidden; }
.space-domain-track i { position: absolute; inset: 0 auto 0 0; min-width: 2px; background: var(--accent); border-radius: var(--r-sm); }
.space-domain-row.empty .space-domain-track { border: 1px dashed var(--line-strong); background: transparent; }
.space-domain-row.empty .space-domain-track i { background: var(--line-strong); }
.space-domain-count { color: var(--text-1); font-size: var(--fs-14); text-align: right; }
.space-domain-share { color: var(--text-3); font-size: var(--fs-12); text-align: right; }

.space-search { width: 22ch; height: 32px; padding: 0 var(--s2); color: var(--text-2); background: var(--bg-surface); border: 1px solid var(--line-strong); border-radius: var(--r-sm); font-size: var(--fs-14); }
.space-node-groups { display: flex; flex-direction: column; }
.space-node-group { border-top: 1px solid var(--line); }
.space-node-group:first-child { border-top: 0; }
.space-group-title { display: flex; align-items: baseline; gap: var(--s2); padding: var(--s3) var(--s4) var(--s2); }
.space-group-title span:first-child { color: var(--accent); font-size: var(--fs-13); font-weight: 600; }
.space-group-title strong { color: var(--text-1); font-size: var(--fs-14); font-weight: 500; }
.space-group-total { margin-left: auto; color: var(--text-3); font-size: var(--fs-12); }
.space-node-table { font-size: var(--fs-14); }
.space-node-table th { font-size: var(--fs-12); }
.space-node-table td { height: 48px; color: var(--text-2); }
.space-node-table .num { text-align: right; color: var(--text-1); }
.space-node-name { color: var(--text-1); }

.space-topic-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--s3); padding: 0 var(--s4) var(--s4); }
.space-topic-card { background: var(--bg-surface); border: 1px solid var(--line); border-radius: var(--r-sm); }
.space-topic-card.expanded { grid-column: 1 / -1; border-color: var(--accent); }
.space-topic-head { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: var(--s2); width: 100%; padding: var(--s3); color: var(--text-1); background: transparent; border: 0; text-align: left; cursor: pointer; }
.space-topic-head strong { font-size: var(--fs-14); font-weight: 500; line-height: 1.5; }
.space-topic-code { grid-row: 1; color: var(--accent); font-size: var(--fs-12); }
.space-topic-nodes { grid-column: 2; color: var(--text-3); font-size: var(--fs-12); overflow-wrap: anywhere; }
.space-topic-count { grid-column: 3; grid-row: 2; color: var(--text-3); font-size: var(--fs-12); }
.space-chevron { grid-column: 3; grid-row: 1; color: var(--text-3); transition: transform var(--t) var(--ease); }
.space-chevron.flipped { transform: rotate(180deg); }
.space-topic-detail { display: flex; flex-direction: column; gap: var(--s3); padding: 0 var(--s3) var(--s3); border-top: 1px solid var(--line); }
.space-question { margin: var(--s3) 0 0; color: var(--text-1); font-size: var(--fs-14); line-height: 1.65; }
.space-detail-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--s3); }
.space-detail-grid h4, .space-detail-title h4 { margin: 0 0 var(--s2); color: var(--text-2); font-size: var(--fs-12); font-weight: 600; letter-spacing: .04em; }
.space-outline, .space-indicators { margin: 0; padding-left: 1.2em; color: var(--text-2); font-size: var(--fs-14); line-height: 1.6; }
.space-outline li, .space-indicators li { margin-bottom: var(--s1); }
.space-outline > li > strong { color: var(--text-1); font-weight: 600; }
.space-outline ul { margin: var(--s1) 0 0; padding-left: 1.1em; list-style: disc; }
.space-question p { margin: 0 0 var(--s1); }
.space-windows { display: flex; gap: var(--s2); align-items: center; }
.space-window { padding: 2px 8px; background: transparent; border: 1px solid var(--line); border-radius: var(--r-sm); color: var(--text-3); font-size: var(--fs-12); cursor: pointer; }
.space-window.on { border-color: var(--accent); color: var(--accent); }
.space-window:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
.space-keywords { display: flex; flex-wrap: wrap; gap: var(--s1); margin: 0; }
.space-keywords span { padding: 1px 6px; color: var(--text-2); background: var(--bg-subtle); border: 1px solid var(--line); border-radius: var(--r-sm); font-size: var(--fs-12); }
.space-meta { margin: 0; color: var(--text-3); font-size: var(--fs-12); line-height: 1.6; }
.space-error { margin: 0; color: var(--danger); font-size: var(--fs-12); }
.space-detail-title { display: flex; align-items: baseline; gap: var(--s2); }
.space-detail-title span { color: var(--text-3); font-size: var(--fs-12); }
.space-evidence-list { display: flex; flex-direction: column; gap: var(--s2); margin: 0; padding: 0; list-style: none; }
.space-evidence-item { padding: var(--s2) var(--s3); background: var(--bg-subtle); border-left: 2px solid var(--accent); border-radius: var(--r-sm); }
.space-evidence-item strong { display: block; color: var(--text-1); font-size: var(--fs-14); font-weight: 500; line-height: 1.5; }
.space-evidence-item small { display: block; margin-top: 2px; color: var(--text-3); font-size: var(--fs-12); }
.space-evidence-item p { margin: var(--s1) 0 0; color: var(--text-2); font-size: var(--fs-14); line-height: 1.6; }
.space-run { display: flex; flex-direction: column; align-items: flex-start; gap: var(--s2); padding-top: var(--s2); border-top: 1px solid var(--line); }
.space-run-result { display: flex; flex-direction: column; gap: var(--s1); width: 100%; padding: var(--s2) var(--s3); background: var(--accent-wash); border-radius: var(--r-sm); }
.space-run-result p { display: flex; align-items: center; gap: var(--s2); margin: 0; color: var(--accent-ink); font-size: var(--fs-14); }
.space-run-result p.space-meta { color: var(--text-3); font-size: var(--fs-12); }
.space-preview { width: 100%; margin: 0; padding: var(--s2); max-height: 18vh; overflow: auto; color: var(--text-2); background: var(--bg-surface); border-radius: var(--r-sm); font-size: var(--fs-14); line-height: 1.65; white-space: pre-wrap; overflow-wrap: anywhere; }

.space-taxonomy-body { padding: 0 var(--s4) var(--s4); }
.space-taxonomy-groups { display: flex; flex-direction: column; gap: var(--s3); }
.space-taxonomy-group { padding-top: var(--s2); border-top: 1px solid var(--line); }
.space-taxonomy-group .space-group-title { padding: var(--s2) 0; }
.space-taxonomy-table { font-size: var(--fs-14); }
.space-taxonomy-table td { height: auto; min-height: 48px; vertical-align: top; line-height: 1.6; }
.space-taxonomy-table td small { display: block; margin-top: 2px; color: var(--text-3); font-size: var(--fs-12); }

.spinning { animation: space-spin 900ms linear infinite; }
@keyframes space-spin { to { transform: rotate(360deg); } }

.space-skeleton { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--s3); }
.space-skeleton-card { height: 96px; background: var(--bg-inset); border-radius: var(--r-sm); }
.space-skeleton-row { grid-column: 1 / -1; height: 48px; background: var(--bg-inset); border-radius: var(--r-sm); }

@media (max-width: 1180px) {
  .space-kpi, .space-skeleton { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .space-topic-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .space-detail-grid { grid-template-columns: 1fr; }
}
@media (max-width: 760px) {
  .space-kpi, .space-skeleton, .space-topic-grid { grid-template-columns: 1fr; }
  .space-domain-row { grid-template-columns: 4.5ch 1fr 8ch 7ch; }
  .space-domain-track { grid-column: 1 / -1; }
}
</style>
