import {mount,flushPromises} from '@vue/test-utils';
import {beforeEach,afterEach,expect,it,vi} from 'vitest';
import WritingWorkflow from './WritingWorkflow.vue';
import Portfolio from './Portfolio.vue';
import {api,post} from './api';
vi.mock('./api',async()=>({...await vi.importActual<typeof import('./api')>('./api'),api:vi.fn(),post:vi.fn()}));
let wrapper:any;
const definition={proposal:{templates:['A 建议书','B 正式申报'],stages:[{id:'intake',title:'材料核对'},{id:'assemble',title:'合并正文'}]}};
const manuscript={id:'ms_one',kind:'proposal',revision:1};
beforeEach(()=>{localStorage.clear();vi.useFakeTimers({toFake:['setTimeout','clearTimeout']});vi.mocked(api).mockImplementation(async p=>p==='/writing-workflows'?definition:[]);});
afterEach(()=>{wrapper?.unmount();vi.clearAllMocks();vi.useRealTimers();});
it('submits explicitly selected stage and materials',async()=>{
 wrapper=mount(WritingWorkflow,{props:{manuscript,documents:[{id:'doc_one',title:'指南原文'}],experiments:[],busy:false}});await flushPromises();
 await wrapper.get('input[type="checkbox"]').setValue(true);await wrapper.get('[aria-label="写作阶段"]').setValue('intake');
 await wrapper.findAll('button').find((x:any)=>x.text()==='运行选定阶段').trigger('click');
 const payload=wrapper.emitted('run')[0][0];expect(payload.stage).toBe('intake');expect(payload.document_ids).toEqual(['doc_one']);
});
it('does not show late stage history after manuscript switch',async()=>{
 let resolve:any;
 vi.mocked(api).mockImplementation(async p=>p==='/writing-workflows'?definition:p.includes('ms_one/workflow')?await new Promise(r=>{resolve=r;}):[]);
 wrapper=mount(WritingWorkflow,{props:{manuscript,documents:[],experiments:[],busy:false}});await flushPromises();
 await wrapper.setProps({manuscript:{id:'ms_two',kind:'proposal',revision:1}});await flushPromises();
 resolve([{stage:'intake',content:'旧稿件材料不应显示',metadata:{title:'旧稿件材料不应显示'}}]);await flushPromises();
 expect(wrapper.text()).not.toContain('旧稿件材料不应显示');
});
it('copies selected existing source as a new project draft',async()=>{
 const file={id:'f_one',name:'正文.md',relative:'正文.md',ext:'.md',size:20,sha256:'abc'};
 vi.mocked(api).mockImplementation(async p=>p==='/portfolio'?{items:[{id:'pf_one',kind:'proposal',title:'已有成果',files:[file],covers:[],main_file:'f_one',file_count:1,bytes:20}],links:[]}:p.includes('/text/')?{content:'<script>不得执行</script>'}:[]);
 vi.mocked(post).mockResolvedValue({id:'job_one'});
 wrapper=mount(Portfolio,{props:{projectId:'prj_target'}});await flushPromises();
 await wrapper.get('.portfolio-card').trigger('click');await flushPromises();
 expect(wrapper.get('.portfolio-text').text()).toContain('<script>');expect(wrapper.find('script').exists()).toBe(false);
 await wrapper.findAll('button').find((x:any)=>x.text()==='复制为当前项目底稿').trigger('click');await flushPromises();
 expect(post).toHaveBeenCalledWith('/portfolio/pf_one/use',{project_id:'prj_target',file_id:'f_one',as_manuscript:true});
 expect(wrapper.text()).toContain('底稿复制');
});
