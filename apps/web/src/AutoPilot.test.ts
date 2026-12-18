import { mount, flushPromises } from '@vue/test-utils';
import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest';
import AutoPilot from './AutoPilot.vue';
import { api, post } from './api';

vi.mock('./api', async () => ({ ...await vi.importActual<typeof import('./api')>('./api'), api: vi.fn(), post: vi.fn() }));

const manuscript = { id: 'ms_one', kind: 'patent', title: '一种多模态感知方法', revision: 3, content: '', metadata: {} };
const basePlan = {
  kind: 'patent', manuscript_id: 'ms_one', revision: 3,
  engine: { id: 'patent-china', skill: 'SKILL.md', stages: 11, rule_chars: 24190, label: '中国发明专利一条龙' },
  preset: { template: '中国发明专利五节', language: '中文', deliverable: 'docx', deliverable_label: '五节申请文件 Word', reason: '按标题与资料自动判断' },
  materials: {
    documents: [{ id: 'doc_one', title: '技术交底', chars: 8200, reason: '标题命中交底' }],
    evidence: [{ id: 'ev_one', title: '交底摘录', quote: '本发明公开一种多模态感知方法。' }],
    experiments: [], auto: true, notes: [],
  },
  questions: [
    { id: 'invention', header: '发明点', question: '发明点从哪里来？', hint: '缺项进核实清单', kind: 'choice',
      options: [{ value: 'auto', label: '从项目描述与资料自动抽取（默认）', hint: '缺项进核实清单' }, { value: 'manual', label: '我稍后手填技术方案' }],
      default: 'auto', required: false, auto_value: 'auto' },
    { id: 'figures', header: '附图', question: '附图如何处理？', kind: 'choice',
      options: [{ value: 'plan', label: '只规划图清单（默认）' }, { value: 'draw', label: '尝试直接出图' }], default: 'plan' },
  ],
  estimate: { stages: 11, model_calls: 10, minutes: 15, deliverable: 'docx' },
  blocking: ['invention'],
  last_run: null,
};
let currentPlan: any;
let wrapper: any;
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  currentPlan = structuredClone(basePlan);
  vi.mocked(api).mockImplementation(async (path: string) => {
    if (path.includes('/autopilot/plan')) return structuredClone(currentPlan);
    return [];
  });
  vi.mocked(post).mockResolvedValue({ run_id: 'ap_new', job_id: 'job_new', status: 'QUEUED' });
  vi.spyOn(window, 'open').mockImplementation(() => null);
});
afterEach(() => { wrapper?.unmount(); vi.clearAllMocks(); vi.useRealTimers(); });
async function start(extra: any = {}) {
  wrapper = mount(AutoPilot, { props: { manuscript, documents: [{ id: 'doc_one', title: '技术交底' }], experiments: [], busy: false, ...extra } });
  await flushPromises();
}
function button(name: string) { return wrapper.findAll('button').find((x: any) => x.text() === name); }

describe('autopilot panel', () => {
  it('renders skill card, auto materials and question cards from the plan', async () => {
    await start();
    const skill = wrapper.get('.autopilot-skill');
    expect(skill.text()).toContain('中国发明专利一条龙');
    expect(skill.text()).toContain('11');
    expect(skill.text()).toContain('24,190');
    expect(skill.text()).toContain('五节申请文件 Word');
    expect(wrapper.text()).toContain('已自动选用 1 份资料 / 1 条证据 / 0 条实验');
    expect(wrapper.text()).toContain('发明点');
    const radios = wrapper.findAll('input[type="radio"]');
    expect(radios.length).toBe(4);
    expect((radios[0]!.element as HTMLInputElement).checked).toBe(true);
    expect((radios[2]!.element as HTMLInputElement).checked).toBe(true);
    expect(button('全部采用默认并生成')).toBeTruthy();
  });

  it('submits default answers and auto materials in the contract body', async () => {
    await start();
    await button('一键生成成稿')!.trigger('click');
    await flushPromises();
    expect(post).toHaveBeenCalledTimes(1);
    expect(post).toHaveBeenCalledWith('/manuscripts/ms_one/autopilot', {
      revision: 3,
      answers: { invention: 'auto', figures: 'plan' },
      document_ids: null,
      experiment_ids: null,
      evidence_ids: null,
      deliverable: 'docx',
      template: '中国发明专利五节',
      instruction: '',
    });
    expect(wrapper.get('.autopilot-progress').text()).toContain('0%');
    expect(wrapper.text()).toContain('取消任务');
  });

  it('sends explicit material ids after a checkbox is cleared', async () => {
    await start();
    await wrapper.get('input[type="checkbox"]').setValue(false);
    await button('一键生成成稿')!.trigger('click');
    await flushPromises();
    const body = vi.mocked(post).mock.calls[0]![1] as any;
    expect(body.document_ids).toEqual([]);
  });

  it('shows progress and phase timeline while running', async () => {
    currentPlan.last_run = {
      id: 'ap_run', job_id: 'job_run', status: 'RUNNING', progress: 45, phase: '说明书',
      phases: [{ id: 'intake', title: '案件入口与材料扫描', status: 'done', seconds: 12 }, { id: 'spec', title: '说明书', status: 'active' }],
      deliverables: [], pending_questions: [], error: null,
    };
    await start();
    expect(wrapper.get('.autopilot-progress').text()).toContain('45%');
    expect(wrapper.get('.autopilot-progress').text()).toContain('说明书');
    expect(wrapper.findAll('.autopilot-timeline li.done')).toHaveLength(1);
    expect(wrapper.findAll('.autopilot-timeline li.active')).toHaveLength(1);
    expect(button('取消任务')).toBeTruthy();
  });

  it('renders downloadable deliverables and quality flags after success', async () => {
    currentPlan.last_run = {
      id: 'ap_done', job_id: 'job_done', status: 'SUCCEEDED', progress: 100, phase: '完成',
      quality: 'WARN', conflict: true, adopted_revision: 4, model_calls: 10,
      phases: [{ id: 'intake', title: '入口', status: 'done' }],
      deliverables: [{ artifact_id: 'art_doc', name: '正文_草稿.docx', label: '五节申请文件', kind: 'document', size: 52311, format: 'docx' }],
      checklist_artifact_id: 'art_check', bundle_artifact_id: 'art_zip', pending_questions: [], error: null,
    };
    await start();
    expect(wrapper.text()).not.toContain('正文_草稿.docx');
    expect(wrapper.text()).not.toContain('核实清单.md');
    expect(wrapper.text()).toContain('交付包');
    expect(wrapper.text()).toContain('质检 WARN');
    expect(wrapper.text()).toContain('已保留你的正文版本');
    const downloads = wrapper.findAll('button').filter((x: any) => x.text() === '下载');
    expect(downloads).toHaveLength(1);
    await downloads[0]!.trigger('click');
    expect(window.open).toHaveBeenCalledWith('/api/v1/artifacts/art_zip/download', '_blank');
    await button('再次生成')!.trigger('click');
    expect(wrapper.text()).toContain('一键生成成稿');
  });

  it('shows pending questions for a WAITING_INPUT job and submits answers to the resume endpoint', async () => {
    currentPlan.last_run = {
      id: 'ap_wait', job_id: 'job_wait', status: 'WAITING_INPUT', progress: 20, phase: '等待继续执行',
      phases: [], deliverables: [], quality: null, model_calls: 0, error: null,
      pending_questions: [{ id: 'invention', header: '发明点', question: '请补充发明点', kind: 'text', default: '', required: true }],
    };
    await start();
    expect(wrapper.text()).toContain('请补充发明点');
    await wrapper.get('.autopilot-question textarea').setValue('一种多模态感知方法');
    await button('提交补充并继续')!.trigger('click');
    await flushPromises();
    expect(vi.mocked(post).mock.calls[0]![0]).toBe('/jobs/job_wait/answers');
    expect(vi.mocked(post).mock.calls[0]![1]).toEqual({ answers: { invention: '一种多模态感知方法' } });
  });

  it('offers the system settings shortcut when the waiting job has no model configured', async () => {
    currentPlan.last_run = {
      id: 'ap_wait2', job_id: 'job_wait2', status: 'WAITING_INPUT', progress: 0, phase: '等待继续执行',
      phases: [], deliverables: [], quality: null, model_calls: 0, error: '主脑模型未配置，请先完成系统设置',
      pending_questions: [{ id: 'invention', header: '发明点', question: '请补充发明点', kind: 'text', default: '', required: true }],
    };
    await start();
    expect((button('提交补充并继续')!.element as HTMLButtonElement).disabled).toBe(true);
    const hashListener = vi.fn();
    window.addEventListener('hashchange', hashListener);
    await button('去系统设置')!.trigger('click');
    expect(location.hash).toBe('#settings');
    expect(hashListener).toHaveBeenCalled();
    window.removeEventListener('hashchange', hashListener);
  });

  it('disables submit buttons while the parent is busy', async () => {
    await start({ busy: true });
    expect((button('一键生成成稿')!.element as HTMLButtonElement).disabled).toBe(true);
    expect((button('全部采用默认并生成')!.element as HTMLButtonElement).disabled).toBe(true);
  });
});
