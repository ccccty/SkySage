<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue';
import { api, post } from './api';
import { Zap, Play, X, Download, RefreshCw, Clock3, FileText, FolderOpen, AlertCircle, CheckCircle2, Settings2, ListTodo } from 'lucide-vue-next';

const props = defineProps<{ manuscript: any; documents: any[]; experiments: any[]; busy: boolean }>();
const emit = defineEmits<{ refresh: []; track: [id:string] }>();

const plan = ref<any>(null);
const onlineQuery = ref('');
const error = ref('');
const loading = ref(false);
const submitting = ref(false);
const canceling = ref(false);
const dismissed = ref('');
const docs = ref<string[]>([]);
const evs = ref<string[]>([]);
const exps = ref<string[]>([]);
const answers = ref<Record<string, string>>({});
const pendingAnswers = ref<Record<string, string>>({});
let epoch = 0, stopped = false, timer: ReturnType<typeof setTimeout> | undefined;

const run = computed(() => plan.value?.last_run || null);
const status = computed(() => run.value?.status || '');
const isRunning = computed(() => ['QUEUED', 'RUNNING'].includes(status.value));
const view = computed(() => {
  const r = run.value;
  if (!r) return 'form';
  if (dismissed.value === r.id) return 'form';
  if (['QUEUED', 'RUNNING'].includes(r.status)) return 'running';
  if (r.status === 'WAITING_INPUT') return 'waiting';
  if (r.status === 'SUCCEEDED') return 'succeeded';
  if (r.status === 'FAILED') return 'failed';
  return 'form';
});
const engine = computed(() => plan.value?.engine || {});
const preset = computed(() => plan.value?.preset || {});
const materials = computed(() => plan.value?.materials || {});
const ruleChars = computed(() => Number(engine.value.rule_chars || 0).toLocaleString('zh-CN'));
const deliverableLabel = computed(() => preset.value.deliverable_label || preset.value.deliverable || 'docx');
const summary = computed(() => ({ documents: docs.value.length, evidence: evs.value.length, experiments: exps.value.length }));
const progress = computed(() => Math.max(0, Math.min(100, Number(run.value?.progress || 0))));
const phases = computed(() => run.value?.phases || []);
const blocking = computed(() => plan.value?.blocking || []);
const shownQuestions = computed(() => (view.value === 'waiting' ? run.value?.pending_questions || [] : plan.value?.questions || []));
const activeAnswers = computed<Record<string, string>>(() => (view.value === 'waiting' ? pendingAnswers.value : answers.value));
const modelMissing = computed(() => view.value === 'waiting' && /模型|配置/.test(String(run.value?.error || '')));
const deliverables = computed(() => run.value?.bundle_artifact_id ? [{ artifact_id: run.value.bundle_artifact_id, name: '成果交付包.zip', label: 'Word / PDF · 可编辑图源与配图', kind: 'bundle' }] : []);

function initialAnswers(questions: any[] | undefined) {
  const out: Record<string, string> = {};
  for (const q of questions || []) {
    if (q.kind === 'choice') out[q.id] = q.default ?? q.auto_value ?? q.options?.[0]?.value ?? '';
    else out[q.id] = q.default ?? '';
  }
  return out;
}
function applyPlan(p: any) {
  plan.value = p;
  const m = p?.materials || {};
  docs.value = (m.documents || []).map((x: any) => x.id);
  evs.value = (m.evidence || []).map((x: any) => x.id);
  exps.value = (m.experiments || []).map((x: any) => x.id);
  answers.value = initialAnswers(p?.questions);
  pendingAnswers.value = initialAnswers(p?.last_run?.pending_questions);
  error.value = '';
}
async function load(silent = false) {
  const id = props.manuscript?.id;
  if (!id) return;
  const n = ++epoch;
  if (!silent) loading.value = true;
  try {
    const p = await api(`/manuscripts/${id}/autopilot/plan`);
    if (n !== epoch || stopped) return;
    applyPlan(p);
  } catch (e: any) {
    if (n === epoch && !stopped) error.value = e.message;
  } finally {
    if (n === epoch) loading.value = false;
  }
}
async function poll() {
  await load(true);
  if (!stopped && isRunning.value) timer = setTimeout(poll, 3000);
}
watch(isRunning, (value) => {
  clearTimeout(timer);
  if (value && !stopped) timer = setTimeout(poll, 3000);
});
function idsOrNull(kind: 'documents' | 'evidence' | 'experiments', selected: string[]) {
  const all: string[] = (materials.value[kind] || []).map((x: any) => x.id);
  const unchanged = selected.length === all.length && selected.every((id) => all.includes(id));
  return unchanged ? null : [...selected];
}
function answersPayload() {
  const out: Record<string, string> = {};
  for (const q of plan.value?.questions || []) {
    const value = answers.value[q.id];
    if (q.kind !== 'choice' && !String(value || '').trim()) continue;
    if (value !== undefined && value !== null && value !== '') out[q.id] = value;
  }
  return out;
}
function useDefaults() {
  answers.value = initialAnswers(plan.value?.questions);
  docs.value = (materials.value.documents || []).map((x: any) => x.id);
  evs.value = (materials.value.evidence || []).map((x: any) => x.id);
  exps.value = (materials.value.experiments || []).map((x: any) => x.id);
}
async function submit(allDefaults = false) {
  if (!props.manuscript || props.busy || submitting.value || !plan.value) return;
  if (allDefaults) useDefaults();
  submitting.value = true;
  error.value = '';
  try {
    const response = await post(`/manuscripts/${props.manuscript.id}/autopilot`, {
      revision: plan.value?.revision ?? props.manuscript.revision,
      answers: answersPayload(),
      document_ids: idsOrNull('documents', docs.value),
      experiment_ids: idsOrNull('experiments', exps.value),
      evidence_ids: idsOrNull('evidence', evs.value),
      deliverable: preset.value.deliverable || 'docx',
      template: preset.value.template || '',
      instruction: '',
      ...(onlineQuery.value ? { online_query:onlineQuery.value } : {}),
    });
    plan.value = {
      ...plan.value,
      last_run: { id: response?.run_id, job_id: response?.job_id, status: response?.status || 'QUEUED', progress: 0, phase: '等待执行', phases: [], deliverables: [], pending_questions: [], error: null },
    };
    dismissed.value = '';
    emit('refresh');
  } catch (e: any) {
    error.value = e.message;
  } finally {
    submitting.value = false;
  }
}
async function submitAnswers() {
  if (!run.value || props.busy || submitting.value) return;
  submitting.value = true;
  error.value = '';
  try {
    const answersOut: Record<string, string> = {};
    for (const q of run.value?.pending_questions || []) {
      const value = pendingAnswers.value[q.id];
      if (q.kind !== 'choice' && !String(value || '').trim()) continue;
      if (value !== undefined && value !== null && value !== '') answersOut[q.id] = value;
    }
    await post(`/jobs/${run.value.job_id}/answers`, { answers: answersOut });
    await load(true);
  } catch (e: any) {
    error.value = e.message;
  } finally {
    submitting.value = false;
  }
}
async function cancel() {
  if (!run.value || props.busy || canceling.value) return;
  canceling.value = true;
  error.value = '';
  try {
    await post(`/jobs/${run.value.job_id}/cancel`);
    await load(true);
    emit('refresh');
  } catch (e: any) {
    error.value = e.message;
  } finally {
    canceling.value = false;
  }
}
function locationToDeliveries() { window.location.hash = '#artifacts'; }
function again() {
  dismissed.value = run.value?.id || '';
}
function download(id: string) {
  if (!id) return;
  window.open('/api/v1/artifacts/' + id + '/download', '_blank');
}
function jump(hash: string) {
  location.hash = hash;
  window.dispatchEvent(new HashChangeEvent('hashchange'));
}
function goSettings() {
  jump('settings');
}
function goJobs() {
  jump('jobs');
}
watch(() => props.manuscript?.id, () => {
  plan.value = null;
  dismissed.value = '';
  docs.value = [];
  evs.value = [];
  exps.value = [];
  answers.value = {};
  pendingAnswers.value = {};
  error.value = '';
  load();
});
onMounted(() => load());
onUnmounted(() => {
  stopped = true;
  epoch++;
  clearTimeout(timer);
});
</script>

<template>
  <section class="panel autopilot-panel">
    <div class="panel-heading">
      <h3><Zap :size="18" />一键生成成稿<span class="tag autopilot-tag">技能式</span></h3>
      <div class="button-row">
        <button v-if="view === 'form' && plan" class="button secondary small" :disabled="busy || submitting" @click="submit(true)"><Play :size="14" />全部采用默认并生成</button>
        <span v-if="loading" class="helper autopilot-loading"><RefreshCw :size="13" class="spinning" />读取生成计划…</span>
      </div>
    </div>

    <div class="autopilot-content">
      <p v-if="error" class="notice autopilot-error"><AlertCircle :size="16" /><span>{{ error }}</span></p>

      <div v-if="plan" class="autopilot-skill">
        <div class="skill-main">
          <span class="eyebrow">SKILL ENGINE</span>
          <strong>{{ engine.label || engine.id || '写作技能' }}</strong>
          <small>{{ engine.id }}<template v-if="engine.skill"> · {{ engine.skill }}</template></small>
        </div>
        <dl class="skill-stats">
          <div><dt>阶段数</dt><dd>{{ engine.stages || 0 }}</dd></div>
          <div><dt>规则字数</dt><dd>{{ ruleChars }}</dd></div>
          <div><dt>成稿格式</dt><dd>{{ deliverableLabel }}</dd></div>
        </dl>
        <div v-if="preset.template || preset.reason" class="skill-preset">
          <span v-if="preset.language" class="tag">{{ preset.language }}</span>
          <span v-if="preset.template" class="tag">{{ preset.template }}</span>
          <small>{{ preset.reason }}</small>
        </div>
      </div>

      <template v-if="plan && view === 'form'">
        <details class="writing-online"><summary>补充 DSH API 在线检索</summary><label>公开检索关键词<input v-model.trim="onlineQuery" maxlength="128" placeholder="留空时使用已选资料和证据"></label><small>提交时将关键词发送给 DeepSeek。搜索摘要作为线索，引用仍需绑定原文。</small></details>
        <details class="autopilot-materials">
          <summary>
            <span class="autopilot-summary">已自动选用 {{ summary.documents }} 份资料 / {{ summary.evidence }} 条证据 / {{ summary.experiments }} 条实验</span>
            <small>取消勾选可排除单条材料，默认全部采用</small>
          </summary>
          <div class="material-group">
            <strong>资料</strong>
            <p v-if="!(materials.documents || []).length" class="helper">暂无可自动选用的资料，本次按标题与描述生成，缺项进入核实清单。</p>
            <label v-for="d in materials.documents || []" :key="d.id" class="material-row">
              <input v-model="docs" type="checkbox" :value="d.id" />
              <span><strong>{{ d.title }}</strong><small>{{ d.reason }}<template v-if="d.chars"> · {{ Number(d.chars).toLocaleString('zh-CN') }} 字符</template></small></span>
            </label>
          </div>
          <div class="material-group">
            <strong>证据</strong>
            <p v-if="!(materials.evidence || []).length" class="helper">暂无证据片段，正文只使用资料与项目描述。</p>
            <label v-for="e in materials.evidence || []" :key="e.id" class="material-row">
              <input v-model="evs" type="checkbox" :value="e.id" />
              <span><strong>{{ e.title }}</strong><small>{{ e.quote }}</small></span>
            </label>
          </div>
          <div class="material-group">
            <strong>实验</strong>
            <p v-if="!(materials.experiments || []).length" class="helper">暂无实验记录；需要实验的文稿只写实验设计。</p>
            <label v-for="x in materials.experiments || []" :key="x.id" class="material-row">
              <input v-model="exps" type="checkbox" :value="x.id" />
              <span><strong>{{ x.name || x.title }}</strong><small>{{ x.reason }}</small></span>
            </label>
          </div>
          <p v-for="(note, i) in materials.notes || []" :key="'n' + i" class="helper">{{ note }}</p>
        </details>

        <div v-if="shownQuestions.length" class="autopilot-questions">
          <article v-for="q in shownQuestions" :key="q.id" class="autopilot-question" :class="{ blocking: blocking.includes(q.id) }">
            <div class="question-head">
              <strong>{{ q.header || q.id }}</strong>
              <span v-if="blocking.includes(q.id)" class="tag autopilot-blocking">需确认</span>
            </div>
            <p>{{ q.question }}</p>
            <template v-if="q.kind === 'choice'">
              <label v-for="option in q.options || []" :key="option.value" :class="['choice', { selected: activeAnswers[q.id] === option.value }]">
                <input v-model="activeAnswers[q.id]" type="radio" :name="'q-' + q.id" :value="option.value" />
                <span><strong>{{ option.label }}</strong><small v-if="option.hint">{{ option.hint }}</small></span>
              </label>
            </template>
            <textarea v-else v-model="activeAnswers[q.id]" rows="3" :placeholder="q.default ? q.default : '可留空，按资料自动抽取'" />
            <small v-if="q.hint && q.kind === 'choice'" class="helper">{{ q.hint }}</small>
          </article>
        </div>

        <div class="autopilot-launch">
          <button class="button primary" :disabled="busy || submitting || !plan" @click="submit(false)"><Play :size="15" />一键生成成稿</button>
          <span class="helper">预计 {{ plan.estimate?.stages || engine.stages || 0 }} 个阶段 · {{ plan.estimate?.model_calls || 0 }} 次模型调用 · 约 {{ plan.estimate?.minutes || 0 }} 分钟。缺项自动写入核实清单。</span>
        </div>
      </template>

      <template v-else-if="plan && view === 'running'">
        <button v-if="run.job_id" class="button secondary small" @click="emit('track',run.job_id)">在工作流中跟踪</button>
        <div class="autopilot-progress">
          <div class="progress-head">
            <span>当前阶段 · {{ run.phase || '准备执行' }}</span>
            <strong>{{ progress }}%</strong>
          </div>
          <div class="bar"><i :style="{ width: progress + '%' }" /></div>
        </div>
        <ol class="autopilot-timeline">
          <li v-for="phase in phases" :key="phase.id" :class="phase.status">
            <span class="dot"><CheckCircle2 v-if="phase.status === 'done'" :size="13" /><Clock3 v-else :size="13" /></span>
            <div><strong>{{ phase.title || phase.id }}</strong><small v-if="phase.seconds">{{ phase.seconds }} 秒</small></div>
          </li>
          <li v-if="!phases.length" class="pending"><span class="dot"><Clock3 :size="13" /></span><div><strong>等待阶段产物</strong></div></li>
        </ol>
        <div class="autopilot-actions">
          <button class="button secondary small" :disabled="busy || canceling || !isRunning" @click="cancel"><X :size="14" />{{ canceling ? '正在取消' : '取消任务' }}</button>
          <span class="helper">每 3 秒刷新执行计划；取消后已完成阶段产物仍保留在成果中心。</span>
        </div>
      </template>

      <template v-else-if="plan && view === 'waiting'">
        <p class="notice autopilot-waiting"><Clock3 :size="16" /><span>任务等待补充信息：只需确认下列 1–3 项，提交后从断点继续，不重跑已完成阶段。</span></p>
        <div v-if="run.error" class="notice autopilot-error"><AlertCircle :size="16" /><span>{{ run.error }}</span></div>
        <div v-if="modelMissing" class="notice autopilot-settings">
          <Settings2 :size="16" />
          <span>尚未配置主脑模型，无法继续生成。</span>
          <button class="button secondary small" :disabled="busy" @click="goSettings">去系统设置</button>
        </div>
        <article v-for="q in shownQuestions" :key="q.id" class="autopilot-question">
          <div class="question-head"><strong>{{ q.header || q.id }}</strong></div>
          <p>{{ q.question }}</p>
          <template v-if="q.kind === 'choice'">
            <label v-for="option in q.options || []" :key="option.value" :class="['choice', { selected: activeAnswers[q.id] === option.value }]">
              <input v-model="activeAnswers[q.id]" type="radio" :name="'pending-' + q.id" :value="option.value" />
              <span><strong>{{ option.label }}</strong><small v-if="option.hint">{{ option.hint }}</small></span>
            </label>
          </template>
          <textarea v-else v-model="activeAnswers[q.id]" rows="3" :placeholder="q.default ? q.default : '可留空，按资料自动抽取'" />
        </article>
        <div class="autopilot-actions">
          <button class="button primary" :disabled="busy || submitting || modelMissing" @click="submitAnswers"><Play :size="15" />提交补充并继续</button>
          <button v-if="run.job_id" class="text-button" @click="emit('track',run.job_id)">查看工作流</button><button class="text-button" @click="locationToDeliveries">前往成果中心</button><button v-if="run.job_id" class="text-button" :disabled="busy" @click="goJobs">查看任务与核实项</button>
        </div>
      </template>

      <template v-else-if="plan && view === 'succeeded'">
        <div class="autopilot-result-head">
          <div class="result-flags">
            <span :class="['tag', run.quality || 'WARN']">质检 {{ run.quality || 'WARN' }}</span>
            <span v-if="run.adopted_revision" class="tag">已写入 v{{ run.adopted_revision }}</span>
            <span v-if="run.model_calls" class="tag">{{ run.model_calls }} 次模型调用</span>
          </div>
          <small>{{ run.finished_at ? '完成于 ' + new Date(run.finished_at).toLocaleString('zh-CN', { hour12: false }) : '成稿已生成' }}</small>
        </div>
        <div v-if="run.conflict" class="notice autopilot-conflict"><AlertCircle :size="16" /><span>检测到人工编辑与新成稿冲突：已保留你的正文版本，候选成稿仍可下载核对。</span></div>
        <ul class="deliverables">
          <li v-for="d in deliverables" :key="d.artifact_id">
            <span class="deliverable-icon"><FolderOpen v-if="d.kind === 'bundle'" :size="16" /><FileText v-else :size="16" /></span>
            <div><strong>{{ d.name }}</strong><small>{{ d.label }}</small></div>
            <button class="button secondary small" @click="download(d.artifact_id)"><Download :size="14" />下载</button>
          </li>
        </ul>
        <div class="autopilot-actions">
          <button class="button secondary small" :disabled="busy" @click="again"><RefreshCw :size="14" />再次生成</button>
          <button v-if="run.job_id" class="text-button" @click="emit('track',run.job_id)">查看工作流</button><button class="text-button" @click="locationToDeliveries">前往成果中心</button><button v-if="run.job_id" class="text-button" :disabled="busy" @click="goJobs">查看任务与核实项</button>
        </div>
      </template>

      <template v-else-if="plan && view === 'failed'">
        <p class="notice autopilot-error"><AlertCircle :size="16" /><span>{{ run.error || '生成失败，可在任务中心查看完整日志后重试。' }}</span></p>
        <div class="autopilot-actions">
          <button class="button secondary small" :disabled="busy" @click="goJobs"><ListTodo :size="14" />查任务</button>
          <button class="text-button" :disabled="busy" @click="again"><RefreshCw :size="14" />再次生成</button>
        </div>
      </template>

      <div v-if="!plan && !loading && error" class="autopilot-empty">
        <p>暂时无法读取生成计划。确认后端服务可用后重试。</p>
        <button class="button secondary small" @click="load()"><RefreshCw :size="14" />重新读取</button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.autopilot-panel { margin-bottom: var(--s6); border-radius: var(--r); }
.autopilot-tag { background: var(--accent-wash); color: var(--accent-ink); border-radius: var(--r-sm); }
.autopilot-loading { display: inline-flex; align-items: center; gap: var(--s1); margin: 0; color: var(--text-3); font-size: var(--fs-12); }
.autopilot-content { display: flex; flex-direction: column; gap: var(--s4); padding: var(--s5) var(--s6) var(--s6); }
.autopilot-error { display: flex; align-items: flex-start; gap: var(--s2); margin: 0; border-color: var(--danger-wash); color: var(--danger); }
.autopilot-skill { display: grid; grid-template-columns: minmax(180px, 1.1fr) auto; gap: var(--s4) var(--s5); padding: var(--s4) var(--s5); background: var(--bg-shell-2); border: 1px solid var(--line-shell); border-radius: var(--r); color: var(--text-on-shell); }
.skill-main { display: flex; flex-direction: column; gap: var(--s1); min-width: 0; }
.skill-main .eyebrow { color: var(--text-on-shell-dim); }
.skill-main strong { font-size: var(--fs-15); font-weight: 600; letter-spacing: 0; color: var(--text-on-shell); }
.skill-main small { font-size: var(--fs-12); color: var(--text-on-shell-dim); letter-spacing: .02em; overflow-wrap: anywhere; }
.skill-stats { display: flex; gap: var(--s6); align-items: flex-start; margin: 0; }
.skill-stats div { display: flex; flex-direction: column; gap: var(--s1); }
.skill-stats dt { font-size: var(--fs-12); letter-spacing: .08em; color: var(--text-on-shell-dim); }
.skill-stats dd { margin: 0; font-family: var(--font-mono); font-size: var(--fs-16); font-weight: 600; line-height: 1.3; color: var(--accent-glow); font-variant-numeric: tabular-nums; white-space: nowrap; }
.skill-preset { grid-column: 1 / -1; display: flex; align-items: center; gap: var(--s2); flex-wrap: wrap; border-top: 1px solid var(--line-shell); padding-top: var(--s3); }
.skill-preset .tag { background: var(--bg-shell-3); color: var(--text-on-shell); border: 1px solid var(--line-shell); border-radius: var(--r-sm); }
.skill-preset small { font-size: var(--fs-12); color: var(--text-on-shell-dim); }
.autopilot-materials { border: 1px solid var(--line); border-radius: var(--r); background: var(--bg-subtle); padding: var(--s3) var(--s4); }
.autopilot-materials summary { display: flex; align-items: center; justify-content: space-between; gap: var(--s3); flex-wrap: wrap; cursor: pointer; list-style: none; }
.autopilot-materials summary::-webkit-details-marker { display: none; }
.autopilot-materials summary small { font-size: var(--fs-12); color: var(--text-3); }
.autopilot-summary { font-size: var(--fs-13); color: var(--text-2); letter-spacing: 0; }
.material-group { margin-top: var(--s3); border-top: 1px solid var(--line); padding-top: var(--s3); }
.material-group > strong { display: block; font-size: var(--fs-12); letter-spacing: .08em; color: var(--text-3); font-weight: 600; }
.material-row { display: flex; align-items: flex-start; gap: var(--s2); margin: var(--s2) 0 0; font-size: var(--fs-13); color: var(--text-2); cursor: pointer; }
.material-row input { accent-color: var(--accent); margin: 0; flex-shrink: 0; }
.material-row span { display: flex; flex-direction: column; gap: var(--s1); min-width: 0; }
.material-row strong { font-weight: 500; color: var(--text-1); overflow-wrap: anywhere; }
.material-row small { font-size: var(--fs-12); line-height: 1.7; color: var(--text-3); overflow-wrap: anywhere; }
.autopilot-questions { display: flex; flex-direction: column; gap: var(--s3); }
.autopilot-question { border: 1px solid var(--line); border-left: 3px solid var(--info); border-radius: var(--r); padding: var(--s3) var(--s4); background: var(--bg-surface); }
.autopilot-question.blocking { border-left-color: var(--warn); background: var(--warn-wash); }
.question-head { display: flex; align-items: center; gap: var(--s2); }
.question-head strong { font-size: var(--fs-14); font-weight: 600; color: var(--text-1); }
.autopilot-blocking { background: var(--warn-wash); color: var(--warn); border-radius: var(--r-sm); }
.autopilot-question > p { margin: var(--s2) 0 var(--s3); font-size: var(--fs-13); line-height: 1.7; color: var(--text-2); }
.choice { display: flex; align-items: flex-start; gap: var(--s2); padding: var(--s2) var(--s3); border: 1px solid var(--line); border-radius: var(--r); margin-top: var(--s2); cursor: pointer; color: var(--text-2); transition: border-color var(--t-fast), background var(--t-fast); }
.choice.selected { border-color: var(--accent); background: var(--accent-wash); color: var(--accent-ink); }
.choice input { accent-color: var(--accent); margin: 0; flex-shrink: 0; }
.choice span { display: flex; flex-direction: column; gap: var(--s1); }
.choice strong { font-size: var(--fs-13); font-weight: 500; color: var(--text-1); }
.choice small { font-size: var(--fs-12); line-height: 1.7; color: var(--text-3); }
.autopilot-question textarea { width: 100%; border: 1px solid var(--line); border-radius: var(--r); padding: var(--s2) var(--s3); font: inherit; font-size: var(--fs-13); line-height: 1.7; color: var(--text-1); background: var(--bg-surface); resize: vertical; }
.autopilot-launch { display: flex; align-items: center; gap: var(--s4); flex-wrap: wrap; border-top: 1px solid var(--line); padding-top: var(--s4); }
.autopilot-launch .helper { margin: 0; }
.autopilot-progress { display: flex; flex-direction: column; gap: var(--s2); }
.progress-head { display: flex; align-items: baseline; justify-content: space-between; font-size: var(--fs-12); color: var(--text-3); }
.progress-head strong { font-family: var(--font-mono); font-size: var(--fs-18); font-weight: 600; line-height: 1.2; color: var(--accent); font-variant-numeric: tabular-nums; }
.autopilot-progress .bar { height: 6px; background: var(--bg-inset); border-radius: var(--r-sm); overflow: hidden; }
.autopilot-progress .bar i { display: block; height: 100%; background: var(--accent); transition: width var(--t) var(--ease); }
.autopilot-timeline { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--s2); }
.autopilot-timeline li { display: flex; align-items: flex-start; gap: var(--s3); padding: var(--s2) var(--s3); border: 1px solid var(--line); border-left: 3px solid var(--line-strong); border-radius: var(--r); background: var(--bg-subtle); color: var(--text-2); }
.autopilot-timeline li:last-child { border-bottom: 1px solid var(--line); }
.autopilot-timeline .dot { display: grid; place-items: center; width: var(--s5); height: var(--s5); border: 1px solid var(--line); border-radius: var(--r-sm); background: var(--bg-subtle); color: var(--text-4); flex-shrink: 0; }
.autopilot-timeline li.done .dot { border-color: var(--ok); background: var(--ok); color: var(--bg-surface); }
.autopilot-timeline li.active { color: var(--text-1); border-left-color: var(--info); background: var(--info-wash); }
.autopilot-timeline li.active .dot { border-color: var(--info); background: var(--info); color: var(--bg-surface); }
.autopilot-timeline div { display: flex; align-items: baseline; gap: var(--s2); }
.autopilot-timeline strong { font-size: var(--fs-13); font-weight: 500; }
.autopilot-timeline small { font-size: var(--fs-12); color: var(--text-4); }
.autopilot-actions { display: flex; align-items: center; gap: var(--s3); flex-wrap: wrap; border-top: 1px solid var(--line); padding-top: var(--s3); }
.autopilot-actions .helper { margin: 0; }
.autopilot-waiting { display: flex; align-items: flex-start; gap: var(--s2); margin: 0; }
.autopilot-settings { display: flex; align-items: center; gap: var(--s3); margin: 0; border-color: var(--warn-wash); color: var(--warn); }
.autopilot-settings span { flex: 1; }
.autopilot-result-head { display: flex; align-items: center; justify-content: space-between; gap: var(--s4); flex-wrap: wrap; border: 1px solid var(--line); border-radius: var(--r); padding: var(--s3) var(--s4); background: var(--bg-subtle); }
.result-flags { display: flex; align-items: center; gap: var(--s2); flex-wrap: wrap; }
.result-flags .tag { border-radius: var(--r-sm); }
.result-flags .tag.WARN { background: var(--warn-wash); color: var(--warn); }
.autopilot-result-head > small { font-size: var(--fs-12); color: var(--text-3); }
.autopilot-conflict { display: flex; align-items: flex-start; gap: var(--s2); margin: 0; border-color: var(--warn-wash); color: var(--warn); }
.deliverables { list-style: none; margin: 0; padding: 0; border: 1px solid var(--line); border-radius: var(--r); }
.deliverables li { display: flex; align-items: center; gap: var(--s3); padding: var(--s3) var(--s4); border-bottom: 1px solid var(--line); }
.deliverables li:last-child { border-bottom: 0; }
.deliverable-icon { display: grid; place-items: center; width: var(--s7); height: var(--s7); border: 1px solid var(--line); border-radius: var(--r); background: var(--bg-subtle); color: var(--accent); flex-shrink: 0; }
.deliverables div { flex: 1; display: flex; flex-direction: column; gap: var(--s1); min-width: 0; }
.deliverables strong { font-size: var(--fs-13); font-weight: 500; color: var(--text-1); overflow-wrap: anywhere; }
.deliverables small { font-size: var(--fs-12); color: var(--text-3); }
.autopilot-empty { display: flex; align-items: center; gap: var(--s4); flex-wrap: wrap; }
.autopilot-empty p { font-size: var(--fs-13); color: var(--text-3); margin: 0; }
@media (max-width: 760px) {
  .autopilot-skill { grid-template-columns: 1fr; }
  .skill-stats { gap: var(--s4); }
  .autopilot-content { padding: var(--s4); }
}
</style>
