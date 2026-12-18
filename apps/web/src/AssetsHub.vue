<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { Archive, FolderOpen, Package, Search } from 'lucide-vue-next';
import DeliveryCenter from './DeliveryCenter.vue';
import Portfolio from './Portfolio.vue';

const props = defineProps<{ projectId: string; jobs: any[]; initialView?: 'all'|'deliveries'|'archive' }>();
const emit = defineEmits<{ job: [id: string]; create: [kind: string]; changed: [] }>();
const view = ref(props.initialView || 'all');
const query = ref('');
const category = ref('all');
const scope = computed(() => ({ query:query.value, category:category.value }));
const tabs = [
  {id:'all' as const, title:'全部成果', icon:FolderOpen},
  {id:'deliveries' as const, title:'项目交付', icon:Package},
  {id:'archive' as const, title:'成果档案', icon:Archive},
];
const categories = [['all','全部类别'],['proposal','项目书'],['paper','论文'],['patent','发明专利'],['dataset','仿真数据集'],['intelligence','情报简报']];
watch(() => props.projectId, () => { query.value=''; category.value='all'; });
watch(() => props.initialView, value => { view.value=value || 'all'; });
</script>

<template>
  <div class="assets-hub">
    <section class="panel assets-toolbar" aria-label="成果筛选">
      <div class="assets-tabs"><button v-for="tab in tabs" :key="tab.id" type="button" :aria-pressed="view===tab.id" @click="view=tab.id"><component :is="tab.icon" :size="16" />{{ tab.title }}</button></div>
      <div class="assets-criteria">
        <label class="assets-search"><Search :size="16" /><input v-model="query" aria-label="搜索全部成果" placeholder="按成果名称搜索" /></label>
        <select v-model="category" aria-label="成果类别"><option v-for="[id,name] in categories" :key="id" :value="id">{{ name }}</option></select>
      </div>
    </section>
    <section v-if="view!=='archive'" aria-label="项目交付">
      <h2 v-if="view==='all'" class="assets-section-heading"><Package :size="18" />项目交付</h2>
      <DeliveryCenter :project-id="projectId" :jobs="jobs" :scope="scope" @job="emit('job',$event)" @create="emit('create',$event)" />
    </section>
    <section v-if="view!=='deliveries'" aria-label="成果档案">
      <h2 v-if="view==='all'" class="assets-section-heading"><Archive :size="18" />成果档案</h2>
      <Portfolio :project-id="projectId" :scope="scope" packaged @changed="emit('changed')" />
    </section>
  </div>
</template>

<style scoped>
.assets-hub{display:grid;gap:var(--s6)}.assets-toolbar{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:var(--s3);padding:var(--s3) var(--s4)}
.assets-tabs,.assets-criteria{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap}
.assets-tabs button{display:inline-flex;align-items:center;gap:var(--s2);min-height:38px;padding:var(--s2) var(--s3);color:var(--text-2);background:var(--bg-subtle);border:1px solid var(--line);border-radius:var(--r);font-size:var(--fs-13);transition:background var(--t-fast),border-color var(--t-fast),color var(--t-fast)}
.assets-tabs button[aria-pressed=true]{color:var(--accent-ink);background:var(--accent-wash);border-color:var(--accent);font-weight:600}
.assets-criteria select,.assets-search{background:var(--bg-surface);border:1px solid var(--line);border-radius:var(--r);min-height:38px;color:var(--text-1);padding:var(--s1) var(--s2);font-size:var(--fs-13)}
.assets-search{display:flex;align-items:center;gap:var(--s2)}.assets-search input{background:transparent;border:0;padding:var(--s1);min-width:0;width:160px;font-size:var(--fs-13)}
.assets-section-heading{font-size:var(--fs-16);font-weight:600;display:flex;align-items:center;gap:var(--s2);margin:0 0 var(--s3);color:var(--text-1)}
@media(max-width:670px){.assets-tabs button,.assets-criteria select,.assets-search{min-height:44px}.assets-search input{width:125px}}
</style>
