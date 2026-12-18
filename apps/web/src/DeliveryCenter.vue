<script setup lang="ts">
import { ref, computed, watch, onUnmounted } from 'vue';
import { Package, Download, Search, RefreshCw, FileText, Layers3, ArrowRight, Clock3, AlertCircle, FolderOpen } from 'lucide-vue-next';
import { api, label, date, size } from './api';

const props = defineProps<{ projectId: string; jobs: any[]; scope?: { query:string; category:string } }>();
const emit = defineEmits<{ job: [id: string]; create: [kind: string] }>();
const packages = ref<any[]>([]), loading = ref(false), error = ref('');
const query = ref(''), category = ref('all'), history = ref(false);
let epoch = 0, stopped = false;
const categories = [{ id: 'all', name: '全部成果' }, { id: 'proposal', name: '项目书' }, { id: 'paper', name: '论文' }, { id: 'patent', name: '发明专利' }, { id: 'dataset', name: '仿真数据集' }, { id: 'intelligence', name: '情报简报' }];
const pending = computed(() => props.jobs.filter(j => ['export', 'writing.autopilot', 'simulate'].includes(j.kind) && ['QUEUED', 'RUNNING', 'WAITING_INPUT'].includes(j.status)));
const latest = computed(() => {
  const chosen = new Map<string, any>();
  for (const p of packages.value) {
    const key = p.candidate ? p.id : p.manuscript_id || p.id;
    const old = chosen.get(key);
    if (!old || Number(p.revision || 0) > Number(old.revision || 0) || (Number(p.revision || 0) === Number(old.revision || 0) && p.updated_at > old.updated_at)) chosen.set(key, p);
  }
  return new Set([...chosen.values()].map(p => p.id));
});
const available = computed(() => packages.value.filter(p => history.value || latest.value.has(p.id)));
const filtered = computed(() => {
  const group=props.scope?.category ?? category.value;
  const term=(props.scope?.query ?? query.value).trim().toLowerCase();
  return available.value.filter(p => (group === 'all' || p.kind === group) && p.title.toLowerCase().includes(term));
});
const hiddenCount = computed(() => packages.value.length - latest.value.size);
const documentCount = computed(() => available.value.filter(p => p.kind !== 'dataset').length);
async function load(silent = false) {
  const n = ++epoch, pid = props.projectId;
  if (!silent) loading.value = true;
  try {
    const data = await api(`/deliveries?project_id=${encodeURIComponent(pid)}`);
    if (stopped || n !== epoch || pid !== props.projectId) return;
    packages.value = data; error.value = '';
  } catch (e: any) {
    if (!stopped && n === epoch) error.value = e.message || '交付包加载失败';
  } finally { if (n === epoch) loading.value = false; }
}
watch(() => props.projectId, () => {
  packages.value = []; error.value = ''; query.value = ''; category.value = 'all'; history.value = false;
  load();
}, { immediate: true });
watch(() => props.jobs.map(j => `${j.id}:${j.status}:${j.updated_at}`).join('|'), () => load(true));
onUnmounted(() => { stopped = true; epoch++; });
const removing = ref('');
async function removeDelivery(p: any) {
  const what = p.kind === 'dataset'
    ? `数据集交付包「${p.title}」及其数据文件（${size(p.bytes)}）`
    : `交付包「${p.title}」的 ${p.file_count} 个文件（${size(p.bytes)}）`;
  if (!confirm(`删除${what}？\n任务记录会保留，但已删除的文件无法恢复。`)) return;
  removing.value = p.id;
  try {
    await api(`/deliveries/${p.id}?project_id=${encodeURIComponent(props.projectId)}`, { method: 'DELETE' });
    error.value = '';
    await load();
  } catch (e: any) {
    error.value = e?.message || '删除失败';
  } finally {
    removing.value = '';
  }
}
function attention(p: any) { return p.quality === 'FAIL' || p.quality === 'QUALITY_FAILED'; }
function reviewLabel(p: any) {
  if (attention(p)) return '质检有问题 · 请复核';
  if (p.kind === 'dataset') return p.quality === 'PREVIEWED' ? '预览数据 · 合成' : '仿真合成数据';
  return p.candidate ? '候选成稿 · 待核对' : '辅助生成 · 待审阅';
}
</script>

<template>
  <section class="delivery-center" aria-label="成果交付包">
    <div v-if="!scope" class="delivery-hero">
      <span class="delivery-hero-icon"><Package :size="30" /></span>
      <div><span class="eyebrow">DELIVERABLES</span><h2>成果就绪，一包交付</h2><p>文书、可编辑图源和配图集中交付。按成果归档，同一版本自动合并。</p></div>
      <div class="delivery-summary"><strong>{{ available.length }}</strong><span>个交付包<small>{{ documentCount }} 份文书 · {{ available.length - documentCount }} 份数据集</small></span></div>
    </div>
    <div v-if="pending.length" class="delivery-pending" aria-live="polite"><Clock3 :size="17" /><span>{{ pending.length }} 项生成任务尚未完成，交付包完成后自动出现在这里。</span><button class="text-button" @click="emit('job', pending[0].id)">查看进度<ArrowRight :size="14" /></button></div>
    <div class="delivery-toolbar">
      <div v-if="!scope" class="delivery-search"><Search :size="16" /><input v-model="query" aria-label="搜索交付包" placeholder="搜索成果名称…" /></div>
      <label class="delivery-history"><input v-model="history" type="checkbox" />显示历史版本<span v-if="hiddenCount">（{{ hiddenCount }}）</span></label>
      <button class="button secondary small" :disabled="loading" @click="load()"><RefreshCw :size="14" />刷新</button>
    </div>
    <div v-if="!scope" class="delivery-filters" aria-label="成果类型"><button v-for="c in categories" :key="c.id" :class="{ selected: category === c.id }" :aria-pressed="category === c.id" @click="category = c.id">{{ c.name }}<span>{{ available.filter(p => c.id === 'all' || p.kind === c.id).length }}</span></button></div>
    <div v-if="error" class="notice delivery-error" role="alert"><AlertCircle :size="18" /><span>{{ error }}</span><button class="text-button" @click="load()">重试</button></div>
    <div v-if="loading && !packages.length" class="panel empty" role="status"><RefreshCw :size="30" /><p>正在整理交付包…</p></div>
    <div v-else-if="!filtered.length && !error" class="panel empty delivery-empty"><FolderOpen :size="40" /><strong>{{ packages.length ? '没有匹配的交付包' : '完成生成，领取你的成果' }}</strong><p>{{ packages.length ? '试试其他名称、成果类型或展开历史版本。' : '在写作页面生成交付包，或完成一次仿真任务。这里会自动收录最终成果。' }}</p><div v-if="!packages.length" class="button-row"><button class="button primary" @click="emit('create', 'proposal')">开始写作<ArrowRight :size="14" /></button><button class="button secondary" @click="emit('create', 'simulation')">生成仿真数据集</button></div></div>
    <div v-else class="delivery-grid" :aria-busy="loading">
      <article v-for="p in filtered" :key="p.id" class="panel delivery-card">
        <div class="delivery-card-top"><span :class="['delivery-type-icon', p.kind]"><Layers3 v-if="p.kind === 'dataset'" :size="22" /><FileText v-else :size="22" /></span><span class="delivery-kind">{{ label(p.kind === 'dataset' ? 'simulate' : p.kind) }}</span><span class="delivery-version">{{ p.candidate ? '候选版本' : p.revision ? 'v' + p.revision : '数据包' }}<template v-if="p.manuscript_id && !latest.has(p.id)"> · 历史</template></span></div>
        <h3>{{ p.title }}</h3><div :class="['delivery-review', { attention: attention(p) }]"><span></span>{{ reviewLabel(p) }}</div>
        <div class="delivery-formats"><span v-for="f in p.formats" :key="f">{{ f }}</span></div>
        <p class="delivery-meta"><span>{{ p.file_count }} 个文件</span><span>{{ size(p.bytes) }}{{ p.kind === 'dataset' ? ' 压缩包' : ' 文件合计' }}</span><time>{{ date(p.updated_at) }}</time></p>
        <details v-if="p.files.length" class="delivery-contents"><summary>查看包内文件<span>{{ p.file_count }}</span></summary><ul><li v-for="f in p.files" :key="f.name"><span :title="f.name">{{ f.name }}</span><small>{{ size(f.size) }}</small></li></ul></details>
        <p v-else class="delivery-dataset-note">含仿真产物、标注、场景配置及数据清单。</p>
        <div class="delivery-card-actions"><button class="text-button" @click="emit('job', p.job_id)">生成记录<ArrowRight :size="13" /></button><button class="text-button danger" :disabled="removing === p.id" @click="removeDelivery(p)">{{ removing === p.id ? '删除中…' : '删除' }}</button><a class="button primary small" :href="p.download_url"><Download :size="14" />下载交付包</a></div>
      </article>
    </div>
    <p class="delivery-footnote">文书包保留 Word、PDF、draw.io 图源与引用配图；生成记录与核实项可在任务详情查看。数据集保留必要的数据、标注和配置。</p>
  </section>
</template>

<style scoped>
.delivery-hero{display:flex;align-items:center;gap:var(--s5);padding:var(--s6) var(--s7);background:var(--bg-subtle);border:1px solid var(--line);border-radius:var(--r-lg);margin-bottom:var(--s5)}
.delivery-hero-icon{background:var(--accent-wash);color:var(--accent-ink);width:56px;height:56px;display:grid;place-items:center;border-radius:var(--r-lg);flex-shrink:0}
.delivery-hero h2{margin:var(--s2) 0;font-size:var(--fs-22);font-weight:600;color:var(--text-1)}
.delivery-hero p{margin:0;color:var(--text-2);font-size:var(--fs-13);line-height:1.7}
.delivery-hero .eyebrow{font-size:var(--fs-12);letter-spacing:.12em;color:var(--accent-ink);font-family:var(--font-mono)}
.delivery-summary{margin-left:auto;display:flex;align-items:center;gap:var(--s3);white-space:nowrap}
.delivery-summary strong{font-family:var(--font-mono);font-size:var(--fs-32);font-weight:600;line-height:1.15;color:var(--text-1);font-variant-numeric:tabular-nums}
.delivery-summary span{font-size:var(--fs-13);color:var(--text-2)}
.delivery-summary small{display:block;margin-top:var(--s2);font-size:var(--fs-12);color:var(--text-3)}
.delivery-toolbar{display:flex;align-items:center;gap:var(--s4);margin-bottom:var(--s4)}
.delivery-search{display:flex;align-items:center;gap:var(--s2);border:1px solid var(--line);border-radius:var(--r);padding:0 var(--s3);background:var(--bg-surface);color:var(--text-3);width:300px;min-height:38px}
.delivery-search input{border:0;background:none;box-shadow:none;width:100%;padding:var(--s2) 0;font-size:var(--fs-13);color:var(--text-1)}
.delivery-history{margin-left:auto;display:flex;align-items:center;gap:var(--s1);color:var(--text-3);font-size:var(--fs-12);cursor:pointer;white-space:nowrap}
.delivery-history input{accent-color:var(--accent)}
.delivery-filters{display:flex;gap:var(--s2);flex-wrap:wrap;margin-bottom:var(--s5)}
.delivery-filters button{border:1px solid transparent;background:none;padding:var(--s2) var(--s3);border-radius:var(--r);font-size:var(--fs-13);color:var(--text-2);display:flex;gap:var(--s2);align-items:center;transition:background var(--t-fast),border-color var(--t-fast),color var(--t-fast)}
.delivery-filters button span{font-size:var(--fs-12);color:var(--text-3);opacity:1}
.delivery-filters button.selected{background:var(--accent-wash);color:var(--accent-ink);border-color:var(--accent)}
.delivery-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:var(--s4);align-items:start}
.delivery-card{padding:var(--s5) var(--s6) 0;overflow:hidden}
.delivery-card-top{display:flex;align-items:center;gap:var(--s2)}
.delivery-type-icon{width:40px;height:40px;display:grid;place-items:center;border-radius:var(--r);color:var(--accent-ink);background:var(--accent-wash)}
.delivery-type-icon.paper{color:var(--info);background:var(--info-wash)}
.delivery-type-icon.patent{color:var(--warn);background:var(--warn-wash)}
.delivery-type-icon.dataset{color:var(--text-2);background:var(--bg-inset)}
.delivery-kind{color:var(--text-3);font-size:var(--fs-12)}
.delivery-version{margin-left:auto;font-size:var(--fs-12);color:var(--text-3);background:var(--bg-inset);border-radius:var(--r-sm);padding:var(--s1) var(--s2)}
.delivery-card h3{font-size:var(--fs-15);line-height:1.5;margin:var(--s4) 0 var(--s2);font-weight:600;color:var(--text-1);overflow-wrap:anywhere}
.delivery-review{display:flex;align-items:center;gap:var(--s1);font-size:var(--fs-12);color:var(--text-3)}
.delivery-review>span{width:6px;height:6px;border-radius:50%;background:var(--warn)}
.delivery-review.attention{color:var(--danger)}
.delivery-review.attention>span{background:var(--danger)}
.delivery-formats{display:flex;gap:var(--s1);margin:var(--s4) 0 var(--s3);flex-wrap:wrap}
.delivery-formats>span{border:1px solid var(--line);padding:var(--s1) var(--s2);border-radius:var(--r-sm);font-size:var(--fs-12);color:var(--text-2)}
.delivery-meta{display:flex;gap:var(--s3);flex-wrap:wrap;font-size:var(--fs-12);color:var(--text-3);margin:0 0 var(--s4)}
.delivery-meta time{margin-left:auto}
.delivery-contents{border-top:1px solid var(--line);color:var(--text-2);font-size:var(--fs-12)}
.delivery-contents summary{padding:var(--s3) 0;cursor:pointer}
.delivery-contents summary>span{float:right;color:var(--text-4);font-size:var(--fs-12)}
.delivery-contents ul{list-style:none;margin:0 0 var(--s3);padding:0;max-height:240px;overflow:auto}
.delivery-contents li{display:flex;gap:var(--s2);padding:var(--s2) 0;font-size:var(--fs-12)}
.delivery-contents li>span{overflow-wrap:anywhere;min-width:0}
.delivery-contents small{margin-left:auto;white-space:nowrap;color:var(--text-4);font-size:var(--fs-12)}
.delivery-card-actions{display:flex;justify-content:space-between;align-items:center;gap:var(--s3);padding:var(--s4) 0;border-top:1px solid var(--line)}
.delivery-card-actions .text-button{font-size:var(--fs-12)}
.delivery-dataset-note{font-size:var(--fs-12);color:var(--text-3);line-height:1.7;margin:0 0 var(--s4)}
.delivery-pending{display:flex;align-items:center;gap:var(--s2);font-size:var(--fs-13);color:var(--warn);padding:var(--s3) var(--s4);background:var(--warn-wash);border-radius:var(--r);margin-bottom:var(--s5)}
.delivery-pending .text-button{margin-left:auto;white-space:nowrap}
.delivery-footnote{color:var(--text-3);font-size:var(--fs-12);line-height:1.8;margin:var(--s5) 0}
.delivery-error .text-button{margin-left:auto}
.delivery-empty{padding:var(--s8) var(--s5)}
.delivery-empty p{max-width:420px;line-height:1.7}
.delivery-empty .button-row{margin-top:var(--s3)}
@media(min-width:1750px){.delivery-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:1000px){.delivery-summary{display:none}.delivery-hero{padding:var(--s5)}.delivery-card{padding:var(--s5) var(--s4) 0}}
@media(max-width:760px){.delivery-grid{grid-template-columns:1fr}.delivery-hero{gap:var(--s4);padding:var(--s4)}.delivery-hero h2{font-size:var(--fs-18)}.delivery-hero-icon{width:44px;height:44px;border-radius:var(--r)}.delivery-hero p{font-size:var(--fs-13)}.delivery-toolbar{flex-wrap:wrap;gap:var(--s3)}.delivery-search{width:100%}.delivery-history{margin-left:0;margin-right:auto}.delivery-pending{flex-wrap:wrap}.delivery-pending span{flex:1;min-width:180px}.delivery-filters{gap:var(--s1)}.delivery-filters button{padding:var(--s2) var(--s3)}}
</style>
