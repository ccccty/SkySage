import { mount, flushPromises } from '@vue/test-utils';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import SourceWorkbench from './SourceWorkbench.vue';
import { api, post } from './api';

vi.mock('./api', async () => {
  const actual = await vi.importActual<typeof import('./api')>('./api');
  return { ...actual, api: vi.fn(), post: vi.fn() };
});

const catalog = [
  { id: 'src_a', name: '甲信源', url: 'https://a.example/rss', section: '实时态势', platform: 'Defense News', items: 12, in_project: false, kind: 'rss' },
  { id: 'src_b', name: '乙信源', url: 'https://b.example/rss', section: '军机', platform: 'Aviationist', items: 0, in_project: true, kind: 'rss' },
  { id: 'src_c', name: '丙网页', url: 'https://c.example', section: '实时态势', platform: '公开网页', items: 3, in_project: true, kind: 'webpage' },
  { id: 'src_d', name: '丁信源', url: 'https://d.example/rss', section: '舰船', platform: 'Naval News', items: 5, in_project: false, kind: 'rss' },
];
let wrapper: any;

function mountWorkbench(projectId = 'prj_x') {
  wrapper = mount(SourceWorkbench, { props: { projectId } });
  return wrapper;
}
function joinButton(name: string) {
  return wrapper.get(`[aria-label="加入 ${name}"]`);
}

beforeEach(() => {
  vi.mocked(api).mockImplementation(async (path: string) => {
    if (path.startsWith('/intel-hub/sources?')) return structuredClone(catalog);
    if (path === '/source-catalog') return [];
    if (path === '/intel-hub/feeds') return [];
    return [];
  });
  vi.mocked(post).mockResolvedValue({ imported: 2, skipped: 0 });
});
afterEach(() => {
  wrapper?.unmount();
  wrapper = undefined;
  vi.clearAllMocks();
});

it('renders catalog rows and top statistics', async () => {
  mountWorkbench();
  await flushPromises();
  const values = wrapper.findAll('.stat-card strong').map((node: any) => node.text());
  expect(values).toEqual(['4', '2', '3']);
  expect(wrapper.findAll('.source-row')).toHaveLength(4);
  expect(wrapper.text()).toContain('甲信源');
  expect(wrapper.text()).toContain('12 条情报');
  expect(wrapper.text()).toContain('已加入');
  expect(api).toHaveBeenCalledWith('/intel-hub/sources?project_id=prj_x');
});


it('marks 8700-only platform sources as non-importable', async () => {
  vi.mocked(api).mockImplementation(async (path: string) => {
    if (path.startsWith('/intel-hub/sources?')) {
      return [
        { id: 'hub_mastodon', name: 'Mastodon', section: '社媒', platform: 'Mastodon', items: 356, in_project: false, importable: false },
        { id: 'src_a', name: '甲信源', url: 'https://a.example/rss', section: '实时态势', platform: 'Defense News', items: 12, in_project: false, kind: 'rss', importable: true },
      ];
    }
    return [];
  });
  mountWorkbench();
  await flushPromises();
  expect(wrapper.text()).toContain('平台聚合');
  expect(wrapper.findAll('[aria-label="加入 Mastodon"]')).toHaveLength(0);
  expect(wrapper.findAll('[aria-label="加入 甲信源"]')).toHaveLength(1);
  expect(wrapper.text()).toContain('加入全部未加入（1）');
});

it('filters rows by name or platform keyword', async () => {
  mountWorkbench();
  await flushPromises();
  await wrapper.get('[aria-label="搜索信源"]').setValue('乙');
  await flushPromises();
  expect(wrapper.findAll('.source-row')).toHaveLength(1);
  expect(wrapper.text()).toContain('乙信源');
  expect(wrapper.text()).not.toContain('甲信源');

  await wrapper.get('[aria-label="搜索信源"]').setValue('Naval');
  await flushPromises();
  expect(wrapper.findAll('.source-row')).toHaveLength(1);
  expect(wrapper.text()).toContain('丁信源');
});

it('submits selected ids to the batch import endpoint', async () => {
  mountWorkbench('prj_batch');
  await flushPromises();
  await wrapper.get('[aria-label="选择 甲信源"]').setValue(true);
  await wrapper.get('[aria-label="选择 丁信源"]').setValue(true);
  await wrapper.findAll('button').find((node: any) => node.text() === '批量加入项目')!.trigger('click');
  await flushPromises();
  expect(post).toHaveBeenCalledWith('/intel-hub/sources/import', { project_id: 'prj_batch', all: false, ids: ['src_a', 'src_d'] });
  expect(wrapper.text()).toContain('已加入 2 条');
  expect(wrapper.emitted('refresh')).toBeTruthy();
});

it('joins a single catalog source', async () => {
  vi.mocked(post).mockResolvedValue({ imported: 1, skipped: 0 });
  mountWorkbench('prj_one');
  await flushPromises();
  await joinButton('甲信源').trigger('click');
  await flushPromises();
  expect(post).toHaveBeenCalledWith('/intel-hub/sources/import', { project_id: 'prj_one', all: false, ids: ['src_a'] });
  expect(wrapper.text()).toContain('已加入 1 条信源');
});

it('collects a joined rss source and keeps webpages out of collection', async () => {
  vi.mocked(post).mockResolvedValue({ id: 'job_collect' });
  mountWorkbench();
  await flushPromises();
  expect(wrapper.find('[aria-label="采集 丙网页"]').exists()).toBe(false);
  await wrapper.get('[aria-label="采集 乙信源"]').trigger('click');
  await flushPromises();
  expect(post).toHaveBeenCalledWith('/sources/src_b/collect', {});
  expect(wrapper.text()).toContain('已提交采集任务');
  expect(wrapper.emitted('refresh')).toBeTruthy();
});

it('shows the empty state when the catalog has no sources', async () => {
  vi.mocked(api).mockResolvedValue([]);
  mountWorkbench();
  await flushPromises();
  expect(wrapper.findAll('.source-row')).toHaveLength(0);
  expect(wrapper.text()).toContain('暂无信源目录');
});

it('falls back to source catalog and intel feeds when the hub endpoint fails', async () => {
  vi.mocked(api).mockImplementation(async (path: string) => {
    if (path.startsWith('/intel-hub/sources?')) throw new Error('接口未就绪');
    if (path === '/source-catalog') return [
      { id: 'feed_a', name: '甲信源', url: 'https://a.example/rss', section: '实时态势', mode: 'http' },
      { id: 'feed_b', name: '乙信源', url: 'https://b.example/rss', section: '军机', mode: 'http' },
    ];
    if (path === '/intel-hub/feeds') return [
      { id: 'feed_a', name: '甲信源', section: '实时态势', platform: 'Defense News', items: 7 },
    ];
    return [];
  });
  mountWorkbench();
  await flushPromises();
  expect(wrapper.findAll('.source-row')).toHaveLength(2);
  expect(wrapper.text()).toContain('兜底目录');
  expect(wrapper.text()).toContain('7 条情报');
  expect(wrapper.findAll('.stat-card strong').map((node: any) => node.text())).toEqual(['2', '0', '1']);
});

it('shows a retry state when every catalog endpoint fails', async () => {
  vi.mocked(api).mockRejectedValue(new Error('网络不可用'));
  mountWorkbench();
  await flushPromises();
  expect(wrapper.text()).toContain('目录读取失败');
  vi.mocked(api).mockImplementation(async (path: string) => (path.startsWith('/intel-hub/sources?') ? structuredClone(catalog) : []));
  await wrapper.findAll('button').find((node: any) => node.text() === '重试')!.trigger('click');
  await flushPromises();
  expect(wrapper.findAll('.source-row')).toHaveLength(4);
});
