<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { BookOpen, ExternalLink, Upload } from 'lucide-vue-next';
import { api } from './api';
import { pageUrl } from './portalRoutes';

interface Edition { revision: number; topic: string; summary: string }
const props = defineProps<{ projectId: string; manuscriptId: string; revision: number; dirty: boolean }>();
const current = ref<Edition | null>(null);
const versions = ref<{ revision: number }[]>([]);
const selection = ref(props.revision);
const topic = ref('');
const summary = ref('');
const open = ref(false);
const busy = ref(false);
const error = ref('');
const notice = ref('');
const abort = new AbortController();
const endpoint = computed(() => '/portal/publications/' + encodeURIComponent(props.manuscriptId));
const scoped = computed(() => endpoint.value + '?project_id=' + encodeURIComponent(props.projectId));

async function refresh() {
  try {
    const status = await api<{ current: Edition | null }>(scoped.value, { signal: abort.signal });
    current.value = status.current;
    topic.value = current.value?.topic || '';
  } catch (err) {
    if (!abort.signal.aborted) error.value = (err as Error).message;
  }
}

async function showForm() {
  open.value = !open.value;
  if (!open.value) return;
  error.value = '';
  notice.value = '';
  summary.value = '';
  selection.value = props.revision;
  try {
    versions.value = await api('/manuscripts/' + encodeURIComponent(props.manuscriptId) + '/versions', { signal: abort.signal });
  } catch (err) {
    if (!abort.signal.aborted) error.value = (err as Error).message;
  }
}

async function submit(remove = false) {
  busy.value = true;
  error.value = '';
  notice.value = '';
  try {
    const status = await api<{ current: Edition | null }>(remove ? scoped.value : endpoint.value, {
      method: remove ? 'DELETE' : 'PUT', signal: abort.signal,
      body: remove ? undefined : JSON.stringify({
        project_id: props.projectId, revision: selection.value, topic: topic.value, summary: summary.value,
      }),
    });
    current.value = status.current;
    notice.value = remove ? '已从研报中心下架。' : '已上架到本机研报中心。';
    open.value = false;
  } catch (err) {
    if (!abort.signal.aborted) error.value = (err as Error).message;
  } finally {
    busy.value = false;
  }
}

onMounted(refresh);
onUnmounted(() => abort.abort());
</script>

<template>
  <section class="panel publication-panel">
    <div class="panel-heading">
      <div>
        <h3><BookOpen :size="17" />研报中心上架</h3>
        <small>{{ current ? '门户正在展示 v' + current.revision : '选择已保存的稿件版本上架' }}</small>
      </div>
      <div class="button-row">
        <a v-if="current" class="button secondary small" :href="pageUrl('report-detail', { id: manuscriptId, project: projectId })">查看研报 <ExternalLink :size="14" /></a>
        <button v-if="current" type="button" class="button secondary small" :disabled="busy" @click="submit(true)">下架</button>
        <button type="button" class="button primary small" :disabled="busy" @click="showForm"><Upload :size="14" />{{ open ? '收起' : current ? '更新展示版本' : '选择版本上架' }}</button>
      </div>
    </div>
    <form v-if="open" class="form-body" @submit.prevent="submit()">
      <div class="form-row">
        <label>上架版本<select v-model.number="selection" :disabled="!versions.length"><option v-for="v in versions" :key="v.revision" :value="v.revision">v{{ v.revision }}</option></select></label>
        <label>主题<input v-model="topic" maxlength="80" placeholder="如遥感技术、科研政策"></label>
      </div>
      <label>摘要<textarea v-model="summary" maxlength="500" rows="3" placeholder="留空时使用所选版本的正文开头"></textarea></label>
      <p v-if="dirty" class="helper">编辑器有未保存修改。上架使用所选的已保存版本。</p>
      <div><button type="submit" class="button primary small" :disabled="busy || !versions.length">{{ busy ? '正在上架…' : '确认上架 v' + selection }}</button></div>
    </form>
    <p v-if="error || notice" class="publication-feedback" :role="error ? 'alert' : 'status'">{{ error || notice }}</p>
  </section>
</template>

<style scoped>
.publication-panel .panel-heading { flex-wrap: wrap; gap: var(--s3); }
.publication-panel h3 { display:flex; align-items:center; gap:8px; }
.publication-panel small { display:block; color:var(--text-3); margin-top:4px; }
.publication-feedback { padding:0 var(--s4); }
</style>

