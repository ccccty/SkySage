<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { Activity, ArrowRight, Clock3, Pause, Play, Presentation, RefreshCw, Workflow } from 'lucide-vue-next';
import { api, label, size } from './api';
import WorkflowTopology from './WorkflowTopology.vue';
import { compactMetrics, metricLabels, nodeLabels, nodeSnapshot, type RunDetail, type RunSummary, type WorkflowKind } from './workflowModel';

const props = defineProps<{ projectId: string; kind?: WorkflowKind; focusId?: string; manuscriptId?: string }>();
const emit = defineEmits<{ task: [id: string]; open: [page: string]; document: [id: string,version: string] }>();
const categories: { id: WorkflowKind; title: string; page: string }[] = [
  {id:'paper',title:'论文生成',page:'paper'}, {id:'proposal',title:'项目书',page:'proposal'},
  {id:'patent',title:'发明专利',page:'patent'}, {id:'intel',title:'情报采集与归类',page:'intel-feed'},
  {id:'simulation',title:'仿真数据集',page:'simulation'},
];
const kinds = new Map(categories.map(item => [item.id,item]));
const activeStatuses = new Set(['QUEUED','RUNNING','CANCEL_REQUESTED','WAITING_INPUT']);
const category = ref<WorkflowKind>(props.kind || 'paper');
const runs = ref<RunSummary[]>([]);
const runId = ref('');
const detail = ref<RunDetail>();
const loading = ref(true);
const error = ref('');
const report = ref(false);
const cursor = ref<number|null>(null);
const playing = ref(false);
const nodeId = ref('');
const motionEpoch = ref(0);
const animate = ref(false);
let epoch = 0;
let selectedEpoch = 0;
let timeout: ReturnType<typeof setTimeout> | undefined;
let replayTimer: ReturnType<typeof setTimeout> | undefined;
let motionTimer: ReturnType<typeof setTimeout> | undefined;
let controller: AbortController | undefined;
let disposed = false;
let selectInitialCategory = false;

const choices = computed(() => runs.value.filter(run => run.kind === category.value &&
  (!props.manuscriptId || run.manuscript_id === props.manuscriptId)));
const events = computed(() => detail.value?.events || []);
const eventIndex = computed(() => cursor.value ?? events.value.length);
const atLatest = computed(() => cursor.value === null);
const shown = computed(() => events.value.slice(0,eventIndex.value));
const visibleNodes = computed(() => nodeSnapshot(shown.value,atLatest.value ? detail.value?.status : undefined));
const selected = computed(() => nodeId.value || [...shown.value].reverse()
  .find(event=>['running','waiting'].includes(visibleNodes.value[event.node]?.state || 'pending'))?.node
  || shown.value.at(-1)?.node || '');
const node = computed(() => visibleNodes.value[selected.value]);
const nodeTitle = computed(() => detail.value?.layers.flatMap(layer=>layer.nodes).find(n=>n.id===selected.value)?.label || '节点详情');
const headline = computed(() => atLatest.value && detail.value?.error ? detail.value.error : shown.value.at(-1)?.message || detail.value?.phase);
const metrics = computed(() => detail.value?.task_kind==='export' ? [
  ['review_issues',visibleNodes.value.review?.metrics.review_issues,'文书检查记录'],
  ['files',visibleNodes.value.export?.metrics.files,'最终交付文件'],
] : compactMetrics(category.value,visibleNodes.value,detail.value?.frames_target ?? null));
const selectedFacts = computed(() => Object.entries(node.value?.metrics || {}).filter(([key,value])=> typeof value === 'number' && metricLabels[key]));
const selectedSamples = computed(() => {
  const excerpts = visibleNodes.value.extract?.evidence || [];
  return ['dsh','crawler','knowledge'].includes(selected.value) ? excerpts.filter(item=>item.source===selected.value) : node.value?.evidence || [];
});
const duration = computed(() => {
  if (!node.value) return null;
  const seconds = (Date.parse(node.value.updated_at)-Date.parse(node.value.started_at))/1000;
  return Number.isFinite(seconds) ? seconds : null;
});
const sourceNames: Record<string,string> = {dsh:'DSH API',crawler:'爬虫',knowledge:'本地知识库'};
const namedMetric: Record<string,[string,string]> = {...metricLabels,duplicate_rate:['去重率','%'],sources:['已响应信源','路']};
function clock(value: string) { return new Date(value).toLocaleTimeString('zh-CN',{hour12:false}); }
function launchMotion() {
  if (document.hidden) return;
  clearTimeout(motionTimer);
  motionEpoch.value++;
  animate.value = true;
  motionTimer = setTimeout(() => { animate.value = false; },1650);
}
function stopReplay() { playing.value = false; clearTimeout(replayTimer); clearTimeout(motionTimer); animate.value = false; }
function chooseRun(id: string) {
  if (id === runId.value) return;
  stopReplay();
  selectedEpoch++;
  cursor.value = null;
  nodeId.value = '';
  detail.value = undefined;
  runId.value = id;
}
function chooseCategory(kind: WorkflowKind) {
  selectInitialCategory = false;
  category.value = kind;
  chooseRun(choices.value[0]?.id || '');
  void refresh();
}
function gotoLatest() { stopReplay(); cursor.value = null; }
function scrub(value: number) {
  stopReplay();
  cursor.value = Math.max(0,Math.min(value,events.value.length));
  launchMotion();
}
function step() {
  const index = (cursor.value ?? 0) + 1;
  cursor.value = Math.min(index,events.value.length);
  launchMotion();
  if (cursor.value >= events.value.length) { playing.value = false; return; }
  replayTimer = setTimeout(step,1000);
}
function toggleReplay() {
  if (playing.value) { stopReplay(); return; }
  if (!events.value.length) return;
  if (cursor.value === null || cursor.value >= events.value.length) cursor.value = 0;
  playing.value = true;
  step();
}
function scope(path: string, project: string) { return path+'?project_id='+encodeURIComponent(project); }

async function refresh() {
  if (disposed) return;
  clearTimeout(timeout);
  if (document.hidden && detail.value) return;
  controller?.abort();
  const request = new AbortController();
  controller = request;
  const generation = ++epoch;
  const project = props.projectId;
  try {
    const list = await api<RunSummary[]>(scope('/research-runs',project),{signal:request.signal});
    if (generation !== epoch || disposed) return;
    runs.value = list;
    const exact = props.focusId && !runId.value ? list.find(run=>run.id===props.focusId) : undefined;
    if (exact) { category.value = exact.kind; chooseRun(exact.id); }
    else if (selectInitialCategory && list.length) {
      category.value = (list.find(run=>activeStatuses.has(run.status)) ?? list[0]).kind;
      selectInitialCategory = false;
    }
    if (!choices.value.some(run=>run.id===runId.value)) {
      chooseRun(choices.value.find(run=>activeStatuses.has(run.status))?.id || choices.value[0]?.id || '');
    }
    if (runId.value) {
      const id = runId.value, selection = selectedEpoch;
      const response = await api<RunDetail>(scope('/research-runs/'+encodeURIComponent(id),project),{signal:request.signal});
      if (generation !== epoch || selection !== selectedEpoch || disposed) return;
      const previous = detail.value;
      if (previous && previous.attempt !== response.attempt) { stopReplay(); cursor.value = null; nodeId.value = ''; }
      detail.value = response;
      if (atLatest.value && previous?.id === id && response.events.at(-1)?.seq !== previous.events.at(-1)?.seq) launchMotion();
    }
    error.value = '';
  } catch (exc: unknown) {
    if (generation === epoch && !request.signal.aborted) error.value = exc instanceof Error ? exc.message : '读取运行状态失败';
  } finally {
    if (generation === epoch && !disposed) {
      loading.value = false;
      timeout = setTimeout(() => { void refresh(); },detail.value && activeStatuses.has(detail.value.status) ? 1600 : 4500);
    }
  }
}
function onVisibility() {
  if(document.hidden){stopReplay();clearTimeout(timeout);controller?.abort();}
  else void refresh();
}
watch(() => [props.projectId,props.kind,props.focusId,props.manuscriptId], () => {
  stopReplay();
  selectInitialCategory = !props.kind && !props.focusId && !props.manuscriptId;
  category.value = props.kind || 'paper';
  runs.value = [];
  chooseRun('');
  detail.value = undefined;
  loading.value = true;
  error.value = '';
  void refresh();
}, {immediate:true});
onMounted(() => document.addEventListener('visibilitychange',onVisibility));
onUnmounted(() => {
  disposed=true; epoch++; controller?.abort(); clearTimeout(timeout); stopReplay();
  document.removeEventListener('visibilitychange',onVisibility);
});
</script>

<template>
  <section class="monitor panel" :class="{ 'is-report':report }" aria-label="科研工作流运行监控">
    <header class="monitor-head">
      <div class="monitor-title"><Workflow :size="22" /><div><h2>工作流运行监控</h2><p>按任务事件查看进度、来源和产物</p></div></div>
      <div class="button-row"><button class="button secondary small" :aria-pressed="report" @click="report=!report"><Presentation :size="15" />{{ report ? '退出汇报' : '汇报视图' }}</button><button class="icon-btn" aria-label="刷新运行记录" @click="refresh"><RefreshCw :size="15" /></button></div>
    </header>
    <div class="monitor-tabs" aria-label="任务类型">
      <button v-for="item in categories" :key="item.id" :class="{ selected: category === item.id }" :aria-pressed="category===item.id" @click="chooseCategory(item.id)">{{ item.title }}</button>
    </div>
    <div v-if="error" class="notice error-text" role="alert">{{ error }}<button class="text-button" @click="refresh">重试</button></div>
    <div v-if="loading && !detail" class="empty compact" role="status"><Activity :size="26" /><strong>正在读取任务记录</strong></div>
    <div v-else-if="!choices.length && !error" class="empty compact">
      <Activity :size="30" /><strong>当前项目还没有这类任务</strong>
      <button class="button primary small" @click="emit('open',kinds.get(category)!.page)">前往{{ kinds.get(category)?.title }}<ArrowRight :size="14" /></button>
    </div>
    <div v-else-if="choices.length && !detail" class="empty compact" role="status"><strong>正在读取所选任务</strong></div>
    <template v-if="detail">
      <div class="monitor-run">
        <div><h3>{{ detail.title }}</h3><div class="monitor-run-meta"><span v-if="atLatest" :class="['tag',detail.status]">{{ label(detail.status) }}</span><span v-else class="tag">历史回放</span><span>第 {{ detail.attempt || 1 }} 次执行</span><span v-if="atLatest">更新 {{ clock(detail.updated_at) }}</span><span v-else-if="shown.length">记录时点 {{ clock(shown.at(-1)!.created_at) }}</span></div></div>
        <label class="monitor-select">任务记录<select :value="runId" aria-label="选择任务记录" @change="chooseRun(($event.target as HTMLSelectElement).value); refresh()"><option v-for="run in choices" :key="run.id" :value="run.id">{{ run.title }} · {{ clock(run.created_at) }} · {{ label(run.status) }}</option></select></label>
      </div>
      <dl v-if="metrics.length" class="monitor-metrics" aria-label="任务量化指标">
        <div v-for="[key,value,helper] in metrics" :key="String(key)">
          <dt>{{ namedMetric[String(key)]?.[0] || key }}</dt>
          <dd><strong>{{ value ?? '—' }}</strong><small v-if="value!=null">{{ namedMetric[String(key)]?.[1] || (category==='simulation'?'帧':'') }}</small><span>{{ helper }}</span></dd>
        </div>
      </dl>
      <WorkflowTopology :layers="detail.layers" :nodes="visibleNodes" :selected="selected" :neural="category==='intel'" :motion-epoch="motionEpoch" :animate="animate" @select="nodeId=$event" />
      <p v-if="!events.length" class="monitor-note">{{ activeStatuses.has(detail.status) ? '等待首条执行事件' : '这是升级前的任务记录，阶段轨迹未采集。' }}</p>
      <div v-if="events.length" class="monitor-replay">
        <button class="button secondary small" :aria-pressed="playing" @click="toggleReplay"><component :is="playing?Pause:Play" :size="15" />{{ playing ? '暂停回放' : '回放' }}</button>
        <label><span>事件位置 {{ eventIndex }} / {{ events.length }}</span><input type="range" min="0" :max="events.length" :value="eventIndex" aria-label="回放到事件" @input="scrub(Number(($event.target as HTMLInputElement).value))" /></label>
        <button class="button small" :class="atLatest?'primary':'secondary'" :aria-pressed="atLatest" @click="gotoLatest">最新状态</button>
      </div>
      <div class="monitor-caption" role="status"><Clock3 :size="16" /><span>{{ headline }}</span><button v-if="detail.has_delivery && detail.status==='SUCCEEDED'" class="text-button" @click="emit('open','artifacts')">成果中心<ArrowRight :size="14" /></button><button v-else-if="detail.task_kind!=='intel.sync'" class="text-button" @click="emit('task',detail.id)">任务详情<ArrowRight :size="14" /></button></div>
      <div class="monitor-bottom">
        <section class="monitor-inspector">
          <div class="monitor-panel-title"><h3>{{ nodeTitle }}</h3><span v-if="node">{{ nodeLabels[node.state] }}<template v-if="duration!==null"> · {{ duration }} 秒</template></span></div>
          <p>{{ node?.message || '选择节点查看实际记录' }}</p>
          <ul v-if="selectedFacts.length" class="monitor-facts"><li v-for="[key,value] in selectedFacts" :key="key">{{ metricLabels[key]?.[0] }} <strong>{{ key==='bytes' ? size(Number(value)) : value }}</strong> {{ key==='bytes' ? '' : metricLabels[key]?.[1] }}</li></ul>
        </section>
        <section v-if="!report && shown.length" class="monitor-log">
          <div class="monitor-panel-title"><h3>近期事件</h3><span>最近 {{ Math.min(4,shown.length) }} 条</span></div>
          <ol><li v-for="event in shown.slice(-4).reverse()" :key="event.seq"><time :datetime="event.created_at">{{ clock(event.created_at) }}</time><span>{{ event.message }}</span></li></ol>
        </section>
      </div>
      <section v-if="selectedSamples.length" class="monitor-evidence">
        <div class="monitor-panel-title"><h3>可定位的原文片段</h3><span>展示 {{ selectedSamples.length }} 段</span></div>
        <div class="monitor-samples"><article v-for="(sample,index) in selectedSamples" :key="sample.version_id+':'+index">
          <span class="tag">{{ sourceNames[sample.source] || sample.source }}</span>
          <button class="text-button" @click="emit('document',sample.document_id,sample.version_id)">{{ sample.title }}</button>
          <p>{{ sample.excerpt }}</p><small>{{ sample.location }} · {{ sample.version_id }}</small>
        </article></div>
      </section>
    </template>
  </section>
</template>

<style scoped>
.monitor{--monitor-border:var(--line);min-width:0;padding:clamp(var(--s4),2.1vw,var(--s6));display:grid;gap:var(--s4)}
.monitor-head,.monitor-run,.monitor-panel-title{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:var(--s3)}
.monitor-title{display:flex;align-items:center;gap:var(--s3);color:var(--accent)}.monitor-title h2,.monitor-run h3,.monitor-panel-title h3{margin:0;color:var(--text-1)}
.monitor-title h2{font-size:var(--fs-18)}.monitor-title p,.monitor-inspector p{margin:var(--s1) 0;color:var(--text-3);font-size:var(--fs-12)}
.monitor-tabs{display:flex;flex-wrap:wrap;gap:var(--s2);border-bottom:1px solid var(--monitor-border);padding-bottom:var(--s2)}
.monitor-tabs button{min-height:38px;padding:var(--s2) var(--s3);border:1px solid var(--monitor-border);border-radius:var(--r);background:var(--bg-subtle);color:var(--text-2);font-weight:500;font-size:var(--fs-13);transition:background var(--t-fast),border-color var(--t-fast),color var(--t-fast)}
.monitor-tabs button.selected{background:var(--accent-wash);border-color:var(--accent);color:var(--accent-ink)}
.monitor-run h3{font-size:var(--fs-18);overflow-wrap:anywhere}.monitor-run-meta{display:flex;flex-wrap:wrap;align-items:center;gap:var(--s2);margin-top:var(--s1);color:var(--text-3);font-size:var(--fs-12)}
.monitor-select{display:grid;gap:var(--s1);max-width:min(330px,100%);font-size:var(--fs-12);color:var(--text-3)}.monitor-select select{color:var(--text-1);min-height:38px;max-width:100%;padding:var(--s1) var(--s2);background:var(--bg-surface);border:1px solid var(--monitor-border);border-radius:var(--r);font-size:var(--fs-13)}
.monitor-metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(135px,100%),1fr));gap:1px;background:var(--bg-shell-3);border:1px solid var(--bg-shell-3);border-radius:var(--r);overflow:hidden;margin:0}
.monitor-metrics>div{min-width:0;background:var(--bg-shell-2);color:var(--text-on-shell);padding:var(--s3) var(--s4)}
.monitor-metrics dt,.monitor-metrics dd small,.monitor-metrics dd span{font-size:var(--fs-12);color:var(--text-on-shell-dim)}
.monitor-metrics dd{margin:0;display:flex;align-items:baseline;gap:var(--s1);flex-wrap:wrap}.monitor-metrics dd strong{color:var(--accent-glow);font-family:var(--font-mono);font-size:clamp(var(--fs-18),2vw,var(--fs-26));font-weight:600;line-height:1.25;font-variant-numeric:tabular-nums}
.monitor-metrics dd span{flex-basis:100%}.monitor-replay{display:flex;gap:var(--s3);align-items:center;flex-wrap:wrap}
.monitor-replay label{display:grid;gap:var(--s1);flex:1;min-width:125px;color:var(--text-3);font-size:var(--fs-12)}.monitor-replay input{width:100%;margin:0;accent-color:var(--accent)}
.monitor-caption{display:flex;gap:var(--s2);align-items:center;flex-wrap:wrap;background:var(--accent-wash);color:var(--accent-ink);padding:var(--s3) var(--s4);border-radius:var(--r);min-height:44px}.monitor-caption span{flex:1;min-width:120px}
.monitor-bottom,.monitor-samples{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:var(--s3)}.monitor-inspector,.monitor-log,.monitor-evidence{min-width:0;border:1px solid var(--monitor-border);padding:var(--s3);border-radius:var(--r)}
.monitor-panel-title h3{font-size:var(--fs-14);font-weight:600}.monitor-panel-title span,.monitor-note,.monitor-samples small{color:var(--text-3);font-size:var(--fs-12)}
.monitor-log ol,.monitor-facts{list-style:none;margin:var(--s2) 0 0;padding:0}.monitor-log li{display:flex;gap:var(--s2);padding:var(--s1) 0;font-size:var(--fs-12)}.monitor-log li+li{border-top:1px solid var(--monitor-border)}.monitor-log time{white-space:nowrap;color:var(--text-3);font-family:var(--font-mono);font-size:var(--fs-12);font-variant-numeric:tabular-nums}
.monitor-facts{display:flex;flex-wrap:wrap;gap:var(--s1) var(--s3);font-size:var(--fs-12);color:var(--text-2)}.monitor-samples article{border:1px solid var(--monitor-border);border-radius:var(--r);padding:var(--s3);overflow-wrap:anywhere}.monitor-samples{margin-top:var(--s3)}.monitor-samples article>.text-button{margin-left:var(--s1)}
.monitor-samples p{font-size:var(--fs-13);margin:var(--s2) 0}.is-report .monitor-bottom{grid-template-columns:1fr}.is-report .monitor-caption span{font-size:var(--fs-16)}
@media(max-width:700px){.monitor-bottom,.monitor-samples{grid-template-columns:1fr}.monitor-tabs button{min-height:44px}}
</style>
