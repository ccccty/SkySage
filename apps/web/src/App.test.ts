import { mount,flushPromises } from '@vue/test-utils';
import { beforeEach,afterEach,describe,it,expect,vi } from 'vitest';
import App from './App.vue';
import { api,post } from './api';

vi.mock('./api',async()=>{const actual=await vi.importActual<typeof import('./api')>('./api');return {...actual,api:vi.fn(),post:vi.fn()};});
let wrapper:ReturnType<typeof mount>;
let m:any;
let saveResolve:(value:any)=>void;
let searchResolve:(value:any)=>void;
beforeEach(()=>{
  vi.useFakeTimers({toFake:['setTimeout','clearTimeout','setInterval','clearInterval']});
  localStorage.clear();location.hash='#proposal';
  vi.spyOn(window,'confirm').mockReturnValue(false);
  m={id:'ms_test',project_id:'prj_default',kind:'proposal',title:'测试稿件',content:'# 原始稿件',revision:1,metadata:{evidence_ids:[]},updated_at:'2026-11-18T00:00:00Z'};
  vi.mocked(api).mockImplementation(async(path,options)=>{
    if(options?.method==='PATCH')return await new Promise(resolve=>{saveResolve=resolve;});
    if(path==='/projects')return [{id:'prj_default',name:'原项目'},{id:'prj_two',name:'另一项目'}];
    if(path.startsWith('/overview'))return {counts:{},providers:[],recent_jobs:[],recent_documents:[]};
    if(path.startsWith('/manuscripts?'))return path.includes('prj_two')?[]:[structuredClone(m)];
    if(path==='/settings')return {llm_mode:'local',kb:{}};
    return [];
  });
  vi.mocked(post).mockImplementation(async()=>await new Promise(resolve=>{searchResolve=resolve;}));
});
afterEach(()=>{wrapper?.unmount();vi.useRealTimers();vi.clearAllMocks();});
async function start(){wrapper=mount(App);await flushPromises();}
function button(name:string){return wrapper.findAll('button').find(x=>x.text()===name)!;}

describe('browser red/blue regressions',()=>{
  it('generates a final delivery and opens the delivery center',async()=>{
    vi.mocked(post).mockResolvedValue({id:'job_export',status:'QUEUED'});
    await start();
    expect(wrapper.text()).not.toContain('LaTeX 源');
    await button('生成交付包').trigger('click');await flushPromises();
    expect(post).toHaveBeenCalledWith('/manuscripts/ms_test/export',{format:'docx',revision:1});
    expect(wrapper.find('h1').text()).toBe('成果中心');
  });
  it('preserves text entered while a save is in flight',async()=>{
    await start();const editor=wrapper.find('textarea.markdown-editor');
    await editor.setValue('提交时的正文');await button('保存').trigger('click');
    await editor.setValue('保存请求期间继续输入的正文');
    m={...m,revision:2,content:'提交时的正文'};saveResolve(structuredClone(m));await flushPromises();
    expect((editor.element as HTMLTextAreaElement).value).toBe('保存请求期间继续输入的正文');
    expect(wrapper.find('.editor-heading small').text()).toContain('未保存');
  });
  it('does not switch project when unsaved edits are not discarded',async()=>{
    await start();await wrapper.find('textarea.markdown-editor').setValue('不能丢失的正文');
    await wrapper.find('.workspace-selector select').setValue('prj_two');await flushPromises();
    expect((wrapper.find('.workspace-selector select').element as HTMLSelectElement).value).toBe('prj_default');
    expect((wrapper.find('textarea.markdown-editor').element as HTMLTextAreaElement).value).toBe('不能丢失的正文');
  });
  it('ignores a search response from a project that has been left',async()=>{
    location.hash='#library';await start();
    await wrapper.find('.search-box input').setValue('测试查询');await button('检索资料').trigger('click');
    await wrapper.find('.workspace-selector select').setValue('prj_two');await flushPromises();
    searchResolve({results:[{title:'原项目不应串入新项目的结果',snippet:'测试内容'}],provider_statuses:[],status:'success'});await flushPromises();
    expect(wrapper.text()).not.toContain('原项目不应串入新项目的结果');
  });
  it('does not load remote tracking images in a Markdown preview',async()=>{
    m.content='![跟踪图](https://tracking.example/pixel?project=private)';await start();
    await button('阅读预览').trigger('click');
    expect(wrapper.findAll('.markdown-preview img')).toHaveLength(0);
  });
  it('reacts to browser hash navigation',async()=>{
    await start();location.hash='#library';window.dispatchEvent(new HashChangeEvent('hashchange'));await flushPromises();
    expect(wrapper.find('h1').text()).toBe('资料与证据');
  });
  it('does not generate from a stale save when new edits exist',async()=>{
    await start();const editor=wrapper.find('textarea.markdown-editor');
    await editor.setValue('提交时的草稿');await button('辅助生成草稿').trigger('click');
    await editor.setValue('保存期间的新草稿');
    m={...m,revision:2,content:'提交时的草稿'};saveResolve(structuredClone(m));await flushPromises();
    expect(vi.mocked(post)).not.toHaveBeenCalled();
    expect((editor.element as HTMLTextAreaElement).value).toBe('保存期间的新草稿');
  });
  it('starts a one-click generation from an empty manuscript list',async()=>{
    vi.mocked(api).mockImplementation(async(path:string)=>{
      if(path==='/projects')return [{id:'prj_default',name:'原项目'}];
      if(path.startsWith('/overview'))return {counts:{},providers:[],recent_jobs:[],recent_documents:[]};
      if(path.startsWith('/manuscripts?'))return [];
      if(path==='/settings')return {llm_mode:'local',kb:{}};
      return [];
    });
    vi.mocked(post).mockImplementation(async(path:string)=>{
      if(path==='/manuscripts')return {id:'ms_new',project_id:'prj_default',kind:'proposal',title:'原项目 · 项目书',content:'# 新稿件',revision:1,metadata:{evidence_ids:[]},updated_at:'2026-11-18T00:00:00Z'};
      if(path==='/manuscripts/ms_new/autopilot')return {run_id:'ap_new',job_id:'job_new',status:'QUEUED'};
      return {};
    });
    await start();
    expect(wrapper.text()).toContain('从空白一键生成');
    await button('从空白一键生成').trigger('click');
    await flushPromises();
    const calls=vi.mocked(post).mock.calls;
    expect(calls.map(c=>c[0])).toEqual(['/manuscripts','/manuscripts/ms_new/autopilot']);
    expect(calls[0]![1]).toMatchObject({project_id:'prj_default',kind:'proposal'});
    expect(calls[1]![1]).toMatchObject({revision:1,document_ids:[]});
  });
});

describe('任务中心删除', () => {
  const jobRow = (over: any = {}) => ({
    id: 'job_x', project_id: 'prj_default', kind: 'export', status: 'SUCCEEDED',
    payload: {}, result: {}, error: null, progress: 100, phase: '执行完成',
    attempt: 1, created_at: '2026-11-18T01:00:00Z', updated_at: '2026-11-18T01:10:00Z', ...over,
  });
  function mockJobs(jobs: any[]) {
    vi.mocked(api).mockImplementation(async (path: string, options?: any) => {
      if (options?.method === 'DELETE') return { deleted: true, artifacts: 2, datasets: 0 };
      if (String(path).startsWith('/jobs?')) return structuredClone(jobs);
      if (path === '/projects') return [{ id: 'prj_default', name: '原项目' }];
      if (String(path).startsWith('/overview')) return { counts: {}, providers: [], recent_jobs: [], recent_documents: [] };
      if (path === '/settings') return { llm_mode: 'local', kb: {} };
      return [];
    });
  }

  it('deletes a finished job after confirmation', async () => {
    location.hash = '#jobs';
    mockJobs([jobRow()]);
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    await start();
    await flushPromises();
    expect(wrapper.text()).toContain('全部任务');
    const del = wrapper.findAll('button').find(x => x.text() === '删除');
    expect(del).toBeTruthy();
    await del!.trigger('click');
    await flushPromises();
    expect(vi.mocked(api)).toHaveBeenCalledWith('/jobs/job_x?project_id=prj_default', { method: 'DELETE' });
  });

  it('offers cancel instead of delete while a job is still running', async () => {
    location.hash = '#jobs';
    mockJobs([jobRow({ status: 'RUNNING', phase: '执行中' })]);
    await start();
    await flushPromises();
    const labels = wrapper.findAll('button').map(x => x.text());
    expect(labels).toContain('取消');
    expect(labels).not.toContain('删除');
  });

  it('keeps the job when the confirmation is dismissed', async () => {
    location.hash = '#jobs';
    mockJobs([jobRow()]);
    vi.spyOn(window, 'confirm').mockReturnValue(false);
    await start();
    await flushPromises();
    await wrapper.findAll('button').find(x => x.text() === '删除')!.trigger('click');
    await flushPromises();
    const calls = vi.mocked(api).mock.calls.map(c => [c[0], (c[1] as any)?.method]);
    expect(calls.some(([p, m]) => p === '/jobs/job_x?project_id=prj_default' && m === 'DELETE')).toBe(false);
  });
});

describe('太空态势入口', () => {
  it('opens the space page from the sidebar entry and switches the hash route', async () => {
    location.hash = '';
    vi.mocked(api).mockImplementation(async (path: string) => {
      if (path === '/projects') return [{ id: 'prj_default', name: '原项目' }];
      if (String(path).startsWith('/overview')) return { counts: {}, providers: [], recent_jobs: [], recent_documents: [] };
      if (path === '/settings') return { llm_mode: 'local', kb: {} };
      if (String(path).startsWith('/space/overview')) return {
        generated_at: '2026-12-08T00:30:00Z',
        totals: { documents: 4, space_documents: 3 },
        domains: [{ code: 'SSA', name: '空间态势感知', count: 3, share: 1 }],
        nodes: [{ id: 'SSA-01', name: '空间目标编目', domain: 'SSA', domain_name: '空间态势感知', count: 3 }],
        sources: { space_feeds: 1, total: 2 },
        topics: [{ id: 'tp-01', title: '近地轨道编目能力扩张', node_ids: ['SSA-01'], evidence_count: 2 }],
      };
      if (path === '/space/topics') return { topics: [] };
      return [];
    });
    await start();
    const entry = wrapper.findAll('nav button').find(x => x.text() === '太空态势');
    expect(entry).toBeTruthy();
    await entry!.trigger('click');
    await flushPromises();
    expect(wrapper.find('h1').text()).toBe('太空态势');
    expect(location.hash).toBe('#space');
    expect(wrapper.findAll('.space-kpi-card')[0].text()).toContain('3');
    expect(wrapper.find('.space-node-table tbody tr').text()).toContain('SSA-01');
  });
});
