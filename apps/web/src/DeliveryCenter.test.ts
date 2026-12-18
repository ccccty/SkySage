import { mount, flushPromises } from '@vue/test-utils';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import DeliveryCenter from './DeliveryCenter.vue';
import { api } from './api';
vi.mock('./api', async () => ({ ...await vi.importActual<typeof import('./api')>('./api'), api: vi.fn() }));
let wrapper: ReturnType<typeof mount>;
const card = (id: string, extra = {}) => ({ id, manuscript_id: 'ms_one', title: '遥感研究论文', kind: 'paper', revision: 2, formats: ['Word', 'PDF', 'draw.io'], file_count: 3, bytes: 2000, files: [{ name: '文书/遥感论文.docx', size: 1000 }], job_id: 'job_one', quality: 'WARN', updated_at: '2026-11-18T00:00:00Z', download_url: `/api/v1/deliveries/${id}/download?project_id=prj_one`, ...extra });
beforeEach(() => { vi.mocked(api).mockResolvedValue([card('new'), card('old', { revision: 1 }), card('patent', { manuscript_id: 'ms_two', title: '新型融合方法', kind: 'patent' })]); });
afterEach(() => { wrapper?.unmount(); vi.clearAllMocks(); });
async function start() { wrapper = mount(DeliveryCenter, { props: { projectId: 'prj_one', jobs: [] } }); await flushPromises(); }
function button(text: string) { return wrapper.findAll('button').find(b => b.text() === text)!; }

it('shows one download per latest delivery and reveals history on demand', async () => {
  await start();
  expect(wrapper.findAll('.delivery-card')).toHaveLength(2);
  expect(wrapper.findAll('a').map(a => a.attributes('href'))).toEqual(['/api/v1/deliveries/new/download?project_id=prj_one', '/api/v1/deliveries/patent/download?project_id=prj_one']);
  expect(wrapper.text()).not.toContain('provenance.json');
  await wrapper.get('input[type="checkbox"]').setValue(true);
  expect(wrapper.findAll('.delivery-card')).toHaveLength(3);
  expect(wrapper.text()).toContain('v1 · 历史');
});
it('filters and searches packages without losing the file list', async () => {
  await start();
  await wrapper.findAll('.delivery-filters button')[2]!.trigger('click');
  expect(wrapper.findAll('.delivery-card')).toHaveLength(1);
  expect(wrapper.get('.delivery-contents').text()).toContain('文书/遥感论文.docx');
  await wrapper.get('[aria-label="搜索交付包"]').setValue('未匹配');
  expect(wrapper.findAll('.delivery-card')).toHaveLength(0);
  expect(wrapper.text()).toContain('没有匹配的交付包');
});
it('discards old project responses and clears the previous project cards immediately', async () => {
  let resolve: any;
  vi.mocked(api).mockImplementation(async p => p.includes('prj_one') ? await new Promise(r => { resolve = r; }) : [card('other', { title: '新项目交付包' })]);
  wrapper = mount(DeliveryCenter, { props: { projectId: 'prj_one', jobs: [] } });
  await wrapper.setProps({ projectId: 'prj_two' }); await flushPromises();
  resolve([card('late', { title: '旧项目迟到的内容' })]); await flushPromises();
  expect(wrapper.text()).toContain('新项目交付包');
  expect(wrapper.text()).not.toContain('旧项目迟到的内容');
});
it('refreshes on job completion and links pending progress and provenance', async () => {
  await start();
  await wrapper.setProps({ jobs: [{ id: 'pending', kind: 'export', status: 'RUNNING' }] }); await flushPromises();
  await button('查看进度').trigger('click');
  expect(wrapper.emitted('job')![0]).toEqual(['pending']);
  const count = vi.mocked(api).mock.calls.length;
  await wrapper.setProps({ jobs: [{ id: 'pending', kind: 'export', status: 'SUCCEEDED' }] }); await flushPromises();
  expect(vi.mocked(api).mock.calls.length).toBe(count + 1);
  expect(wrapper.find('.delivery-pending').exists()).toBe(false);
});
it('shows retry and recovers without displaying an empty success state', async () => {
  vi.mocked(api).mockRejectedValueOnce(new Error('暂时无法连接'));
  await start(); expect(wrapper.get('[role="alert"]').text()).toContain('暂时无法连接');
  expect(wrapper.find('.delivery-empty').exists()).toBe(false);
  await button('重试').trigger('click'); await flushPromises();
  expect(wrapper.find('[role="alert"]').exists()).toBe(false);
  expect(wrapper.findAll('.delivery-card')).toHaveLength(2);
});
it('keeps candidate and failed-quality deliveries visibly marked', async () => {
  vi.mocked(api).mockResolvedValue([card('final'), card('candidate', { candidate: true, quality: 'FAIL' })]);
  await start(); expect(wrapper.findAll('.delivery-card')).toHaveLength(2);
  expect(wrapper.text()).toContain('候选版本');
  expect(wrapper.get('.delivery-review.attention').text()).toContain('质检有问题');
});

it('deletes a delivery package after confirmation and reloads the list', async () => {
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true);
  await start();
  vi.mocked(api).mockReset();
  vi.mocked(api)
    .mockResolvedValueOnce({ deleted: true, artifacts: 1 })
    .mockResolvedValueOnce([card('patent', { manuscript_id: 'ms_two', title: '新型融合方法', kind: 'patent' })]);
  const cardEl = wrapper.findAll('.delivery-card')[0];
  const del = cardEl.findAll('button').find((b: any) => b.text() === '删除')!;
  expect(del.exists()).toBe(true);
  await del.trigger('click');
  await flushPromises();
  expect(confirm).toHaveBeenCalledTimes(1);
  expect(vi.mocked(api).mock.calls[0][0]).toBe('/deliveries/new?project_id=prj_one');
  expect(vi.mocked(api).mock.calls[0][1]).toEqual({ method: 'DELETE' });
  expect(wrapper.findAll('.delivery-card')).toHaveLength(1);
  confirm.mockRestore();
});

it('keeps the package when deletion is cancelled', async () => {
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
  await start();
  vi.mocked(api).mockClear();
  const del = wrapper.findAll('.delivery-card')[0].findAll('button').find((b: any) => b.text() === '删除')!;
  await del.trigger('click');
  await flushPromises();
  expect(confirm).toHaveBeenCalledTimes(1);
  expect(vi.mocked(api)).not.toHaveBeenCalled();
  expect(wrapper.findAll('.delivery-card')).toHaveLength(2);
  confirm.mockRestore();
});
