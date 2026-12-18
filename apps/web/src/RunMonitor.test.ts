import { flushPromises, mount } from '@vue/test-utils';
import { expect, it, vi } from 'vitest';
import RunMonitor from './RunMonitor.vue';
import { api } from './api';
vi.mock('./api', async () => ({...await vi.importActual<typeof import('./api')>('./api'),api:vi.fn()}));

it('replays only recorded metrics and clears traces when switching projects', async () => {
  const timestamp = '2026-11-19T00:00:00Z';
  const run = {id:'job_x',kind:'paper',task_kind:'writing.workflow',title:'公开样本论文',status:'SUCCEEDED',attempt:1,created_at:timestamp,updated_at:timestamp};
  const detail = {...run,phase:'完成',layers:[{title:'抽取',nodes:[{id:'extract',label:'原文定位',parents:[]}]}],events:[
    {seq:1,node:'extract',state:'running',message:'正在提取',created_at:timestamp,data:{}},
    {seq:2,node:'extract',state:'done',message:'已定位原文',created_at:timestamp,data:{metrics:{evidence_count:2,coverage_percent:50}}},
  ]};
  vi.mocked(api).mockImplementation(async path => path.includes('prj_other') ? [] : path.startsWith('/research-runs/job_x') ? detail : [run]);
  const wrapper = mount(RunMonitor,{props:{projectId:'prj_default'}});
  await flushPromises();
  expect(wrapper.get('.monitor-metrics').text()).toContain('50%');
  await wrapper.get('input[type="range"]').setValue('1');
  expect(wrapper.get('.monitor-caption').text()).toContain('正在提取');
  expect(wrapper.get('.monitor-metrics').text()).not.toContain('50%');
  await wrapper.setProps({projectId:'prj_other'});
  await flushPromises();
  expect(wrapper.text()).not.toContain('公开样本论文');
  expect(wrapper.text()).toContain('当前项目还没有这类任务');
  wrapper.unmount();
});

it('opens the active task category on the general monitor and preserves a manual category choice', async () => {
  const timestamp = '2026-11-19T00:00:00Z';
  const run = {id:'job_live',kind:'simulation',task_kind:'simulate',title:'仿真运行',status:'RUNNING',attempt:1,created_at:timestamp,updated_at:timestamp};
  const recent = {...run,id:'job_done',kind:'proposal',status:'SUCCEEDED'};
  vi.mocked(api).mockImplementation(async path => path.startsWith('/research-runs/job_live')
    ? {...run,layers:[],events:[]} : [recent,run]);
  const wrapper = mount(RunMonitor,{props:{projectId:'prj_default'}});
  await flushPromises();
  expect(wrapper.get('.monitor-tabs .selected').text()).toBe('仿真数据集');
  expect(wrapper.get('.monitor-run').text()).toContain('仿真运行');
  await wrapper.get('.monitor-tabs button').trigger('click');
  await flushPromises();
  expect(wrapper.get('.monitor-tabs .selected').text()).toBe('论文生成');
  expect(wrapper.text()).toContain('当前项目还没有这类任务');
  wrapper.unmount();
});
