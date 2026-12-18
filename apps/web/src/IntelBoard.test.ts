import { mount, flushPromises } from '@vue/test-utils';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import IntelBoard from './IntelBoard.vue';
import { api, post } from './api';

vi.mock('./api', async () => {
  const actual = await vi.importActual<typeof import('./api')>('./api');
  return { ...actual, api: vi.fn(), post: vi.fn() };
});

let wrapper: any;
let libraryFixture: any;
let itemFixture: any;
let trendingFixture: any;
let statusFixture: any;
let feedFixture: any;

function baseLibrary() {
  return {
    total: 278,
    items: [
      {
        id: 'doc_1',
        title: '美海军试射激光武器',
        snippet: '美海军在海上试射新型激光武器。',
        url: 'https://example.com/intel/1',
        kind: 'intel',
        source: '环球网',
        section: '实时态势',
        category: '军事领域',
        topic: '装备与武器系统',
        cluster_id: 'cluster_1',
        published_at: '2026-11-18T16:37:26+08:00',
        imported_at: '2026-11-18T16:40:00+08:00',
        chars: 520,
      },
    ],
    facets: {
      sections: [{ name: '实时态势', count: 166 }, { name: 'RSS 订阅', count: 83 }],
      categories: [{ name: '军事领域', count: 120 }, { name: '政策与预算', count: 30 }],
      topics: [{ name: '装备与武器系统', count: 88 }, { name: '无人系统', count: 24 }],
      sources: [{ name: '环球网', count: 12 }, { name: 'Defense News', count: 9 }],
    },
    stats: { documents: 278, intel: 195, rss: 83, today: 120 },
  };
}
function baseItem() {
  return {
    id: 'doc_1',
    title: '美海军试射激光武器',
    content: '详情正文：美海军在海上试射新型激光武器。\n原文链接：https://example.com/intel/1',
    url: 'https://example.com/intel/1',
    kind: 'intel',
    source: '环球网',
    section: '实时态势',
    category: '军事领域',
    topic: '装备与武器系统',
    published_at: '2026-11-18T16:37:26+08:00',
    imported_at: '2026-11-18T16:40:00+08:00',
  };
}
function baseTrending() {
  return {
    clusters: [
      { cluster_id: 'cluster_1', title: '黑海无人机拦截事件', sources: ['环球网', 'Defense News'], count: 3, latest: '2026-11-18T16:00:00+08:00' },
    ],
  };
}
function baseStatus() {
  return {
    online: true,
    base_url: 'http://127.0.0.1:8700',
    documents: 12,
    sources: 650,
    stats: {
      items: 451,
      events: 418,
      by_platform: { defense_news: 331, telegram: 30 },
      by_category: { '装备': 10, '演训': 4 },
      countries: ['美国', '中国'],
      models: ['F-35', 'MQ-9'],
      top_events: [{ title: '黑海无人机拦截事件', count: 9 }],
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
        url: 'https://example.com/live/1',
        source: 'defense_news',
        section: '实时态势',
        category: '装备',
        time: '2026-11-18T02:00:00Z',
        sources: [{ name: 'defense_news' }],
        count: 2,
        cluster_id: 'cluster_live',
      },
    ],
  };
}

function calls(): string[] {
  return vi.mocked(api).mock.calls.map((call: any) => String(call[0]));
}
function chip(text: string): any {
  return wrapper.findAll('.ib-chip').find((b: any) => b.text() === text);
}
function switchTo(text: string): any {
  return wrapper.findAll('.ib-switch-btn').find((b: any) => b.text() === text);
}

beforeEach(() => {
  libraryFixture = baseLibrary();
  itemFixture = baseItem();
  trendingFixture = baseTrending();
  statusFixture = baseStatus();
  feedFixture = baseFeed();
  vi.mocked(api).mockImplementation(async (path: string) => {
    if (path.startsWith('/intel-hub/library/item/')) return structuredClone(itemFixture);
    if (path.startsWith('/intel-hub/library/trending')) return structuredClone(trendingFixture);
    if (path.startsWith('/intel-hub/library')) return structuredClone(libraryFixture);
    if (path === '/intel-hub/status') return structuredClone(statusFixture);
    if (path.startsWith('/intel-hub/feed')) return structuredClone(feedFixture);
    if (path.startsWith('/intel-hub/sync/')) return { id: 'sync_1', status: 'SUCCEEDED', report: { imported: 3 } };
    return [];
  });
  vi.mocked(post).mockImplementation(async (path: string) => {
    if (path === '/intel-hub/collect') return { sync_id: 'sync_1', status: 'RUNNING' };
    return {};
  });
});
afterEach(() => {
  wrapper?.unmount();
  vi.useRealTimers();
  vi.clearAllMocks();
});

async function start() {
  wrapper = mount(IntelBoard, { props: { projectId: 'prj_default' } });
  await flushPromises();
  return wrapper;
}

it('renders library stat cards and section tabs from stats and facets', async () => {
  await start();
  expect(wrapper.text()).toContain('DEFENSE INTEL CENTER');
  expect(wrapper.text()).toContain('资料库');
  expect(wrapper.text()).toContain('8700 实时');
  expect(wrapper.text()).toContain('278 条资料');
  const cards = wrapper.findAll('.ib-stat').map((card: any) => card.text());
  expect(cards).toHaveLength(5);
  expect(cards[0]).toContain('已入库资料');
  expect(cards[0]).toContain('278');
  expect(cards[1]).toContain('今日新增');
  expect(cards[1]).toContain('120');
  expect(cards[2]).toContain('环球网');
  expect(cards[3]).toContain('军事领域');
  expect(cards[4]).toContain('装备与武器系统');

  const tabs = wrapper.findAll('.ib-tab').map((tab: any) => tab.text());
  expect(tabs).toHaveLength(3);
  expect(tabs[0]).toContain('全部');
  expect(tabs[0]).toContain('278');
  expect(tabs[1]).toContain('实时态势');
  expect(tabs[1]).toContain('166');
  expect(tabs[2]).toContain('RSS 订阅');
  expect(tabs[2]).toContain('83');

  expect(wrapper.findAll('.ib-left .ib-row.static')).toHaveLength(2);
  await wrapper.get('input[aria-label="信源搜索"]').setValue('Defense');
  const filtered = wrapper.findAll('.ib-left .ib-row.static').map((row: any) => row.text());
  expect(filtered).toHaveLength(1);
  expect(filtered[0]).toContain('Defense News');
});

it('requests the library with hours, keyword and kind, without a project parameter', async () => {
  await start();
  expect(calls().some(path => path.startsWith('/intel-hub/library?') && path.includes('hours=720'))).toBe(true);

  vi.mocked(api).mockClear();
  await chip('72h').trigger('click');
  await flushPromises();
  let urls = calls().filter(path => path.startsWith('/intel-hub/library?'));
  expect(urls.length).toBeGreaterThan(0);
  expect(urls.some(path => path.includes('hours=72'))).toBe(true);

  vi.mocked(api).mockClear();
  const input = wrapper.get('input[aria-label="关键词"]');
  await input.setValue('激光武器');
  await input.trigger('keyup.enter');
  await flushPromises();
  urls = calls().filter(path => path.startsWith('/intel-hub/library?'));
  expect(urls.some(path => path.includes('keyword=' + encodeURIComponent('激光武器')))).toBe(true);

  vi.mocked(api).mockClear();
  await chip('RSS').trigger('click');
  await flushPromises();
  urls = calls().filter(path => path.startsWith('/intel-hub/library?'));
  expect(urls.some(path => path.includes('kind=rss'))).toBe(true);

  const everyLibraryCall = calls().filter(path => path.startsWith('/intel-hub/library?'));
  expect(everyLibraryCall.every(path => !path.includes('project'))).toBe(true);
});

it('renders an intel card and opens the detail drawer with the item endpoint', async () => {
  await start();
  const card = wrapper.find('.ib-card');
  expect(card.exists()).toBe(true);
  expect(card.text()).toContain('美海军试射激光武器');
  expect(card.text()).toContain('环球网');
  expect(card.text()).toContain('情报');
  expect(card.text()).toContain('军事领域');
  expect(card.text()).toContain('装备与武器系统');
  expect(card.text()).toContain('美海军在海上试射新型激光武器。');
  expect(wrapper.find('.ib-card .ib-time').text()).not.toBe('—');

  expect(wrapper.find('.ib-drawer').exists()).toBe(false);
  await card.trigger('click');
  await flushPromises();
  expect(calls()).toContain('/intel-hub/library/item/doc_1');
  const drawer = wrapper.find('.ib-drawer');
  expect(drawer.exists()).toBe(true);
  expect(drawer.text()).toContain('详情正文：美海军在海上试射新型激光武器。');
  expect(drawer.find('a').attributes('href')).toBe('https://example.com/intel/1');
  await wrapper.get('button[aria-label="关闭详情"]').trigger('click');
  await flushPromises();
  expect(wrapper.find('.ib-drawer').exists()).toBe(false);
});

it('switches between library and 8700 live endpoints and renders live cards', async () => {
  await start();
  expect(calls().some(path => path.startsWith('/intel-hub/library?'))).toBe(true);

  vi.mocked(api).mockClear();
  await switchTo('8700 实时').trigger('click');
  await flushPromises();
  const liveUrls = calls();
  expect(liveUrls).toContain('/intel-hub/status');
  expect(liveUrls.some(path => path.startsWith('/intel-hub/feed?'))).toBe(true);
  expect(liveUrls.some(path => path.startsWith('/intel-hub/library'))).toBe(false);
  expect(wrapper.text()).toContain('8700 在线');
  expect(wrapper.text()).toContain('451');
  expect(wrapper.text()).toContain('418');
  expect(wrapper.text()).toContain('F-35');
  expect(wrapper.text()).toContain('黑海无人机拦截事件');
  expect(wrapper.find('.ib-card').text()).toContain('美海军试射激光武器');

  vi.mocked(api).mockClear();
  await switchTo('资料库').trigger('click');
  await flushPromises();
  expect(calls().some(path => path.startsWith('/intel-hub/library?'))).toBe(true);
  expect(wrapper.text()).toContain('278 条资料');
});

it('shows the empty-library fallback when nothing has been collected yet', async () => {
  libraryFixture = {
    total: 0,
    items: [],
    facets: { sections: [], categories: [], topics: [], sources: [] },
    stats: { documents: 0, intel: 0, rss: 0, today: 0 },
  };
  trendingFixture = { clusters: [] };
  await start();
  expect(wrapper.text()).toContain('资料库暂无已采集情报');
  expect(wrapper.text()).toContain('先在「情报流」采集一轮，或把 8700 情报导入资料库后回到这里。');
  expect(wrapper.findAll('.ib-stat')[0].text()).toContain('0');
  expect(wrapper.find('.ib-card').exists()).toBe(false);
});

it('falls back to an offline notice while keeping the library usable', async () => {
  statusFixture = { online: false, stats: {}, error: 'connect refused' };
  feedFixture = { online: false, items: [], error: 'connect refused' };
  await start();
  expect(wrapper.text()).toContain('278 条资料');

  await switchTo('8700 实时').trigger('click');
  await flushPromises();
  expect(wrapper.text()).toContain('8700 离线');
  expect(wrapper.text()).toContain('8700 爬虫未启动');
  expect(wrapper.findAll('button').some((b: any) => b.text() === '重试')).toBe(true);
  expect(wrapper.text()).toContain('8700 情报流暂不可用');
});

it('triggers a collect run with projectId and emits refresh after it succeeds', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  await start();
  await wrapper.findAll('button').find((b: any) => b.text() === '采集一轮').trigger('click');
  await flushPromises();
  expect(post).toHaveBeenCalledWith('/intel-hub/collect', { project_id: 'prj_default', per: 15, import_after: true });
  await vi.advanceTimersByTimeAsync(2000);
  await flushPromises();
  expect(vi.mocked(api).mock.calls.some((call: any) => String(call[0]) === '/intel-hub/sync/sync_1')).toBe(true);
  expect(wrapper.emitted('refresh')).toBeTruthy();
  expect(wrapper.text()).toContain('采集完成');
});

// ---------------------------------------------------------------- 情报增强 v0.5.1

it('prefers title_zh and desc_zh for cards while keeping the original title as small text', async () => {
  libraryFixture.items = [
    {
      ...baseLibrary().items[0],
      id: 'doc_rss',
      kind: 'rss',
      title: 'US Navy tests laser weapon',
      title_zh: '美海军试射激光武器',
      snippet: 'The US Navy tested a new laser weapon at sea.',
      desc_zh: '美海军在海上试射新型激光武器，功率创纪录。',
    },
  ];
  await start();
  const card = wrapper.find('.ib-card');
  expect(card.find('.ib-card-title').text()).toBe('美海军试射激光武器');
  expect(card.find('.ib-card-origin').text()).toBe('US Navy tests laser weapon');
  expect(card.find('.ib-card-snippet').text()).toBe('美海军在海上试射新型激光武器，功率创纪录。');
  expect(card.text()).not.toContain('The US Navy tested');
});

it('renders at most three country and model tags per card and keeps untagged cards clean', async () => {
  libraryFixture.items = [
    {
      ...baseLibrary().items[0],
      id: 'doc_tagged',
      countries: ['美国', '日本', '韩国', '德国'],
      models: ['F-35', 'MQ-9', '福特号', '伯克级'],
    },
    { ...baseLibrary().items[0], id: 'doc_plain', title: '无标签条目', countries: [], models: [] },
  ];
  itemFixture = { ...baseItem(), version_id: 'ver_1', countries: ['美国'], models: ['F-35'] };
  await start();
  const cards = wrapper.findAll('.ib-card');
  expect(cards).toHaveLength(2);
  const geo = (card: any) => card.findAll('.ib-tag.geo').map((tag: any) => tag.text());
  const model = (card: any) => card.findAll('.ib-tag.model').map((tag: any) => tag.text());
  expect(geo(cards[0])).toEqual(['美国', '日本', '韩国']);
  expect(model(cards[0])).toEqual(['F-35', 'MQ-9', '福特号']);
  expect(geo(cards[1])).toHaveLength(0);
  expect(model(cards[1])).toHaveLength(0);

  await cards[0].trigger('click');
  await flushPromises();
  const drawer = wrapper.find('.ib-drawer');
  expect(geo(drawer)).toEqual(['美国']);
  expect(model(drawer)).toEqual(['F-35']);
});

it('posts translate with the rss batch body, disables while pending, then toasts and reloads', async () => {
  libraryFixture.stats.untranslated = 12;
  let release: (value: any) => void = () => {};
  const gate = new Promise((resolve) => { release = resolve; });
  vi.mocked(post).mockImplementation(async (path: string) => {
    if (path === '/intel-hub/library/translate') return gate as any;
    return {};
  });
  await start();
  const button = () => wrapper.get('[data-act="translate"]');
  expect(button().text()).toContain('翻译未译');
  expect(button().text()).toContain('12');
  expect(button().attributes('disabled')).toBeUndefined();

  await button().trigger('click');
  await flushPromises();
  expect(post).toHaveBeenCalledWith('/intel-hub/library/translate', { limit: 20, kind: 'rss' });
  expect(button().attributes('disabled')).toBeDefined();

  libraryFixture.stats.untranslated = 7;
  vi.mocked(api).mockClear();
  release({ translated: 5, failed: 0, skipped: 0, remaining: 7 });
  await flushPromises();
  expect(wrapper.text()).toContain('已翻译 5 条，剩 7 条');
  expect(calls().some(path => path.startsWith('/intel-hub/library?'))).toBe(true);
  expect(button().attributes('disabled')).toBeUndefined();
  expect(button().text()).toContain('7');
});

it('posts enrich with limit 800 and toasts the updated tag count', async () => {
  vi.mocked(post).mockImplementation(async (path: string) => {
    if (path === '/intel-hub/library/enrich') return { updated: 8, matched_8700: 3, extracted: 5, remaining: 2 };
    return {};
  });
  await start();
  const button = wrapper.get('[data-act="enrich"]');
  expect(button.text()).toContain('补标签');
  vi.mocked(api).mockClear();
  await button.trigger('click');
  await flushPromises();
  expect(post).toHaveBeenCalledWith('/intel-hub/library/enrich', { limit: 800 });
  expect(wrapper.text()).toContain('更新 8 条标签');
  expect(calls().some(path => path.startsWith('/intel-hub/library?'))).toBe(true);
});

it('creates evidence from the drawer excerpt with project, version, quote and note', async () => {
  const content = '详情正文：' + '美海军在海上试射新型激光武器，射程与功率均创纪录。'.repeat(8);
  itemFixture = { ...baseItem(), version_id: 'ver_1', content };
  await start();
  await wrapper.find('.ib-card').trigger('click');
  await flushPromises();

  const area = wrapper.find('.ib-evidence');
  expect(area.exists()).toBe(true);
  const box = area.get('textarea[aria-label="证据摘录"]');
  expect((box.element as HTMLTextAreaElement).value).toBe(content.slice(0, 160));

  const edited = content.slice(0, 88);
  await box.setValue(edited);
  vi.mocked(post).mockClear();
  await area.get('[data-act="evidence"]').trigger('click');
  await flushPromises();
  expect(post).toHaveBeenCalledWith('/evidence', {
    project_id: 'prj_default',
    version_id: 'ver_1',
    quote: edited,
    note: '情报流摘录',
  });
  expect(wrapper.text()).toContain('已建为证据');

  const onHash = vi.fn();
  window.addEventListener('hashchange', onHash);
  const previous = location.hash;
  try {
    await area.get('[data-act="evidence-goto"]').trigger('click');
    expect(location.hash).toBe('#library');
    expect(onHash).toHaveBeenCalled();
  } finally {
    window.removeEventListener('hashchange', onHash);
    location.hash = previous;
  }
});

it('disables the evidence button when the item has no version_id', async () => {
  itemFixture = { ...baseItem(), content: '没有版本编号的正文。' };
  await start();
  await wrapper.find('.ib-card').trigger('click');
  await flushPromises();
  expect(wrapper.find('.ib-evidence').text()).toContain('暂不能建证据');
  expect(wrapper.get('[data-act="evidence"]').attributes('disabled')).toBeDefined();
});

it('toggles board fullscreen through requestFullscreen and exitFullscreen', async () => {
  const request = vi.fn(async () => {});
  const exit = vi.fn(async () => {});
  const proto: any = HTMLElement.prototype;
  const hadRequest = Object.getOwnPropertyDescriptor(proto, 'requestFullscreen');
  const hadExit = Object.getOwnPropertyDescriptor(document, 'exitFullscreen');
  Object.defineProperty(proto, 'requestFullscreen', { configurable: true, writable: true, value: request });
  Object.defineProperty(document, 'exitFullscreen', { configurable: true, writable: true, value: exit });
  try {
    await start();
    const button = () => wrapper.get('[data-act="fullscreen"]');
    expect(button().attributes('disabled')).toBeUndefined();
    expect(button().text()).toBe('全屏');
    await button().trigger('click');
    await flushPromises();
    expect(request).toHaveBeenCalledTimes(1);
    expect(button().text()).toBe('退出全屏');
    await button().trigger('click');
    await flushPromises();
    expect(exit).toHaveBeenCalledTimes(1);
    expect(button().text()).toBe('全屏');
  } finally {
    if (hadRequest) Object.defineProperty(proto, 'requestFullscreen', hadRequest);
    else delete proto.requestFullscreen;
    if (hadExit) Object.defineProperty(document, 'exitFullscreen', hadExit);
    else delete (document as any).exitFullscreen;
  }
});

it('auto refreshes the library every 60 seconds until switched off or unmounted', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
  await start();
  const button = () => wrapper.get('[data-act="auto"]');
  expect(button().attributes('aria-pressed')).toBe('false');
  expect(vi.getTimerCount()).toBe(0);

  await button().trigger('click');
  expect(button().attributes('aria-pressed')).toBe('true');
  expect(vi.getTimerCount()).toBe(1);

  vi.mocked(api).mockClear();
  await vi.advanceTimersByTimeAsync(60000);
  await flushPromises();
  expect(calls().some(path => path.startsWith('/intel-hub/library?'))).toBe(true);

  vi.mocked(api).mockClear();
  await button().trigger('click');
  expect(button().attributes('aria-pressed')).toBe('false');
  expect(vi.getTimerCount()).toBe(0);
  await vi.advanceTimersByTimeAsync(120000);
  await flushPromises();
  expect(calls().some(path => path.startsWith('/intel-hub/library?'))).toBe(false);

  await button().trigger('click');
  expect(vi.getTimerCount()).toBe(1);
  wrapper.unmount();
  expect(vi.getTimerCount()).toBe(0);
  wrapper = null;
});
