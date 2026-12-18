import { mount, flushPromises } from '@vue/test-utils';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import IntelMap from './IntelMap.vue';
import { api, post } from './api';

vi.mock('maplibre-gl', () => {
  class StubMap {
    on() { return this; }
    once() { return this; }
    setProjection() {}
    setStyle() {}
    setPadding() {}
    resize() {}
    flyTo() {}
    easeTo() {}
    project() { return { x: 0, y: 0 }; }
    getZoom() { return 1.2; }
    getCanvas() { return document.createElement('canvas'); }
    getSource() { return undefined; }
    addSource() {}
    addLayer() {}
    isStyleLoaded() { return true; }
    remove() {}
  }
  class StubMarker {
    setLngLat() { return this; }
    addTo() { return this; }
    remove() {}
    getElement() { return document.createElement('div'); }
  }
  return { default: { Map: StubMap, Marker: StubMarker }, Map: StubMap, Marker: StubMarker };
});

vi.mock('./api', async () => {
  const actual = await vi.importActual<typeof import('./api')>('./api');
  return { ...actual, api: vi.fn(), post: vi.fn() };
});

let wrapper: any;
let geoFixture: any;
let searchFixture: any;
let itemFixture: any;

function baseGeo() {
  return {
    scope: 'library',
    online: true,
    points: [
      {
        country: '美国',
        en: 'United States',
        iso2: 'US',
        lat: 38.9,
        lng: -77.04,
        count: 2,
        models: [{ name: 'F-35', count: 2 }],
        latest: '2026-11-20T02:00:00Z',
        items: [
          {
            id: 'doc1',
            title: 'US Navy tests laser',
            snippet: 'The US Navy tested a laser weapon at sea.',
            url: 'https://x/1',
            source: 's',
            time: '2026-11-20T02:00:00Z',
            models: ['F-35'],
            kind: 'intel',
          },
        ],
      },
      {
        country: '中国',
        en: 'China',
        iso2: 'CN',
        lat: 39.9,
        lng: 116.4,
        count: 1,
        models: [{ name: '歼-20', count: 1 }],
        latest: '2026-11-19T02:00:00Z',
        items: [
          {
            id: 'doc2',
            title: 'PLA drills',
            snippet: 'PLA holds a large drill.',
            url: 'https://x/2',
            source: 'r',
            time: '2026-11-19T02:00:00Z',
            models: ['歼-20'],
            kind: 'intel',
          },
        ],
      },
    ],
    matched: 3,
    unmatched: 0,
    total: 3,
    hours: 720,
  };
}
function baseSearch() {
  return {
    scope: 'search',
    status: 'success',
    online: true,
    points: [
      {
        country: '日本',
        en: 'Japan',
        iso2: 'JP',
        lat: 35.68,
        lng: 139.69,
        count: 5,
        models: [{ name: 'F-2', count: 5 }],
        latest: '2026-11-20T03:00:00Z',
        items: [
          {
            id: 'j1',
            title: 'Japan F-2 upgrade',
            snippet: 'Japan upgrades the F-2 fleet.',
            url: 'https://x/j1',
            source: 'j',
            time: '2026-11-20T03:00:00Z',
            models: ['F-2'],
            kind: 'intel',
          },
        ],
      },
    ],
    matched: 5,
    unmatched: 0,
    total: 5,
  };
}
function baseItem() {
  return {
    id: 'doc1',
    title: 'US Navy tests laser',
    content: 'The US Navy tested a laser weapon at sea.',
    url: 'https://x/1',
    source: 's',
    published_at: '2026-11-20T02:00:00Z',
  };
}

function calls(): string[] {
  return vi.mocked(api).mock.calls.map((call: any) => String(call[0]));
}

beforeEach(() => {
  geoFixture = baseGeo();
  searchFixture = baseSearch();
  itemFixture = baseItem();
  vi.mocked(api).mockImplementation(async (path: string) => {
    if (path.startsWith('/intel-hub/map/geo')) return structuredClone(geoFixture);
    if (path.startsWith('/intel-hub/library/item/')) return structuredClone(itemFixture);
    return [];
  });
  vi.mocked(post).mockImplementation(async (path: string) => {
    if (path === '/intel-hub/map/search') return structuredClone(searchFixture);
    return {};
  });
});
afterEach(() => {
  wrapper?.unmount();
  vi.useRealTimers();
  vi.clearAllMocks();
});

async function start() {
  wrapper = mount(IntelMap, { props: { projectId: 'prj_default' } });
  await flushPromises();
  return wrapper;
}

it('loads the library geo scope on mount and renders a country with its count', async () => {
  await start();
  const geoCalls = calls().filter((p) => p.startsWith('/intel-hub/map/geo'));
  expect(geoCalls).toHaveLength(1);
  expect(geoCalls[0]).toContain('scope=library');
  expect(geoCalls[0]).toContain('hours=720');
  expect(geoCalls[0]).toContain('project_id=prj_default');

  expect(wrapper.text()).toContain('美国');
  const rankItem = wrapper.findAll('.imap-rank-item').find((b: any) => b.text().includes('美国'));
  expect(rankItem).toBeTruthy();
  expect(rankItem.text()).toContain('2');
});

it('posts map/search from the online search tab and renders the returned points', async () => {
  await start();
  await wrapper.findAll('button').find((b: any) => b.text() === '在线检索').trigger('click');
  await flushPromises();

  await wrapper.get('input[aria-label="检索关键词"]').setValue('激光武器');
  await wrapper.findAll('button').find((b: any) => b.text() === '检索').trigger('click');
  await flushPromises();

  expect(post).toHaveBeenCalledWith('/intel-hub/map/search', {
    query: '激光武器',
    sources: ['local_index', 'deepseek_web', 'external_kb'],
    top_k: 30,
    project_id: 'prj_default',
  });
  expect(wrapper.text()).toContain('日本');
  expect(wrapper.text()).toContain('检索完成 · 5 条');
});

it('shows a selected country with items and opens the intel item drawer', async () => {
  await start();
  // 第一个国别（美国）在挂载后被自动选中，详情面板即展示其条目。
  expect(wrapper.find('.imap-detail').text()).toContain('美国');
  expect(wrapper.find('.imap-detail').text()).toContain('US Navy tests laser');

  // 点击左侧排行的另一个国家。
  await wrapper.findAll('.imap-rank-item').find((b: any) => b.text().includes('中国')).trigger('click');
  await flushPromises();
  expect(wrapper.find('.imap-detail').text()).toContain('中国');
  expect(wrapper.find('.imap-detail').text()).toContain('PLA drills');

  // 回到美国，点击 kind 为 intel 的条目打开抽屉。
  await wrapper.findAll('.imap-rank-item').find((b: any) => b.text().includes('美国')).trigger('click');
  await flushPromises();
  await wrapper.findAll('.imap-item').find((b: any) => b.text().includes('US Navy tests laser')).trigger('click');
  await flushPromises();

  expect(calls()).toContain('/intel-hub/library/item/doc1');
  const drawer = wrapper.find('.imap-drawer');
  expect(drawer.exists()).toBe(true);
  expect(drawer.text()).toContain('US Navy tests laser');
  expect(drawer.text()).toContain('The US Navy tested a laser weapon at sea.');
});

it('defaults to satellite imagery and asks for a tianditu key before switching to it', async () => {
  localStorage.removeItem('tq-basemap');
  localStorage.removeItem('tq-tianditu-tk');
  await start();
  const select = wrapper.get('select[aria-label="地图底图"]');
  expect((select.element as HTMLSelectElement).value).toBe('imagery');

  await select.setValue('tianditu');
  await flushPromises();
  expect(wrapper.find('.imap-tk-input').exists()).toBe(true);
  expect(wrapper.text()).toContain('天地图影像需要密钥');

  await select.setValue('local');
  await flushPromises();
  expect((wrapper.get('select[aria-label="地图底图"]').element as HTMLSelectElement).value).toBe('local');
  expect(localStorage.getItem('tq-basemap')).toBe('local');
});
