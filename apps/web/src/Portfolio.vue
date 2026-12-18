<script setup lang="ts">
import {ref,computed,onMounted,watch} from 'vue';
import {api,post,size} from './api';
import {FolderOpen,Download,ArrowUpRight,Search,X,FileText} from 'lucide-vue-next';
const props=defineProps<{projectId:string; packaged?:boolean; scope?:{query:string;category:string}}>();
const emit=defineEmits<{changed:[]}>();
const data=ref<any>({items:[],links:[]}),kind=ref('all'),query=ref(''),selected=ref<any>(null),fileId=ref(''),text=ref(''),error=ref(''),notice=ref(''),busy=ref(false),fileQuery=ref('');let epoch=0;
const kinds=[{id:'all',name:'全部成果'},{id:'dataset',name:'仿真数据集'},{id:'proposal',name:'项目书'},{id:'paper',name:'论文'},{id:'patent',name:'发明专利'}];
const items=computed(()=>{
  const category=props.scope?.category ?? kind.value;
  const term=(props.scope?.query ?? query.value).trim().toLowerCase();
  return data.value.items.filter((x:any)=>(category==='all'||x.kind===category)&&x.title.toLowerCase().includes(term));
});
const packageUrl=(id:string)=>'/api/v1/portfolio/'+encodeURIComponent(id)+'/package';
const file=computed(()=>selected.value?.files.find((x:any)=>x.id===fileId.value));
const files=computed(()=>selected.value?.files.filter((x:any)=>x.relative.toLowerCase().includes(fileQuery.value.toLowerCase()))||[]);
function url(item:any,id:string,inline=false){return `/api/v1/portfolio/${item.id}/files/${id}${inline?'?inline=true':''}`;}
function open(item:any){selected.value=item;fileQuery.value='';fileId.value=item.main_file;}
watch(fileId,async()=>{const n=++epoch;text.value='';error.value='';const f=file.value,item=selected.value;if(!f||!['.md','.txt','.tex','.json','.yaml','.csv'].includes(f.ext))return;try{const result=await api(`/portfolio/${item.id}/text/${f.id}`);if(n===epoch)text.value=result.content;}catch(e:any){if(n===epoch)error.value=e.message;}});
watch(()=>props.projectId,()=>{notice.value='';});
async function use(asManuscript=false){busy.value=true;notice.value='';try{const job=await post(`/portfolio/${selected.value.id}/use`,{project_id:props.projectId,file_id:fileId.value,as_manuscript:asManuscript});notice.value=`已提交${asManuscript?'底稿复制':'资料导入'}任务 ${job.id}，完成后在当前项目查看。`;emit('changed');}catch(e:any){notice.value=e.message;}finally{busy.value=false;}}
async function reproduce(){busy.value=true;try{const job=await post(`/portfolio/${selected.value.id}/reproduce`,{project_id:props.projectId,file_id:fileId.value,frames:1});notice.value=`已按原配置提交 1 帧复现任务 ${job.id}，资产已指向平台副本。`;emit('changed');}catch(e:any){notice.value=e.message;}finally{busy.value=false;}}
onMounted(async()=>{
  try{
    const result=await api(props.packaged ? '/portfolio/deliverables' : '/portfolio');
    data.value={items:Array.isArray(result?.items)?result.items:[],links:Array.isArray(result?.links)?result.links:[]};
  }catch(e:any){error.value=e.message;}
});
</script>
<template>
  <section class="portfolio">
    <div class="notice"><FolderOpen :size="18"/><span>从历史副本领取交付包，也可打开档案，把成稿复用到当前项目。</span></div>
    <div v-if="!scope" class="portfolio-toolbar"><div class="button-row"><button v-for="k in kinds" :key="k.id" :class="['button',kind===k.id?'primary':'secondary','small']" @click="kind=k.id">{{k.name}} <span>{{ k.id==='all'?data.items.length:data.items.filter((x:any)=>x.kind===k.id).length }}</span></button></div><label class="portfolio-search"><Search :size="16"/><input v-model="query" aria-label="搜索已有成果" placeholder="搜索成果名称"></label></div>
    <div v-if="!scope || (scope.category==='all' && !scope.query.trim())" class="portfolio-links"><a v-for="link in data.links" :key="link.url" :href="link.url" target="_blank" rel="noopener noreferrer" class="panel"><span class="eyebrow">ONLINE DEMO</span><strong>{{link.title}} <ArrowUpRight :size="16"/></strong><small>{{link.description}}</small></a></div>
    <p v-if="error" class="notice error-text">{{error}}</p>
    <div class="portfolio-grid"><article v-for="item in items" :key="item.id" class="panel archive-card"><button class="portfolio-card" @click="open(item)"><div class="portfolio-cover"><img v-if="item.covers.length" :src="url(item,item.covers[0],true)" :alt="item.title+' 成果图'" loading="lazy"><FileText v-else :size="42"/></div><div class="portfolio-card-body"><span class="tag">{{kinds.find(x=>x.id===item.kind)?.name}}</span><h3>{{item.title}}</h3><p>{{item.file_count}} 个文件 · {{size(item.bytes)}}</p><small>{{item.status}}</small><span class="portfolio-open">查看档案 <ArrowUpRight :size="14"/></span></div></button><a v-if="packaged" class="button secondary small archive-download" :href="packageUrl(item.id)"><Download :size="14"/>下载交付包</a></article></div>
    <p v-if="!items.length" class="empty">暂无匹配成果</p>
    <div v-if="selected" class="portfolio-backdrop" @click.self="selected=null"><section class="portfolio-dialog"><div class="panel-heading"><div><h3>{{selected.title}}</h3><small>{{selected.file_count}} 个副本文件 · {{size(selected.bytes)}}</small></div><button class="icon-btn" aria-label="关闭成果预览" @click="selected=null"><X :size="20"/></button></div><div class="portfolio-detail"><aside><input v-model="fileQuery" aria-label="查找附件" placeholder="查找附件、正文、图表"><button v-for="f in files" :key="f.id" :class="['portfolio-file',{selected:f.id===fileId}]" @click="fileId=f.id"><strong>{{f.relative}}</strong><small>{{size(f.size)}}</small></button></aside><div class="portfolio-preview"><template v-if="file"><div class="portfolio-file-actions"><strong>{{file.name}}</strong><a class="button secondary small" :href="packaged ? packageUrl(selected.id) : url(selected,file.id)" download><Download :size="14"/>{{ packaged ? '下载交付包' : '下载' }}</a></div><iframe v-if="file.ext==='.pdf'" :src="url(selected,file.id,true)" title="已有成果 PDF 预览"></iframe><img v-else-if="['.png','.jpg','.jpeg','.webp'].includes(file.ext)" :src="url(selected,file.id,true)" :alt="file.name"><pre v-else-if="text" class="portfolio-text">{{text}}</pre><div v-else class="empty"><FileText :size="36"/><p>此文件可下载后用本地应用查看。</p><p>{{error}}</p></div><div v-if="['.pdf','.docx','.md','.txt','.tex','.json','.csv'].includes(file.ext)" class="portfolio-use"><button class="button secondary" :disabled="busy" @click="use(false)">选作当前项目资料</button><button v-if="selected.kind!=='dataset'" class="button primary" :disabled="busy" @click="use(true)">复制为当前项目底稿</button><small>仅复制当前选中文件。Word/PDF 提取文字，不迁移原版式；保留原文件下载。</small></div><div v-if="selected.kind==='dataset' && file.relative.startsWith('scenes/') && file.ext==='.json'" class="portfolio-use"><button class="button primary" :disabled="busy" @click="reproduce">按原配置生成 1 帧预览</button><small>保留原场景参数；资产路径自动映射至平台副本，输出到当前项目。</small></div><p role="status">{{notice}}</p></template></div></div><details class="portfolio-provenance"><summary>来源与完整性</summary><p>{{selected.source}}</p><p>复制于 {{selected.copied_at}} · 每个文件已校验 SHA-256</p><pre v-if="file">{{file.sha256}}</pre></details></section></div>
  </section>
</template>

<style scoped>
.archive-card { min-width: 0; overflow: hidden; }
.archive-card .portfolio-card { width: 100%; border: 0; background: transparent; text-align: left; }
.archive-download { margin: 0 var(--s4) var(--s4); }
</style>
