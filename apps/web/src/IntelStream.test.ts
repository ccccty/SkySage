import { mount, flushPromises } from '@vue/test-utils';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import IntelStream from './IntelStream.vue';
import { api, post } from './api';

vi.mock('./api', async () => {
  const actual = await vi.importActual<typeof import('./api')>('./api');
  return { ...actual, api: vi.fn(), post: vi.fn() };
});

let wrapper: any;
let syncCalls = 0;
let statusFixture: any;
let feedFixture: any;

function baseStatus() {
  return {
    online: true,
    base_url: 'http://127.0.0.1:8700',
    documents: 12,
    sources: 650,
    last_sync: { id: 'sync_done', status: 'SUCCEEDED', finished_at: '2026-11-18T02:00:00Z' },
    stats: {
      items: 42,
      events: 18,
      by_platform: { '环球网': 8, 'Defense News': 6 },
      by_category: { '装备': 10, '演训': 4 },
      by_topic: { '无人系统': 5 },
      countries: ['美国', '中国'],
      models: ['F-35', 'MQ-9'],
    },
  };
}
function baseFeed() {
  return {
    online: true,
    items: [
      {
        title: 'US Navy tests laser weapon',
        title_zh: '美海军试射激光武器',
        desc: 'The US Navy tested a new laser weapon at sea.',
        desc_zh: '美海军在海上试射新型激光武器。',
        url: 'https://example.com/intel/1',
        source: '环球网',
        platform: 'web',
        section: '装备',
        category: '装备',
        topic: '无人系统',
        time: '2026-11-18T02:00:00Z',
        sources: [{ name: '环球网' }, { name: 'Defense News' }, { name: 'Reuters' }, { name: 'Janes' }, { name: 'Xinhua' }],
        count: 3,
        cluster_id: 'cluster_1',
      },
    ],
  };
}

beforeEach(() => {
  syncCalls = 0;
  statusFixture = baseStatus();
  feedFixture = baseFeed();
  vi.mocked(api).mockImplementation(async (path: string) => {
    if (path === '/intel-hub/status') return structuredClone(statusFixture);
    if (path.startsWith('/intel-hub/feed')) return structuredClone(feedFixture);
    if (path.startsWith('/intel-hub/sync/')) {
      syncCalls += 1;
      return syncCalls === 1
        ? { id: 'sync_1', status: 'RUNNING', report: null }
        : { id: 'sync_1', status: 'SUCCEEDED', report: { imported: 7 }, finished_at: '2026-11-18T02:10:00Z' };
    }
    return [];
  });
  vi.mocked(post).mockImplementation(async (path: string) => {
    if (path === '/intel-hub/collect') return { sync_id: 'sync_1', status: 'RUNNING' };
    if (path === '/intel-hub/import') return { imported: 7, skipped: 2, document_ids: ['doc_intel'], item_count: 9 };
    return {};
  });
});
afterEach(() => {
  wrapper?.unmount();
  vi.useRealTimers();
  vi.clearAllMocks();
});
async function start() {
  wrapper = mount(IntelStream, { props: { projectId: 'prj_default' } });
  await flushPromises();
  return wrapper;
}

it('renders online state and the five stat cards from status.stats', async () => {
  await start();
  expect(wrapper.text()).toContain('防务情报流');
  expect(wrapper.text()).toContain('8700 在线');
  const cards = wrapper.findAll('.intel-stat').map((x: any) => x.text());
  expect(cards).toHaveLength(5);
  expect(cards[0]).toContain('42');
  expect(cards[1]).toContain('18');
  expect(cards[2]).toContain('环球网');
  expect(wrapper.text()).toContain('美国');
  expect(wrapper.text()).toContain('F-35');
});

it('refetches the feed with hours and category parameters when filters change', async () => {
  await start();
  vi.mocked(api).mockClear();
  await wrapper.findAll('button').find((b: any) => b.text() === '72 小时').trigger('click');
  await flushPromises();
  expect(vi.mocked(api).mock.calls.some((c: any) => String(c[0]).includes('hours=72'))).toBe(true);
  vi.mocked(api).mockClear();
  await wrapper.get('select[aria-label="分类"]').setValue('装备');
  await flushPromises();
  const urls = vi.mocked(api).mock.calls.map((c: any) => String(c[0]));
  expect(urls.some((p: string) => p.includes('hours=72') && p.includes('category=' + encodeURIComponent('装备')) && p.includes('grouped=1'))).toBe(true);
});

it('renders localized time, four source chips, Chinese title with original subtitle and cluster count', async () => {
  await start();
  const chips = wrapper.findAll('.intel-item .tag').map((x: any) => x.text());
  expect(chips).toEqual(['环球网', 'Defense News', 'Reuters', 'Janes']);
  expect(wrapper.text()).toContain('美海军试射激光武器');
  expect(wrapper.text()).toContain('US Navy tests laser weapon');
  expect(wrapper.text()).toContain('美海军在海上试射新型激光武器。');
  expect(wrapper.text()).toContain('3 条同事件');
  expect(wrapper.find('.intel-item .intel-time').text()).not.toBe('—');
});

it('lets the operator pick several collect sources and passes them with the query box', async () => {
  await start();
  // 默认只采集爬虫
  expect(wrapper.find('.intel-source-plan').exists()).toBe(true);
  const chips = wrapper.findAll('.intel-source-chip');
  expect(chips).toHaveLength(3);
  expect(chips[0].text()).toContain('爬虫');
  expect(chips[1].text()).toContain('DSH 检索');
  expect(chips[2].text()).toContain('知识库');
  expect(chips[0].classes()).toContain('on');
  await chips[1].trigger('click');
  await chips[2].trigger('click');
  expect(wrapper.findAll('.intel-source-chip')[1].classes()).toContain('on');
  expect(wrapper.text()).toContain('未填检索词');
  await wrapper.get('input[aria-label="定向检索词"]').setValue('乌克兰 无人机；S-400');
  expect(wrapper.text()).toContain('本轮使用 2 条自定义检索词');
  await wrapper.findAll('button').find((b: any) => b.text() === '采集一轮').trigger('click');
  await flushPromises();
  expect(post).toHaveBeenCalledWith('/intel-hub/collect', {
    project_id: 'prj_default', per: 15, import_after: true,
    sources: ['crawler', 'dsh', 'kb'],
    queries: ['乌克兰 无人机', 'S-400'], kb_top_k: 10,
  });
  // 点击已选中的来源可以取消；全取消时回落到爬虫
  await wrapper.findAll('.intel-source-chip')[0].trigger('click');
  await wrapper.findAll('.intel-source-chip')[1].trigger('click');
  expect(wrapper.findAll('.intel-source-chip')[2].classes()).toContain('on');
  await wrapper.findAll('.intel-source-chip')[2].trigger('click');
  expect(wrapper.findAll('.intel-source-chip')[0].classes()).toContain('on');
});

it('saves the standing watch vocabulary used by scheduled and manual collection', async () => {
  vi.mocked(api).mockImplementation(async (path: string, options?: any) => {
    if (path === '/intel-hub/watch-terms') {
      if (options?.method === 'PUT') return { terms: ['黑海 舰队', '无人机 蜂群'], limit: 20 };
      return { terms: ['黑海 舰队'], limit: 20 };
    }
    if (path === '/intel-hub/status') return structuredClone(statusFixture);
    if (path.startsWith('/intel-hub/feed')) return structuredClone(feedFixture);
    return [];
  });
  await start();
  expect(wrapper.text()).toContain('关注词表');
  await wrapper.findAll('button').find((b: any) => b.text().startsWith('关注词表')).trigger('click');
  expect(wrapper.find('textarea[aria-label="常驻关注词表"]').element.value).toBe('黑海 舰队');
  await wrapper.get('textarea[aria-label="常驻关注词表"]').setValue('黑海 舰队\n无人机 蜂群');
  await wrapper.findAll('button').find((b: any) => b.text() === '保存词表').trigger('click');
  await flushPromises();
  expect(api).toHaveBeenCalledWith('/intel-hub/watch-terms', {
    method: 'PUT', body: JSON.stringify({ terms: ['黑海 舰队', '无人机 蜂群'] }),
  });
  expect(wrapper.text()).toContain('关注词表已保存 2 条');
});
it('polls a collect run from RUNNING to SUCCEEDED', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  await start();
  await wrapper.findAll('button').find((b: any) => b.text() === '采集一轮').trigger('click');
  await flushPromises();
  expect(post).toHaveBeenCalledWith('/intel-hub/collect', {
    project_id: 'prj_default', per: 15, import_after: true,
    sources: ['crawler'], queries: [], kb_top_k: 10,
  });
  expect(wrapper.text()).toContain('采集中');
  await vi.advanceTimersByTimeAsync(2000);
  await flushPromises();
  expect(wrapper.text()).toContain('采集中');
  await vi.advanceTimersByTimeAsync(2000);
  await flushPromises();
  expect(vi.mocked(api).mock.calls.some((c: any) => String(c[0]) === '/intel-hub/sync/sync_1')).toBe(true);
  expect(wrapper.text()).toContain('已完成');
  expect(wrapper.text()).toContain('采集完成');
  expect(wrapper.text()).toContain('imported');
  expect(wrapper.text()).toContain('已入库 7 条');
  expect(wrapper.emitted('refresh')).toBeTruthy();
});

it('shows the offline fallback and keeps the previously loaded feed', async () => {
  await start();
  expect(wrapper.text()).toContain('美海军试射激光武器');
  statusFixture = { online: false, stats: {}, documents: 0, sources: 0, error: 'connect refused' };
  feedFixture = { online: false, items: [], error: 'connect refused' };
  await wrapper.findAll('button').find((b: any) => b.text() === '刷新').trigger('click');
  await flushPromises();
  expect(wrapper.text()).toContain('8700 爬虫未启动');
  expect(wrapper.text()).toContain('美海军试射激光武器');
  expect(wrapper.findAll('button').some((b: any) => b.text() === '重试')).toBe(true);
});

it('starts the local crawler from the offline notice and recovers when it comes up', async () => {
  await start();
  statusFixture = { online: false, stats: {}, documents: 0, sources: 0, error: 'connect refused' };
  feedFixture = { online: false, items: [], error: 'connect refused' };
  await wrapper.findAll('button').find((b: any) => b.text() === '刷新').trigger('click');
  await flushPromises();
  expect(wrapper.text()).toContain('8700 爬虫未启动');
  const startButton = wrapper.findAll('button').find((b: any) => b.text() === '启动爬虫服务');
  expect(startButton).toBeTruthy();
  vi.mocked(post).mockResolvedValueOnce({ started: true, reachable: true, message: '爬虫服务已启动（PID 4242）' });
  statusFixture = baseStatus();
  feedFixture = baseFeed();
  await startButton.trigger('click');
  await flushPromises();
  expect(post).toHaveBeenCalledWith('/intel-hub/service/start');
  expect(wrapper.text()).toContain('8700 在线');
  expect(wrapper.text()).not.toContain('8700 爬虫未启动');
});

it('keeps the offline notice and shows why the crawler could not start', async () => {
  await start();
  statusFixture = { online: false, stats: {}, documents: 0, sources: 0, error: 'connect refused' };
  feedFixture = { online: false, items: [], error: 'connect refused' };
  await wrapper.findAll('button').find((b: any) => b.text() === '刷新').trigger('click');
  await flushPromises();
  vi.mocked(post).mockResolvedValueOnce({ started: false, message: '未找到能导入 sourcing/scrapling 的 Python 环境' });
  await wrapper.findAll('button').find((b: any) => b.text() === '启动爬虫服务').trigger('click');
  await flushPromises();
  expect(wrapper.text()).toContain('未找到能导入 sourcing/scrapling 的 Python 环境');
  expect(wrapper.text()).toContain('8700 爬虫未启动');
});

it('posts a batch import for the whole filtered window from both import buttons', async () => {
  await start();
  await wrapper.findAll('button').find((b: any) => b.text() === '导入到资料库').trigger('click');
  await flushPromises();
  expect(post).toHaveBeenCalledWith('/intel-hub/import', {
    project_id: 'prj_default',
    hours: 24,
    limit: 200,
    category: null,
    keyword: null,
  });
  expect(wrapper.text()).toContain('已入库 7 条情报');
  expect(wrapper.emitted('refresh')).toBeTruthy();
  vi.mocked(post).mockClear();
  await wrapper.findAll('button').find((b: any) => b.text() === '存入资料库').trigger('click');
  await flushPromises();
  expect(post).toHaveBeenCalledWith('/intel-hub/import', expect.objectContaining({ project_id: 'prj_default', hours: 24 }));
  expect(wrapper.text()).toContain('后端按当前过滤窗口批量导入');
});

it('opens the 8700 intel page in a new window', async () => {
  const open = vi.spyOn(window, 'open').mockReturnValue(null);
  await start();
  await wrapper.findAll('button').find((b: any) => b.text() === '打开 8700 情报流').trigger('click');
  expect(open).toHaveBeenCalledWith('http://127.0.0.1:8700/intel', '_blank');
});
