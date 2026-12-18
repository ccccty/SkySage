<script setup lang="ts">
import { ref, computed, nextTick, onMounted, onUnmounted, watch } from 'vue';
import { Package, LayoutDashboard, Radar, Library, Telescope, FileText, BookOpen, Fingerprint, Layers3, FolderOpen, Settings2, ChevronDown, Plus, Search, ArrowUpRight, ArrowRight, Check, Play, RefreshCw, Upload, X, Save, Download, Cpu, Globe2, Database, Activity, CircleHelp, PanelLeftClose, ListTodo, FlaskConical, Link, AlertCircle, CheckCircle2, Clock3, Zap, Workflow, Satellite } from 'lucide-vue-next';
import { marked } from 'marked';
import DOMPurify from 'dompurify';
import { api, post, label, date, size } from './api';
import AssetsHub from './AssetsHub.vue';
import RunMonitor from './RunMonitor.vue';
import type { WorkflowKind } from './workflowModel';
import WritingWorkflow from './WritingWorkflow.vue';
import AutoPilot from './AutoPilot.vue';
import VisualAuthoring from './VisualAuthoring.vue';
import IntelStream from './IntelStream.vue';
import SourceWorkbench from './SourceWorkbench.vue';
import { manuscriptPreview } from './manuscriptPreview';
import ThemePicker from './ThemePicker.vue';
import ReportPublication from './ReportPublication.vue';
import DataCenter from './DataCenter.vue';
import SpaceDomain from './SpaceDomain.vue';
import { inPortal, readHash } from './portalRoutes';

const nav = [
  { id: 'overview', text: '项目概览', icon: LayoutDashboard, group: '工作空间' },
  { id: 'data', text: '统一数据中心', icon: Database },
  { id: 'sources', text: '信源与采集', icon: Radar, group: '情报生产' },
  { id: 'intel-feed', text: '情报流', icon: Activity },
  { id: 'library', text: '资料与证据', icon: Library },
  { id: 'intelligence', text: '情报研判', icon: Telescope },
  { id: 'space', text: '太空态势', icon: Satellite },
  { id: 'runs', text: '工作流监控', icon: Workflow },
  { id: 'proposal', text: '项目书', icon: FileText, group: '研究与成果' },
  { id: 'paper', text: '论文', icon: BookOpen },
  { id: 'patent', text: '发明专利', icon: Fingerprint },
  { id: 'simulation', text: '仿真数据集', icon: Layers3 },
  { id: 'artifacts', text: '成果中心', icon: FolderOpen },
  { id: 'jobs', text: '任务中心', icon: ListTodo, group: '管理' },
  { id: 'settings', text: '系统设置', icon: Settings2 },
];
const initialRoute = readHash(location.hash);
const initialPage = initialRoute.page;
let acceptedHash = location.hash;
const active = ref(initialPage==='portfolio'?'artifacts':nav.some(n=>n.id===initialPage)?initialPage:'overview');
const assetsView = ref<'all'|'archive'>(initialPage==='portfolio'?'archive':'all');
const runKind = ref<WorkflowKind>();
const runFocus = ref('');
const currentNav = computed(() => nav.find(n => n.id === active.value) || nav[0]!);
const projects = ref<any[]>([]); const projectId = ref(initialRoute.params.get('project') || localStorage.getItem('tq-project') || 'prj_default');
const currentProject = computed(() => projects.value.find(p => p.id === projectId.value));
const overview = ref<any>({ counts: {}, providers: [], recent_jobs: [], recent_documents: [] });
const sources = ref<any[]>([]); const documents = ref<any[]>([]); const evidence = ref<any[]>([]); const manuscripts = ref<any[]>([]);
const sourceCatalog = ref<any[]>([]);
const jobList = ref<any[]>([]); const datasets = ref<any[]>([]); const artifacts = ref<any[]>([]); const scenes = ref<any[]>([]); const experiments = ref<any[]>([]); const engines = ref<any[]>([]);
const loading = ref(false); const busy = ref(false); const toast = ref<{ text: string; error: boolean } | null>(null); let toastTimer: ReturnType<typeof setTimeout>;
const dialog = ref(''); const form = ref<any>({}); const selectedDoc = ref<any>(null); const selectedVersion = ref('');
const docVersion = computed(() => selectedDoc.value?.versions?.find((x: any) => x.id === selectedVersion.value));
const quote = ref(''); const quoteNote = ref(''); const documentFilter = ref('');
const filteredDocs = computed(() => documents.value.filter(x => x.title.toLowerCase().includes(documentFilter.value.toLowerCase())));
const query = ref(''); const searchMode = ref('hybrid'); const searchResult = ref<any>(null); const searching = ref(false);
const msId = ref(''); const draft = ref(''); const draftRevision = ref(1); const dirty = ref(false); const preview = ref(false); const instruction = ref(''); const selectedEvidence = ref<string[]>([]);
const writing = computed(() => ['proposal', 'paper', 'patent', 'intelligence'].includes(active.value));
const kindManuscripts = computed(() => manuscripts.value.filter(x => x.kind === active.value));
const currentMs = computed(() => manuscripts.value.find(x => x.id === msId.value));
const previewHtml = computed(() => manuscriptPreview(draft.value));
const versions = ref<any[]>([]); const selectedJob = ref<any>(null);
const jobReviewFiles = computed(() => artifacts.value.filter(a => a.job_id === selectedJob.value?.id && (['checklist','quality_report'].includes(a.kind) || ['核实清单.md','workflow-quality.json'].includes(a.name))));
const simulation = ref({ name: '', scene: 'platform_demo.json', mode: 'preview', frames: 2, seed: 42, modalities: ['ir', 'lidar'] });
const simulationMode=ref('studio');
const availableModalities = computed(() => scenes.value.find(x=>x.id===simulation.value.scene)?.modalities || []);
watch(()=>simulation.value.scene,()=>{simulation.value.modalities=simulation.value.modalities.filter(x=>availableModalities.value.includes(x));if(!simulation.value.modalities.length)simulation.value.modalities=availableModalities.value.slice(0,2);});
const config = ref<any>(null); const secrets = ref({ api_key: '', search_api_key: '', kb_api_key: '', local_api_key: '' });
const activeCount = computed(() => jobList.value.filter(j => ['QUEUED', 'RUNNING', 'WAITING_INPUT'].includes(j.status)).length);
const moduleDescriptions: Record<string, string> = { data: '集中查找爬取记录、项目资料、研究稿件、数据集与文件产物。', overview: '让信息、研究与成果，在同一个项目中连接。', sources: '管理信息来源，按需采集公开网页与 RSS。', library: '联合检索、保存原文，为研究建立可追溯的依据。', intelligence: '从多源资料形成有依据的专题判断。', space: '按域与节点看太空条目，展开专题证据并生成研判。', 'intel-feed': '浏览本地爬虫采集的防务情报流，筛选后一键存入资料库。', proposal: '从指南与研究需求，组织可审阅的项目书。', paper: '连接文献、方法与真实实验材料，形成论文草稿。', patent: '整理技术交底、技术特征与发明专利申请草稿。', simulation: '复用多模态仿真引擎，生成带配置和清单的数据集。', portfolio: '浏览你的既有论文、项目书、专利、数据集与在线演示，并选作当前研究材料。', artifacts: '统一领取本项目交付包，浏览并复用已有成果。', runs: '追踪真实任务的信源、处理阶段、指标与交付结果。', jobs: '查看执行进度、日志和需要补充的配置。', settings: '配置主脑、在线检索与现有知识库接口。' };

function notify(text: string, error = false) { toast.value = { text, error }; clearTimeout(toastTimer); toastTimer = setTimeout(() => toast.value = null, error ? 9000 : 4500); }
async function action(fn: () => Promise<void>) { if (busy.value) return; busy.value = true; try { await fn(); } catch (e: any) { notify(e.message, true); } finally { busy.value = false; } }
let editEpoch=0; let refreshEpoch=0; let searchEpoch=0;
function focusMain(){document.querySelector('main h1')?.scrollIntoView({block:'start'});document.querySelector<HTMLElement>('main h1')?.focus();}
function markDirty(){dirty.value=true;editEpoch++;}
function mayLeave(){return !dirty.value || confirm('当前修改尚未保存，是否离开？');}
function go(id:string){
  const legacyArchive=id==='portfolio';
  if(legacyArchive)id='artifacts';
  if(id===active.value)return;
  if(!mayLeave())return;
  if(id==='artifacts')assetsView.value=legacyArchive?'archive':'all';
  if(id==='runs'){runKind.value=undefined;runFocus.value='';}
  dirty.value=false;active.value=id;acceptedHash='#'+id;location.hash=id;selectedDoc.value=null;
}
function openMonitor(kind?:WorkflowKind,id=''){
  go('runs');
  if(active.value!=='runs')return;
  runKind.value=kind;
  runFocus.value=id;
  selectedJob.value=null;
}
function openJobMonitor(id:string){
  openMonitor(undefined,id);
}
const contextualFlow = computed<WorkflowKind|undefined>(() => {
  if(active.value==='intel-feed' || active.value==='sources')return 'intel';
  if(['proposal','paper','patent','simulation'].includes(active.value))return active.value as WorkflowKind;
});
function selectProject(event:Event){
  const target=event.target as HTMLSelectElement;
  if(target.value===projectId.value)return;
  if(!mayLeave()){target.value=projectId.value;return;}
  dirty.value=false;
  if (readHash(location.hash).params.size) {
    acceptedHash='#'+active.value;
    history.replaceState(null, '', acceptedHash);
  }
  projectId.value=target.value;
}
async function applyLocationTarget(params: URLSearchParams) {
  await nextTick();
  if (params.toString() !== readHash(location.hash).params.toString()) return;
  const document = params.get('document');
  if (active.value === 'library' && document) await openDoc(document, params.get('version') || undefined);
  const run = params.get('run');
  if (active.value === 'runs' && run) runFocus.value = run;
  const manuscript = params.get('manuscript');
  if (writing.value && manuscript && kindManuscripts.value.some(item => item.id === manuscript)) chooseMs(manuscript);
  const job = params.get('job');
  if (active.value === 'jobs' && job) await showJob(job);
}
function hashChanged() {
  const { page, params } = readHash(location.hash);
  if (location.hash === acceptedHash) return;
  if (!mayLeave()) {
    history.replaceState(null, '', acceptedHash || '#'+active.value);
    return;
  }
  acceptedHash = location.hash;
  dirty.value = false;
  if (inPortal(page)) return;
  const next = page === 'portfolio' ? 'artifacts' : nav.some(n => n.id === page) ? page : 'overview';
  if (page === 'portfolio') assetsView.value = 'archive';
  if (next === 'runs') { runKind.value = undefined; runFocus.value = ''; }
  active.value = next;
  selectedDoc.value = null;
  const project = params.get('project');
  if (project && project !== projectId.value && projects.value.some(item => item.id === project)) {
    projectId.value = project;
  } else {
    void applyLocationTarget(params);
  }
}
function beforeUnload(event:BeforeUnloadEvent){if(dirty.value){event.preventDefault();event.returnValue='';}}
function q() { return '?project_id=' + encodeURIComponent(projectId.value); }
async function refresh(silent=false){
  const epoch=++refreshEpoch;const pid=projectId.value;
  if(!silent)loading.value=true;
  try{
    const values=await Promise.all([api('/overview'+q()),api('/sources'+q()),api('/documents'+q()),api('/evidence'+q()),api('/manuscripts'+q()),api('/jobs'+q()),api('/datasets'+q()),api('/artifacts'+q()),api('/experiments'+q())]);
    if(pid!==projectId.value || epoch!==refreshEpoch)return;
    values[4]=values[4].map((m:any)=>{const old=manuscripts.value.find(x=>x.id===m.id);return old && old.revision>m.revision?old:m;});
    [overview.value,sources.value,documents.value,evidence.value,manuscripts.value,jobList.value,datasets.value,artifacts.value,experiments.value]=values;
    if(!dirty.value && currentMs.value && currentMs.value.revision>=draftRevision.value)loadDraft(currentMs.value);
  }catch(e:any){if(!silent && epoch===refreshEpoch)notify(e.message,true);}
  finally{if(epoch===refreshEpoch)loading.value=false;}
}
function loadDraft(m:any){draft.value=m.content;draftRevision.value=m.revision;selectedEvidence.value=[...(m.metadata.evidence_ids||[])];dirty.value=false;editEpoch++;}
function chooseMs(id:string){if(dirty.value && !confirm('当前修改尚未保存，是否切换？'))return;msId.value=id;const m=manuscripts.value.find(x=>x.id===id);if(m)loadDraft(m);}
watch(active,()=>{if(writing.value){const m=kindManuscripts.value[0];msId.value=m?.id||'';if(m)loadDraft(m);}});
watch(projectId,async()=>{
  refreshEpoch++;searchEpoch++;searching.value=false;
  runFocus.value='';
  localStorage.setItem('tq-project',projectId.value);dirty.value=false;msId.value='';selectedDoc.value=null;selectedJob.value=null;searchResult.value=null;
  documents.value=[];evidence.value=[];manuscripts.value=[];datasets.value=[];artifacts.value=[];sources.value=[];jobList.value=[];experiments.value=[];
  overview.value={counts:{},providers:[],recent_jobs:[],recent_documents:[]};
  await refresh();if(writing.value && kindManuscripts.value[0])chooseMs(kindManuscripts.value[0].id);
  void applyLocationTarget(readHash(location.hash).params);
});
function openDialog(type: string) { dialog.value = type; form.value = type === 'source' ? { name: '', url: '', kind: 'rss' } : type === 'text' ? { title: '', content: '' } : type === 'experiment' ? { name: '', dataset_id: '', code_version: '', metrics: '{}', notes: '' } : { name: '', description: '', title: '' }; }
async function submitDialog() {
  await action(async () => {
    if (dialog.value === 'project') { const p = await post('/projects', { name: form.value.name, description: form.value.description }); projects.value.push(p); projectId.value = p.id; }
    if (dialog.value === 'source') await post('/sources', { project_id: projectId.value, ...form.value });
    if (dialog.value === 'text') await post('/documents/text', { project_id: projectId.value, ...form.value });
    if (dialog.value === 'manuscript') { const m = await post('/manuscripts', { project_id: projectId.value, kind: active.value, title: form.value.title }); manuscripts.value.unshift(m); chooseMs(m.id); }
    if (dialog.value === 'experiment') await post('/experiments', { project_id: projectId.value, name: form.value.name, dataset_id: form.value.dataset_id || null, code_version: form.value.code_version, metrics: JSON.parse(form.value.metrics), notes: form.value.notes });
    dialog.value = ''; await refresh(); notify('已保存');
  });
}
async function doSearch(){
  if(!query.value.trim())return;
  const epoch=++searchEpoch;const pid=projectId.value;searching.value=true;
  try{const result=await post('/search',{project_id:pid,query:query.value,mode:searchMode.value});if(epoch===searchEpoch && pid===projectId.value)searchResult.value=result;}
  catch(e:any){if(epoch===searchEpoch && pid===projectId.value){notify(e.message,true);searchResult.value=null;}}
  finally{if(epoch===searchEpoch)searching.value=false;}
}
async function collectUrl(url: string, title = '') { await action(async () => { await post('/collection-jobs', { project_id: projectId.value, url, title }); notify('采集任务已提交，可在任务中心查看'); await refresh(); }); }
async function collectSource(id: string) { await action(async () => { await post('/sources/' + id + '/collect'); notify('已提交采集任务'); await refresh(); }); }
async function importLegacy() { await action(async () => { await post('/legacy/import', {project_id:projectId.value,limit:200}); notify('正在从复制后的数据库导入历史情报摘要'); await refresh(); }); }
function chooseCatalog(event:Event) {const item=sourceCatalog.value.find(x=>x.id===(event.target as HTMLSelectElement).value);if(item){form.value.name=item.name;form.value.url=item.url;form.value.kind='rss';}}
async function fileChanged(event: Event) { const file = (event.target as HTMLInputElement).files?.[0]; if (!file) return; await action(async () => { const data = new FormData(); data.append('file', file); await api('/uploads' + q(), { method: 'POST', body: data }); notify('文件已上传，正在提取正文'); await refresh(); }); (event.target as HTMLInputElement).value = ''; }
async function openDoc(id: string, version?:string) { const pid=projectId.value; await action(async () => { const doc=await api('/documents/'+encodeURIComponent(id)); if(pid!==projectId.value || active.value!=='library')return; if(doc.project_id && doc.project_id!==pid) throw new Error('资料不属于当前项目'); selectedDoc.value=doc;selectedVersion.value=doc.versions.find((item:any)=>item.id===version)?.id || doc.versions[0]?.id;quote.value='';quoteNote.value=''; }); }
function openRunDocument(id:string,version:string){go('library');if(active.value==='library')void openDoc(id,version);}
function captureQuote() { const s = window.getSelection()?.toString(); if (s?.trim()) quote.value = s; }
async function addEvidence() { await action(async () => { await post('/evidence', { project_id: projectId.value, version_id: selectedVersion.value, quote: quote.value, note: quoteNote.value }); quote.value = ''; notify('已保存为可定位证据'); await refresh(); }); }
async function saveDraft(){
  const snapshot={id:msId.value,project:projectId.value,epoch:editEpoch,content:draft.value,revision:draftRevision.value,evidence:[...selectedEvidence.value]};
  const m=await api('/manuscripts/'+snapshot.id,{method:'PATCH',body:JSON.stringify({content:snapshot.content,revision:snapshot.revision,evidence_ids:snapshot.evidence})});
  if(snapshot.project===projectId.value){
    const index=manuscripts.value.findIndex(x=>x.id===m.id);if(index>=0)manuscripts.value[index]=m;
    if(snapshot.id===msId.value){
      if(snapshot.epoch===editEpoch)loadDraft(m);
      else{draftRevision.value=m.revision;dirty.value=true;}
    }
    await refresh();
  }
}
async function prepareAction(){
  const project=projectId.value,id=msId.value;
  if(dirty.value)await saveDraft();
  if(project!==projectId.value || id!==msId.value)throw new Error('已切换项目或稿件，请在当前页面重新操作');
  if(dirty.value)throw new Error('保存期间有新输入，请先保存最新修改');
}
const quickTitle = ref('');const autopilotEpoch = ref(0);
async function startFromScratch(){
  if(busy.value)return;
  const kind=active.value;
  const title=(quickTitle.value.trim()||`${currentProject.value?.name || '研究'} · ${label(kind)}`);
  await action(async()=>{
    const created=await post('/manuscripts',{project_id:projectId.value,kind,title});
    manuscripts.value.unshift(created);chooseMs(created.id);quickTitle.value='';
    await post('/manuscripts/'+created.id+'/autopilot',{revision:1,answers:{},document_ids:[],experiment_ids:[],evidence_ids:[],deliverable:'',template:'',instruction:''});
    autopilotEpoch.value++;
    notify('已提交一键生成：进度、询问卡与成稿都在上方面板');
    await refresh();
  });
}
async function generate(){await action(async()=>{await prepareAction();await post('/manuscripts/'+msId.value+'/generate',{revision:draftRevision.value,instruction:instruction.value,evidence_ids:[...selectedEvidence.value]});notify('写作任务已提交；主脑未配置时会等待配置');await refresh();});}
async function generateVisuals(instruction:string,spec?:any){await action(async()=>{await prepareAction();await post('/manuscripts/'+msId.value+'/visuals',{revision:draftRevision.value,instruction,...(spec?{spec}:{})});notify('图式任务已提交，完成后保存为新版本；可在任务中心查看渲染进度');await refresh();});}
async function runWorkflow(payload:any){await action(async()=>{await prepareAction();await post('/manuscripts/'+msId.value+'/workflow',{...payload,revision:draftRevision.value,instruction:instruction.value,evidence_ids:[...selectedEvidence.value]});notify('分阶段流程已提交；每阶段产物独立保存，可在任务中心恢复');await refresh();});}
async function exportDraft(format:string){await action(async()=>{
  await prepareAction();
  const pid=projectId.value,page=active.value,id=msId.value;
  await post('/manuscripts/'+id+'/export',{format,revision:draftRevision.value});
  if(pid!==projectId.value)return;
  notify('交付包生成中，完成后在成果中心领取 Word、PDF 和图源');await refresh();
  if(pid===projectId.value && page===active.value && id===msId.value)go('artifacts');
});}
async function showVersions() { await action(async () => { versions.value = await api('/manuscripts/' + msId.value + '/versions'); dialog.value = 'versions'; }); }
let jobEpoch=0;
async function showJob(id: string) {
  const pid=projectId.value, n=++jobEpoch;
  try{
    const job=await api('/jobs/'+id);
    if(n===jobEpoch && pid===projectId.value)selectedJob.value=job;
  }catch(e:any){if(n===jobEpoch && pid===projectId.value)notify(e.message,true);}
}
function closeJob(){jobEpoch++;selectedJob.value=null;}
const traceableJob = computed(() => ['writing.workflow','writing.autopilot','export','simulate','collect','source.collect','legacy.import'].includes(selectedJob.value?.kind));
async function controlJob(id: string, command: string) { await action(async () => { await post('/jobs/' + id + '/' + command); await refresh(); if (selectedJob.value?.id === id) await showJob(id); }); }
async function deleteJob(job: any) {
  const active = ['QUEUED', 'RUNNING', 'WAITING_INPUT', 'CANCEL_REQUESTED'].includes(job.status);
  if (active) { notify('任务仍在进行或等待配置，请先取消后再删除', true); return; }
  if (!confirm('删除任务「' + label(job.kind) + '」？\n将同时删除它产出的文件（交付包、预览、图表等）、数据集与执行日志，已删除的文件无法恢复；成果中心里由它生成的交付包也会一并消失。')) return;
  await action(async () => {
    const result: any = await api('/jobs/' + encodeURIComponent(job.id) + '?project_id=' + encodeURIComponent(projectId.value), { method: 'DELETE' });
    if (selectedJob.value?.id === job.id) closeJob();
    notify('已删除任务，清理 ' + (result?.artifacts ?? 0) + ' 个文件记录、' + (result?.datasets ?? 0) + ' 个数据集');
    await refresh();
  });
}
async function startSim() { await action(async () => { await post('/simulation-jobs', { project_id: projectId.value, ...simulation.value }); notify('仿真任务已提交'); await refresh(); }); }
async function saveConfig() { await action(async () => { const payload: any = { ...config.value, ...Object.fromEntries(Object.entries(secrets.value).filter(([, v]) => v)) }; for (const key of Object.keys(payload)) if (key.endsWith('_configured')) delete payload[key]; config.value = await api('/settings', { method: 'PUT', body: JSON.stringify(payload) }); secrets.value = { api_key: '', search_api_key: '', kb_api_key: '', local_api_key: '' }; notify('配置已保存，密钥仅在服务端加密存储'); await refresh(); }); }
async function testModel() { await action(async () => { const r = await post('/settings/test-model'); notify(`连接成功 · ${r.model} · ${r.reply}`); }); }
function download(id: string) { if(!id){notify('文件尚未生成，请查看任务状态',true);return;} window.open('/api/v1/artifacts/' + id + '/download', '_blank'); }
let timer: ReturnType<typeof setTimeout>; let stopped=false;
async function poll(){if(stopped)return;try{await refresh(true);if(selectedJob.value)await showJob(selectedJob.value.id);}catch{}finally{if(!stopped)timer=setTimeout(poll,4000);}}
onMounted(async () => {
  window.addEventListener('hashchange',hashChanged);window.addEventListener('beforeunload',beforeUnload);
  try {
    projects.value = await api('/projects');
    if (stopped) return;
    if (!projects.value.some(p => p.id === projectId.value)) projectId.value = projects.value[0]?.id || 'prj_default';
    localStorage.setItem('tq-project', projectId.value);
    [config.value, scenes.value, engines.value] = await Promise.all([api('/settings'), api('/simulation/scenes'), api('/system/engines')]);
    if (stopped) return;
    await refresh();
    if (stopped) return;
    if (writing.value && kindManuscripts.value[0]) chooseMs(kindManuscripts.value[0].id);
    await applyLocationTarget(readHash(location.hash).params);
  }
  catch (e: any) { notify('后端连接失败：' + e.message, true); }
  try {sourceCatalog.value=await api('/source-catalog');} catch { /* custom sources remain available */ }
  if(!stopped)timer=setTimeout(poll,4000);
});
onUnmounted(()=>{stopped=true;refreshEpoch++;searchEpoch++;clearTimeout(timer);clearTimeout(toastTimer);window.removeEventListener('hashchange',hashChanged);window.removeEventListener('beforeunload',beforeUnload);});
</script>

<template>
  <div class="app-shell" :data-page="active">
    <a class="workbench-skip" href="#main-content" @click.prevent="focusMain">跳到工作区</a>
    <aside class="sidebar">
      <a class="brand" aria-label="天穹谋断首页" href="#overview" @click.prevent="go('overview')"><span class="brand-mark"><Telescope :size="24" /></span><span>天穹谋断<small>科研工作台</small></span></a>
      <div class="workspace-selector"><span class="workspace-avatar">研</span><div><small>当前项目</small><select :value="projectId" @change="selectProject" aria-label="当前项目"><option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option></select></div><button class="icon-btn light" title="新建项目" aria-label="新建项目" @click="openDialog('project')"><Plus :size="16" /></button></div>
      <nav aria-label="主导航"><template v-for="item in nav" :key="item.id"><div v-if="item.group" class="nav-group">{{ item.group }}</div><button :aria-label="item.text" :title="item.text" :aria-current="active===item.id ? 'page' : undefined" :class="['nav-item', { active: active === item.id }]" @click="go(item.id)"><component :is="item.icon" :size="18" /><span>{{ item.text }}</span><span v-if="item.id === 'jobs' && activeCount" class="nav-count">{{ activeCount }}</span></button></template></nav>
      <div class="sidebar-bottom"><div class="local-mode"><span class="status-dot"></span>本机工作空间<span>v0.9.9</span></div><div class="profile"><span class="user-avatar">研</span><div>科研工作者<small>本地单用户版</small></div><Settings2 :size="16" class="muted" @click="go('settings')" /></div></div>
    </aside>
    <div class="main-shell">
      <header class="topbar"><div class="breadcrumb"><span>工作空间</span><span>/</span><strong>{{ currentNav.text }}</strong></div><div class="top-actions"><select :value="projectId" @change="selectProject" class="mobile-project" aria-label="切换项目"><option v-for="p in projects" :key="p.id" :value="p.id">{{p.name}}</option></select><span class="today">{{ new Date().toLocaleDateString('zh-CN', { year:'numeric', month:'long', day:'numeric' }) }}</span><a class="button secondary small workbench-portal-link" href="#portal"><Globe2 :size="15" />情报门户</a><ThemePicker /><button class="icon-btn" title="刷新数据" aria-label="刷新数据" @click="refresh()"><RefreshCw :size="16" :class="{ spinning: loading }" /></button><div class="top-divider"></div><span class="small-avatar">研</span></div></header>
      <main id="main-content" :data-page="active" :aria-busy="loading">
        <div class="page-heading"><div><h1 tabindex="-1">{{ currentNav.text }}</h1><p>{{ moduleDescriptions[active] }}</p></div><div class="heading-actions"><button v-if="contextualFlow" class="button secondary" @click="openMonitor(contextualFlow)"><Workflow :size="16" />查看工作流</button><button v-if="active === 'overview'" class="button secondary" @click="openDialog('project')"><Plus :size="16" />新建项目</button><button v-if="active === 'sources'" class="button primary" @click="openDialog('source')"><Plus :size="16" />添加信源</button><template v-if="active === 'library'"><label class="button secondary"><Upload :size="16" />导入文件<input class="hidden" type="file" accept=".pdf,.docx,.txt,.md,.json,.csv,.html" @change="fileChanged"></label><button class="button primary" @click="openDialog('text')"><Plus :size="16" />添加资料</button></template><button v-if="writing" class="button primary" @click="openDialog('manuscript')"><Plus :size="16" />新建{{ label(active) }}</button></div></div>

        <template v-if="active === 'overview'">
          <section class="overview-command"><div><span class="overview-kicker"><Activity :size="15" />项目运行</span><h2>{{ currentProject?.name || '当前项目' }}</h2><p>{{ currentProject?.description || '从采集资料、撰写文书到仿真和成果交付。' }}</p><div class="button-row"><button class="button primary" @click="openMonitor()"><Workflow :size="16" />查看工作流</button><button class="button secondary" @click="go('artifacts')"><FolderOpen :size="16" />打开成果中心</button></div></div><button class="overview-active" @click="go('jobs')"><Activity :size="19" /><strong>{{ activeCount }}</strong><span>项任务待处理</span><ArrowRight :size="15" /></button></section>
          <section class="panel workbench-intel-path">
            <div class="panel-heading"><h3><Workflow :size="17" />从信源到研报</h3><a class="text-button" href="#portal">查看门户<ArrowUpRight :size="15" /></a></div>
            <div class="workbench-path-grid">
              <button v-for="step in [{ id:'sources', title:'采集信息', description:'管理信源，提交网页或订阅采集' }, { id:'library', title:'整理证据', description:'核对原文，摘录并绑定资料版本' }, { id:'intelligence', title:'开展研判', description:'把多源材料归纳为专题判断' }, { id:'proposal', title:'编制成果', description:'撰写项目书，选择成稿上架' }]" :key="step.id" class="tool-card" @click="go(step.id)">
                <strong>{{ step.title }}</strong><ArrowRight :size="16" /><span>{{ step.description }}</span>
              </button>
            </div>
          </section>
          <section class="stats-grid"><div v-for="s in [{k:'documents',name:'项目资料',icon:Library,note:'已入库的资料原文'},{k:'evidence',name:'证据片段',icon:Link,note:'绑定原文与版本'},{k:'manuscripts',name:'研究稿件',icon:FileText,note:'项目书、论文与专利'},{k:'datasets',name:'仿真数据集',icon:Layers3,note:'已登记的生成版本'}]" :key="s.k" class="stat-card"><div class="stat-top"><span>{{ s.name }}</span><component :is="s.icon" :size="18" /></div><strong>{{ overview.counts[s.k] || 0 }}<small>项</small></strong><p>{{ s.note }}</p></div></section>
          <section class="section-block"><div class="section-heading"><h3>常用模块</h3></div><div class="tools-grid"><button v-for="tool in [{id:'library',title:'资料检索与研判',text:'连接在线信源与知识资料，形成研究依据。',icon:Radar,color:'teal',tag:'COLLECT'},{id:'proposal',title:'科研成果写作',text:'项目书、论文、发明专利，共享研究材料。',icon:FileText,color:'blue',tag:'WRITE'},{id:'simulation',title:'多模态数据仿真',text:'选择场景和传感器，生成可追溯合成数据。',icon:Layers3,color:'orange',tag:'SIMULATE'}]" :key="tool.id" class="tool-card" @click="go(tool.id)"><div :class="['tool-icon',tool.color]"><component :is="tool.icon" :size="24" /></div><h4>{{ tool.title }}<ArrowUpRight :size="17" /></h4><p>{{ tool.text }}</p></button></div></section>
          <div class="dashboard-bottom"><section class="panel"><div class="panel-heading"><h3>最近任务<span class="count-badge">{{ overview.recent_jobs.length }}</span></h3><button class="text-button" @click="go('jobs')">全部任务<ArrowRight :size="14" /></button></div><div v-if="!overview.recent_jobs.length" class="empty compact"><Activity :size="28" /><strong>还没有运行任务</strong><p>采集、写作和仿真任务会在这里显示。</p></div><button v-for="j in overview.recent_jobs" :key="j.id" class="activity-row" @click="showJob(j.id)"><span class="activity-icon"><component :is="j.kind === 'simulate' ? Layers3 : j.kind === 'write' ? FileText : Radar" :size="17" /></span><div><strong>{{ label(j.kind) }}</strong><small>{{ j.phase }} · {{ date(j.created_at) }}</small></div><span :class="['tag',j.status]">{{ label(j.status) }}</span></button></section><section class="panel"><div class="panel-heading"><h3>连接状态</h3><button class="text-button" @click="go('settings')">配置<Settings2 :size="14" /></button></div><div v-for="p in overview.providers" :key="p.id" class="provider-row"><span class="provider-icon"><component :is="p.kind === 'model' ? Cpu : p.kind === 'knowledge_base' ? Database : Globe2" :size="17" /></span><div><strong>{{ p.label }}</strong><small>{{ p.id }}</small></div><span :class="['connection-status',p.status]"><i></i>{{ label(p.status) }}</span></div></section></div>
        </template>

        <template v-if="active === 'sources'">
          <div class="notice"><Radar :size="18" /><span>网页用于按需获取原文，RSS 用于收集订阅条目。目录来自本地爬虫（8700）与平台 650 条既有信源，可批量加入后采集。</span></div>
          <SourceWorkbench :project-id="projectId" @refresh="refresh()" />
          <p class="helper" style="margin:16px 0 0">已加入 {{ sources.length }} 个来源；下方按时间展示最近 24 个，完整列表与采集在页面上方目录中操作。</p>
          <div class="button-row" style="margin-bottom:18px"><button class="button secondary" :disabled="busy" @click="importLegacy"><Download :size="15" />导入已有情报摘要</button><span class="helper">从复制后的采集数据库读取，保留来源与摘要类型。</span></div><div class="sources-grid"><article v-for="s in sources.slice(0, 24)" :key="s.id" class="panel source-card"><div class="source-top"><span class="tool-icon teal"><Globe2 :size="24" /></span><span class="tag">{{ s.kind === 'rss' ? 'RSS 订阅' : '公开网页' }}</span></div><h3>{{ s.name }}</h3><p class="url">{{ s.url }}</p><div class="source-footer"><small>{{ date(s.created_at) }}</small><button class="button secondary small" :disabled="busy" @click="collectSource(s.id)"><Play :size="14" />采集一轮</button></div></article><button class="add-card" @click="openDialog('source')"><Plus :size="28" /><strong>添加你的第一个信息来源</strong><span>网站、机构资讯或 RSS 订阅</span></button></div>
        </template>

        <DataCenter v-if="active === 'data'" :key="projectId" :project-id="projectId" />

        <template v-if="active === 'intel-feed'">
          <IntelStream :project-id="projectId" @refresh="refresh()" @track="openMonitor('intel',$event)" />
        </template>

        <SpaceDomain v-if="active === 'space'" :key="projectId" :project-id="projectId" />

        <template v-if="active === 'library'">
          <section class="panel search-panel"><div class="search-box"><Search :size="20" /><input v-model="query" placeholder="输入研究主题、关键词或技术问题…" @keyup.enter="doSearch"><select v-model="searchMode"><option value="hybrid">联合检索</option><option value="local_only">仅平台资料</option><option value="web_only">仅在线检索</option><option value="kb_only">仅现有知识库</option></select><button class="button primary" :disabled="searching" @click="doSearch"><RefreshCw v-if="searching" class="spinning" :size="16" />{{ searching ? '检索中' : '检索资料' }}</button></div><div class="search-hints"><span><Database :size="13" />平台资料</span><span><Globe2 :size="13" />DeepSeek 在线检索</span><span><Library :size="13" />外部知识库</span><small>搜索摘要为线索，入库原文后可建立证据。</small></div></section>
          <section v-if="searchResult" class="panel search-results"><div class="panel-heading"><h3>检索结果<span class="count-badge">{{ searchResult.results.length }}</span></h3><button class="icon-btn" @click="searchResult=null"><X :size="16" /></button></div><div class="provider-chips"><span v-for="s in searchResult.provider_statuses" :key="s.provider_id" :class="['tag',s.status === 'success' ? 'SUCCEEDED' : 'WAITING_INPUT']" :title="s.message">{{ s.provider_id }} · {{ s.status === 'success' ? `${s.count} 条` : s.message }}</span></div><div v-for="(r,i) in searchResult.results" :key="i" class="result-row"><div><h4>{{ r.title }}</h4><p>{{ r.snippet }}</p><small>{{ r.provider_id }} <span v-if="r.url">· {{ r.url }}</span></small></div><button v-if="r.document_id" class="button secondary small" @click="openDoc(r.document_id)">查看原文</button><button v-else-if="r.url" class="button secondary small" :disabled="busy" @click="collectUrl(r.url,r.title)">采集入库</button><span v-else class="tag">外部片段 · 未缓存</span></div><div v-if="!searchResult.results.length" class="empty compact">本次没有匹配资料，可调整关键词或检索范围。</div></section>
          <div class="library-grid"><section class="panel"><div class="panel-heading"><h3>项目资料库<span class="count-badge">{{ documents.length }}</span></h3><input v-model="documentFilter" class="filter-input" placeholder="筛选标题"></div><div v-if="!documents.length" class="empty"><Library :size="38" /><strong>把研究材料放在一起</strong><p>导入本地文档、添加文本，或采集检索结果。</p><button class="button secondary" @click="openDialog('text')"><Plus :size="15" />添加文本资料</button></div><table v-else><thead><tr><th>资料名称</th><th>类型</th><th>正文</th><th>入库时间</th></tr></thead><tbody><tr v-for="d in filteredDocs" :key="d.id" class="clickable" @click="openDoc(d.id)"><td><div class="file-title"><FileText :size="17" /><strong>{{ d.title }}</strong></div></td><td><span class="tag">{{ d.kind }}</span></td><td>{{ d.char_count.toLocaleString() }} 字符</td><td>{{ date(d.created_at) }}</td></tr></tbody></table></section><section class="panel evidence-panel"><div class="panel-heading"><h3>证据片段<span class="count-badge">{{ evidence.length }}</span></h3></div><div v-if="!evidence.length" class="empty compact"><Link :size="28" /><p>打开资料原文，选择段落保存为证据。</p></div><article v-for="e in evidence" :key="e.id" class="evidence-card"><p>{{ e.quote }}</p><small>{{ e.title }}</small><span>{{ e.note }}</span></article></section></div>
        </template>

        <AutoPilot v-if="writing && currentMs && active!=='intelligence'" :key="(currentMs?.id || '') + ':' + autopilotEpoch" :manuscript="currentMs" :documents="documents" :experiments="experiments" :busy="busy" @refresh="refresh()" @track="openJobMonitor" />
        <ReportPublication v-if="currentMs && (active === 'proposal' || active === 'intelligence') && currentMs.kind === active"
          :key="currentMs.id" :project-id="projectId" :manuscript-id="currentMs.id" :revision="draftRevision" :dirty="dirty" />
        <WritingWorkflow v-if="writing && currentMs && active!=='intelligence'" :manuscript="currentMs" :documents="documents" :experiments="experiments" :busy="busy" @run="runWorkflow" />
        <VisualAuthoring v-if="writing && currentMs && active!=='intelligence'" :manuscript="currentMs" :artifacts="artifacts" :busy="busy" @generate="generateVisuals" @refresh="refresh()" />
        <template v-if="writing">
          <div class="writing-layout"><aside class="panel writing-list"><div class="panel-heading"><h3>{{ label(active) }}列表</h3></div><button v-for="m in kindManuscripts" :key="m.id" :class="['manuscript-item',{selected:msId===m.id}]" @click="chooseMs(m.id)"><FileText :size="18" /><div><strong>{{ m.title }}</strong><small>草稿 · v{{ m.revision }} · {{ date(m.updated_at) }}</small></div></button><div v-if="!kindManuscripts.length" class="empty compact"><FileText :size="30" /><p>新建一份{{ label(active) }}，或直接从空白一键生成到成稿。</p><input v-model="quickTitle" class="filter-input" style="max-width:100%;width:100%" maxlength="200" :placeholder="`${currentProject?.name || '研究'} · ${label(active)}`"><button class="button primary small" :disabled="busy" @click="startFromScratch"><Zap :size="14" />从空白一键生成</button><small>自动选材、分阶段写作、去元信息、质检并导出成稿；缺项以询问卡补齐，成稿打包交付，核实项在任务记录中查看。</small></div><div class="writing-list-bottom"><span class="eyebrow">EVIDENCE FIRST</span><p>原文与证据保留在平台中。计划指标、仿真结果和实测结果分别记录。</p></div></aside><section v-if="currentMs" class="panel editor-panel"><div class="editor-heading"><div><h3>{{ currentMs.title }}</h3><small>v{{ draftRevision }} · {{ dirty ? '有未保存修改' : '已保存' }} · 辅助写作草稿</small></div><div class="button-row"><button class="icon-btn" title="版本历史" @click="showVersions"><Clock3 :size="16" /></button><button class="button secondary small" :disabled="busy || !dirty" @click="action(async()=>{await saveDraft();notify(dirty?'已保存提交时版本；新输入仍未保存':'草稿已保存')})"><Save :size="14" />保存</button></div></div><div class="editor-tabs"><button :class="{selected:!preview}" @click="preview=false">编辑正文</button><button :class="{selected:preview}" @click="preview=true">阅读预览</button><span>{{ draft.length.toLocaleString() }} 字符</span></div><div v-if="preview" class="markdown-preview" v-html="previewHtml"></div><textarea v-else v-model="draft" class="markdown-editor" spellcheck="false" placeholder="在这里开始写作…" @input="markDirty"></textarea><div class="editor-footer"><span><AlertCircle :size="14" />生成内容需要核验与人工审阅</span><div class="button-row"><button class="text-button" @click="go('artifacts')">成果中心<ArrowRight :size="14" /></button><button class="button secondary small" :disabled="busy" @click="exportDraft('docx')"><Package :size="14" />生成交付包</button></div></div></section><section v-else class="panel empty writing-empty"><component :is="currentNav.icon" :size="48" /><strong>每份成果，都从一个研究问题开始</strong><p>新建{{ label(active) }}，关联证据，使用主脑辅助组织草稿。</p><button class="button primary" @click="openDialog('manuscript')"><Plus :size="16" />新建{{ label(active) }}</button></section><aside v-if="currentMs" class="panel assistant-panel"><div class="panel-heading"><h3><Zap :size="17" />主脑助手</h3><span class="tag">{{ config?.llm_mode === 'local' ? '本地 V4' : '提供商 API' }}</span></div><div class="assistant-body"><label>本次写作要求</label><textarea v-model="instruction" rows="5" placeholder="例如：根据选定资料，完善研究背景与技术方案。"></textarea><div class="field-heading"><label>选择研究证据</label><span>{{ selectedEvidence.length }} 条</span></div><div class="evidence-options"><label v-for="e in evidence" :key="e.id" class="checkbox-option"><input v-model="selectedEvidence" type="checkbox" :value="e.id" @change="markDirty"><span><strong>{{ e.title }}</strong><small>{{ e.quote.slice(0,90) }}</small></span></label><p v-if="!evidence.length" class="helper">暂无证据，请先在资料库中摘录原文。</p></div><button class="button primary full" :disabled="busy" @click="generate"><Zap :size="16" />辅助生成草稿</button><p class="helper">此入口用于单次草稿改写。完整写作请使用上方分阶段流程；主脑未配置时等待配置。</p><template v-if="active==='paper'"><div class="field-heading"><label>实验材料</label><button class="text-button" @click="openDialog('experiment')">登记</button></div><div v-for="e in experiments" :key="e.id" class="experiment-mini"><FlaskConical :size="14" />{{ e.name }}</div><p class="helper">{{ experiments.length }} 项人工登记记录，需核验后使用。</p></template></div></aside></div>
        </template>

        <RunMonitor v-if="active==='runs'" :project-id="projectId" :kind="runKind" :focus-id="runFocus" @task="showJob" @open="go" @document="openRunDocument" />
        <template v-if="active === 'simulation'">
          <div class="button-row studio-switch"><button :class="['button',simulationMode==='studio'?'primary':'secondary']" @click="simulationMode='studio'">完整仿真工作台</button><button :class="['button',simulationMode==='quick'?'primary':'secondary']" @click="simulationMode='quick'">快捷预设</button><a class="button secondary" :href="`/native-sim/${projectId}/index.html`" target="_blank" rel="noopener">独立窗口打开</a></div>
          <section v-if="simulationMode==='studio'" class="panel studio-container"><div class="notice"><Layers3 :size="18"/><span>原版工作台：场景、目标、干扰、视角、采集、输出全套选项；任务、数据集与成果统一登记到当前项目。输出位置由平台管理；单任务最长 2 小时、输出上限 2 GB，大批量请分批运行。</span></div><iframe :key="projectId" :src="`/native-sim/${projectId}/index.html`" title="完整多模态仿真工作台" class="native-studio" /></section>
          <div v-if="simulationMode==='quick'" class="simulation-layout"><section class="panel simulation-config"><div class="panel-heading"><h3><Layers3 :size="18" />生成配置</h3><span class="tag SUCCEEDED">simkit</span></div><div class="form-body"><label>数据集名称<input v-model="simulation.name" placeholder="留空时使用场景名称"></label><label>场景配方<select v-model="simulation.scene"><option v-for="s in scenes" :key="s.id" :value="s.id">{{ s.id }}</option></select></label><div class="field-heading"><label>生成模态</label><small>可多选</small></div><div class="modality-grid"><label v-for="m in [{id:'optical',name:'RGB 可见光'},{id:'ir',name:'IR 红外'},{id:'radar',name:'雷达 RD'},{id:'sar',name:'SAR 成像'},{id:'lidar',name:'LiDAR 点云'}]" :key="m.id" :class="['modality',{selected:simulation.modalities.includes(m.id)}]"><input v-model="simulation.modalities" type="checkbox" :value="m.id" :disabled="!availableModalities.includes(m.id)">{{ m.name }}</label></div><div class="form-row"><label>运行模式<select v-model="simulation.mode"><option value="preview">小样本预览</option><option value="batch">批量生成</option></select></label><label>帧数<input v-model.number="simulation.frames" type="number" min="1" :max="simulation.mode==='preview'?16:1000"></label></div><label>随机种子<input v-model.number="simulation.seed" type="number" min="0"></label><div class="notice subtle"><CircleHelp :size="17" /><span>建议先用 2–8 帧预览。模态依赖由仿真预检确认，RGB 需要 Blender。</span></div><button class="button primary full" :disabled="busy || !simulation.modalities.length" @click="startSim"><Play :size="16" />{{ simulation.mode === 'preview' ? '生成预览' : '提交批量任务' }}</button></div></section><div><section class="panel sim-intro"><div class="sim-pattern"><Layers3 :size="38" /></div><div><span class="eyebrow">MULTIMODAL SIMULATION</span><h2>一个三维世界，多种传感器观察。</h2><p>生成图像、张量与点云，保留场景配置、随机种子和文件清单。所有输出均标明为合成数据。</p><div class="sim-badges"><span>RGB</span><span>MWIR / LWIR</span><span>RADAR</span><span>SAR</span><span>LiDAR</span></div></div></section><div class="section-heading"><h3>项目数据集<span>{{ datasets.length }} 个生成版本</span></h3><button class="text-button" @click="go('jobs')">查看任务<ArrowRight :size="14" /></button></div><div v-if="!datasets.length" class="panel empty"><Layers3 :size="38" /><strong>等待第一个数据集</strong><p>选择左侧场景与模态，运行一次小样本预览。</p></div><article v-for="d in datasets" :key="d.id" class="panel dataset-card"><div class="panel-heading"><div><h3>{{ d.name }}</h3><small>{{ d.metadata.frames }} 帧 · {{ d.metadata.file_count }} 文件 · {{ size(d.metadata.bytes) }}</small></div><span :class="['tag',d.status==='QUALITY_FAILED'?'FAILED':d.status==='PREVIEWED'?'WAITING_INPUT':'SUCCEEDED']">{{ label(d.status) }}</span></div><div class="dataset-previews"><img v-for="a in artifacts.filter(x=>x.kind==='preview' && x.metadata.dataset_id===d.id).slice(0,4)" :key="a.id" :src="`/api/v1/artifacts/${a.id}/download?inline=true`" alt="合成数据预览" loading="lazy"></div><div class="dataset-bottom"><div><span class="tag" v-for="m in d.metadata.modalities" :key="m">{{ m }}</span><small>合成数据 · 尚未划分独立测试集</small></div><button class="button secondary small" @click="download(artifacts.find(x=>x.kind==='dataset_bundle' && x.metadata.dataset_id===d.id)?.id)"><Download :size="14" />下载数据包</button></div></article></div></div>
        </template>

        <template v-if="active === 'jobs'">
          <section class="panel"><div class="panel-heading"><h3>全部任务<span class="count-badge">{{ jobList.length }}</span></h3><span class="helper">每 4 秒更新 · 状态持久化保存</span></div><table v-if="jobList.length"><thead><tr><th>任务</th><th>状态</th><th>执行阶段</th><th>创建时间</th><th>操作</th></tr></thead><tbody><tr v-for="j in jobList" :key="j.id"><td><button class="table-link" @click="showJob(j.id)"><span class="file-title"><Activity :size="16" /><strong>{{ label(j.kind) }}</strong></span><small>{{ j.id }}</small></button></td><td><span :class="['tag',j.status]">{{ label(j.status) }}</span></td><td><div>{{ j.phase }}</div><small class="error-text" v-if="j.error">{{ j.error }}</small></td><td>{{ date(j.created_at) }}</td><td><div class="button-row"><button class="text-button" @click="showJob(j.id)">日志</button><button v-if="['FAILED','WAITING_INPUT','CANCELED'].includes(j.status)" class="text-button" :disabled="busy" @click="controlJob(j.id,'retry')">{{ j.status==='WAITING_INPUT'?'恢复':'重试' }}</button><button v-if="['QUEUED','RUNNING','WAITING_INPUT'].includes(j.status)" class="text-button danger" :disabled="busy" @click="controlJob(j.id,'cancel')">取消</button><button v-else class="text-button danger" :disabled="busy" @click="deleteJob(j)">删除</button></div></td></tr></tbody></table><div v-else class="empty"><ListTodo :size="38" /><strong>当前没有任务</strong><p>发起采集、辅助写作或仿真后，在这里查看过程。</p></div></section>
        </template>

        <template v-if="active === 'artifacts'">
          <AssetsHub :project-id="projectId" :jobs="jobList" :initial-view="assetsView" @job="showJob" @create="go" @changed="refresh()" />
        </template>

        <template v-if="active === 'settings' && config">
          <div class="settings-layout"><div><section class="panel"><div class="panel-heading"><h3><Cpu :size="18" />主脑模型</h3><span class="tag">双模式</span></div><div class="form-body"><div class="mode-switch"><button :class="{selected:config.llm_mode==='local'}" @click="config.llm_mode='local'"><Cpu :size="20" /><strong>本地 DeepSeek V4</strong><small>兼容 Chat Completions 的本地服务</small></button><button :class="{selected:config.llm_mode==='provider'}" @click="config.llm_mode='provider'"><Globe2 :size="20" /><strong>模型提供商 API</strong><small>配置提供商地址、模型与密钥</small></button></div><template v-if="config.llm_mode==='local'"><div class="notice subtle"><CircleHelp :size="17" /><span>当前尚未部署，地址与模型名保留为空。部署完成后填写即可连接。</span></div><label>本地服务 Base URL<input v-model="config.local_model_base_url" placeholder="部署后填写兼容服务的 Base URL"></label><label>本地模型名称<input v-model="config.local_model_name" placeholder="部署后填写实际模型 ID"></label><label>本地鉴权密钥（可选）<input v-model="secrets.local_api_key" type="password" :placeholder="config.local_api_key_configured?'已保存，留空保持不变':'本地服务如有鉴权则填写'" autocomplete="new-password"></label></template><template v-else><label>提供商 Base URL<input v-model="config.model_base_url" placeholder="https://api.deepseek.com 或其他兼容接口"></label><label>模型名称<input v-model="config.model" placeholder="提供商实际模型 ID"></label><label>API Key<input v-model="secrets.api_key" type="password" :placeholder="config.api_key_configured?'已保存，留空保持不变':'填写模型提供商密钥'" autocomplete="new-password"></label></template><div class="button-row"><button class="button primary" :disabled="busy" @click="saveConfig"><Save :size="15" />保存配置</button><button class="button secondary" :disabled="busy" @click="testModel"><Zap :size="15" />测试已保存连接</button></div><p class="helper">支持 OpenAI 兼容 Chat Completions 协议。测试会向已保存模型发送一次简短请求，提供商可能计费。</p></div></section><section class="panel settings-section"><div class="panel-heading"><h3><Globe2 :size="18" />DeepSeek 官方在线检索</h3><span :class="['tag',config.search_api_key_configured?'SUCCEEDED':'WAITING_INPUT']">{{ config.search_api_key_configured?'已配置':'待配置' }}</span></div><div class="form-body"><p class="helper">与主脑独立。使用官方 Search / Fetch API；本地主脑也可按需使用在线检索。</p><label>检索 API Key<input v-model="secrets.search_api_key" type="password" :placeholder="config.search_api_key_configured?'已保存，留空保持不变':'填写 DeepSeek 官方检索密钥'" autocomplete="new-password"></label><button class="button secondary" :disabled="busy" @click="saveConfig">保存检索配置</button></div></section></div><div><section class="panel"><div class="panel-heading"><h3><Database :size="18" />现有知识库接口</h3><span class="tag">预留</span></div><div class="form-body"><label class="checkbox-option"><input v-model="config.kb.enabled" type="checkbox"><span>启用知识库 HTTP 检索接口</span></label><label>服务 Base URL<input v-model="config.kb.base_url" placeholder="接口待提供，当前留空"></label><label>检索路径<input v-model="config.kb.search_path" placeholder="接口待提供"></label><label>鉴权 Bearer Key（可选）<input v-model="secrets.kb_api_key" type="password" :placeholder="config.kb_api_key_configured?'已保存':'留空时不发送鉴权头'" autocomplete="new-password"></label><details><summary>请求 / 响应字段映射</summary><div class="form-row"><label>查询字段<input v-model="config.kb.query_field"></label><label>结果数组路径<input v-model="config.kb.results_field"></label></div><div class="form-row"><label>正文片段字段<input v-model="config.kb.text_field"></label><label>标题字段<input v-model="config.kb.title_field"></label></div><div class="form-row"><label>文档 ID 字段<input v-model="config.kb.id_field"></label><label>版本字段<input v-model="config.kb.version_field"></label></div><label>定位字段<input v-model="config.kb.locator_field"></label></details><p class="helper">首版预留 POST 检索适配。返回原文、版本、权限和片段的复杂协议，需要获得接口文档后联调。知识库结果默认不送外部模型，也不自动缓存。</p><button class="button secondary" :disabled="busy" @click="saveConfig">保存接口配置</button></div></section><section class="panel settings-section"><div class="panel-heading"><h3>已复制的引擎</h3></div><div class="engine-row" v-for="e in engines" :key="e.id"><span>{{ e.id }}</span><span :class="['connection-status',e.available?'ready':'not_configured']"><i></i>{{ e.available?'已复制':'缺失' }}</span></div></section></div></div>
        </template>
        <footer class="page-footer"><span>天穹谋断 · 科研情报与成果生产平台</span><span>资料有来源，研究可追溯。</span></footer>
      </main>
    </div>

    <Transition name="toast"><div v-if="toast" role="status" aria-live="polite" :class="['toast',{error:toast.error}]"><AlertCircle v-if="toast.error" :size="19" /><CheckCircle2 v-else :size="19" /><span>{{ toast.text }}</span><button class="icon-btn" @click="toast=null"><X :size="15" /></button></div></Transition>
    <div v-if="dialog" class="modal-backdrop" @click.self="dialog=''"><section :class="['modal',{wide:dialog==='versions'}]"><div class="panel-heading"><h3>{{ ({project:'新建科研项目',source:'添加信息来源',text:'添加文本资料',manuscript:'新建'+label(active),experiment:'登记实验材料',versions:'稿件版本历史'} as Record<string,string>)[dialog] }}</h3><button class="icon-btn" @click="dialog=''"><X :size="20" /></button></div><div class="form-body" v-if="dialog==='versions'"><article v-for="v in versions" :key="v.id" class="version-item"><strong>版本 {{ v.revision }}</strong><small>{{ date(v.created_at) }}</small><details><summary>查看正文</summary><pre>{{ v.content }}</pre></details></article></div><form v-else class="form-body" @submit.prevent="submitDialog"><template v-if="dialog==='project'"><label>项目名称<input v-model="form.name" required autofocus></label><label>研究目标与描述<textarea v-model="form.description" rows="4"></textarea></label></template><template v-if="dialog==='source'"><label>从已有信源清单选择<select @change="chooseCatalog"><option value="">手动添加，或选择已有信源（{{ sourceCatalog.length }} 个）</option><option v-for="s in sourceCatalog" :key="s.id" :value="s.id">{{ s.section }} · {{ s.name }}</option></select></label><label>信源名称<input v-model="form.name" required></label><label>类型<select v-model="form.kind"><option value="rss">RSS 订阅</option><option value="webpage">公开网页</option></select></label><label>公开 URL<input v-model="form.url" type="url" required></label></template><template v-if="dialog==='text'"><label>资料标题<input v-model="form.title" required></label><label>资料原文<textarea v-model="form.content" rows="12" required></textarea></label></template><template v-if="dialog==='manuscript'"><label>研究题目<input v-model="form.title" required></label><p class="helper">先建立章节框架，之后可以手动编辑，或关联证据由主脑辅助生成。</p></template><template v-if="dialog==='experiment'"><label>实验名称<input v-model="form.name" required></label><label>数据集版本<select v-model="form.dataset_id"><option value="">外部数据集 / 未关联</option><option v-for="d in datasets" :value="d.id">{{ d.name }} · {{ d.id }}</option></select></label><label>代码版本<input v-model="form.code_version"></label><label>实测指标 JSON<textarea v-model="form.metrics" rows="4" required></textarea></label><label>测量条件与说明<textarea v-model="form.notes" rows="3"></textarea></label><p class="helper">仅登记实际完成的实验，数据以人工提供为准。</p></template><div class="modal-actions"><button type="button" class="button secondary" @click="dialog=''">取消</button><button type="submit" class="button primary" :disabled="busy">{{ busy?'正在保存…':'保存' }}</button></div></form></section></div>
    <div v-if="selectedDoc" class="drawer-backdrop" @click.self="selectedDoc=null"><section class="drawer document-drawer"><div class="panel-heading"><div><h3>{{ selectedDoc.title }}</h3><small>{{ selectedDoc.url || '本地导入资料' }}</small></div><button class="icon-btn" @click="selectedDoc=null"><X :size="20" /></button></div><div class="document-toolbar"><select v-model="selectedVersion"><option v-for="(v,i) in selectedDoc.versions" :key="v.id" :value="v.id">版本 {{ selectedDoc.versions.length-i }} · {{ date(v.created_at) }}</option></select><span class="tag">{{ docVersion?.content?.length }} 字符</span></div><pre class="document-content" @mouseup="captureQuote">{{ docVersion?.content }}</pre><div class="evidence-creator"><label>证据摘录<span>在上方选择原文，或粘贴完全一致的段落</span></label><textarea v-model="quote" rows="3" placeholder="摘录必须能定位到当前原文版本"></textarea><input v-model="quoteNote" placeholder="证据说明（可选）"><button class="button primary" :disabled="busy || !quote.trim()" @click="addEvidence"><Link :size="15" />保存证据</button></div></section></div>
    <div v-if="selectedJob" class="drawer-backdrop" @click.self="closeJob"><section class="drawer"><div class="panel-heading"><div><h3>{{ label(selectedJob.kind) }} · 任务详情</h3><small>{{ selectedJob.id }}</small></div><button class="icon-btn" aria-label="关闭任务详情" @click="closeJob"><X :size="20" /></button></div><div class="job-details"><span :class="['tag',selectedJob.status]">{{ label(selectedJob.status) }}</span><p>{{ selectedJob.phase }}</p><p v-if="selectedJob.error" class="notice error-text">{{ selectedJob.error }}</p><div class="job-meta"><span>执行次数 {{ selectedJob.attempt }}</span><span>{{ date(selectedJob.updated_at) }}</span></div><div class="button-row"><button v-if="['FAILED','CANCELED','WAITING_INPUT'].includes(selectedJob.status)" class="button secondary small" :disabled="busy" @click="controlJob(selectedJob.id,'retry')"><RefreshCw :size="14" />恢复 / 重试</button><button v-if="traceableJob" class="button secondary small" @click="openJobMonitor(selectedJob.id)"><Workflow :size="14" />查看工作流</button><button class="text-button" @click="go('artifacts');closeJob()">前往成果中心<ArrowRight :size="14" /></button></div><details v-if="jobReviewFiles.length" class="job-review-files"><summary>核实与质检记录</summary><p class="helper">这些是内部审阅记录，不随交付包下载。</p><a v-for="a in jobReviewFiles" :key="a.id" class="button secondary small" :href="'/api/v1/artifacts/'+a.id+'/download'" style="margin:0 8px 8px 0"><FileText :size="14" />{{ a.kind==='checklist' || a.name==='核实清单.md' ? '核实清单' : '质检报告' }}</a></details><h4>执行日志</h4><div class="log-view"><div v-for="l in [...selectedJob.logs].reverse()" :key="l.seq"><span>{{ date(l.created_at) }}</span><pre>{{ l.message }}</pre></div><span v-if="!selectedJob.logs.length">等待执行日志…</span></div><details v-if="Object.keys(selectedJob.result).length"><summary>结构化结果</summary><pre class="json-view">{{ JSON.stringify(selectedJob.result,null,2) }}</pre></details></div></section></div>
  </div>
</template>
