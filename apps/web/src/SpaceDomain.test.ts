import { mount, flushPromises } from '@vue/test-utils';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import SpaceDomain from './SpaceDomain.vue';
import { api, post } from './api';

vi.mock('./api', async () => {
  const actual = await vi.importActual<typeof import('./api')>('./api');
  return { ...actual, api: vi.fn(), post: vi.fn() };
});

const TOPIC_TITLES = [
  '近地轨道编目能力扩张',
  '在轨抵近与伴飞处置',
  '空间电子对抗演训',
  '商业遥感星座侦察潜力',
  '抗辐射器件与寿命保障',
  '反卫试验碎片环境效应',
  '发射测控与快速响应',
  '空间态势数据共享机制',
  '轨道碎片减缓与规则约束',
  '空间域感知同盟协作',
  '高轨目标监视与预警',
  '空间交通管理与避碰',
];

function baseOverview() {
  return {
    generated_at: '2026-12-08T00:30:00Z',
    totals: { documents: 240, space_documents: 100 },
    domains: [
      { code: 'SSA', name: '空间态势感知', count: 50, share: 0.5 },
      { code: 'SPT', name: '空间目标防护', count: 20, share: 0.2 },
      { code: 'CSW', name: '空间作战场域', count: 15, share: 0.15 },
      { code: 'ENB', name: '空间使能支撑', count: 10, share: 0.1 },
      { code: 'POL', name: '空间政策治理', count: 5, share: 0.05 },
    ],
    nodes: [
      { id: 'SSA-01', name: '空间目标编目', domain: 'SSA', domain_name: '空间态势感知', count: 12 },
      { id: 'SSA-02', name: '近地轨道监视', domain: 'SSA', domain_name: '空间态势感知', count: 9 },
      { id: 'SSA-03', name: '编目数据共享', domain: 'SSA', domain_name: '空间态势感知', count: 6 },
      { id: 'SPT-01', name: '在轨防护与规避', domain: 'SPT', domain_name: '空间目标防护', count: 8 },
      { id: 'SPT-02', name: '抗辐射加固', domain: 'SPT', domain_name: '空间目标防护', count: 5 },
      { id: 'CSW-01', name: '反卫试验记录', domain: 'CSW', domain_name: '空间作战场域', count: 7 },
      { id: 'CSW-02', name: '空间电子对抗', domain: 'CSW', domain_name: '空间作战场域', count: 4 },
      { id: 'ENB-01', name: '发射与测控', domain: 'ENB', domain_name: '空间使能支撑', count: 10 },
    ],
    sources: { space_feeds: 6, total: 14 },
    topics: TOPIC_TITLES.map((title, index) => ({
      id: 'tp-' + String(index + 1).padStart(2, '0'),
      title,
      node_ids: index < 3 ? ['SSA-01', 'SSA-02'] : ['SPT-01', 'CSW-01'],
      evidence_count: 12 - index,
    })),
  };
}

function baseTopics() {
  return {
    topics: [
      {
        id: 'tp-01',
        title: TOPIC_TITLES[0],
        question: ['近地轨道编目能力在 2026 年的扩张由哪些信源支撑'],
        node_ids: ['SSA-01', 'SSA-02'],
        keywords_zh: ['空间目标编目', '近地轨道'],
        keywords_en: ['space object catalog', 'LEO'],
        countries: ['美国', '中国'],
        outline: [{ title: '判断', points: ['编目规模与更新频率', '信源构成与差分'] }],
        indicators: ['编目目标总数', '重访周期'],
      },
    ],
  };
}

function baseEvidence() {
  return {
    topic: {
      id: 'tp-01',
      title: TOPIC_TITLES[0],
      question: ['近地轨道编目能力在 2026 年的扩张由哪些信源支撑'],
      node_ids: ['SSA-01', 'SSA-02'],
      keywords_zh: ['空间目标编目'],
      keywords_en: ['space object catalog'],
      countries: ['美国'],
      outline: [{ title: '判断', points: ['编目规模与更新频率'] }],
      indicators: ['编目目标总数'],
    },
    items: [
      {
        document_id: 'doc-space-1',
        title: '商业编目公司新增近地轨道跟踪站点',
        source: '天网·实时防务情报',
        published: '2026-11-28T03:00:00Z',
        space_domain: 'SSA',
        space_nodes: ['SSA-01', 'SSA-02'],
        summary: '新增两座光学跟踪站，编目目标数由 4.1 万条增至 4.6 万条。',
        url: 'https://example.invalid/space/1',
      },
      {
        document_id: 'doc-space-2',
        title: '编目数据共享协议扩容',
        source: '公开网页',
        published: '2026-11-20T03:00:00Z',
        space_domain: 'SSA',
        space_nodes: ['SSA-03'],
        summary: '共享目录由双周更新改为每日更新。',
        url: 'https://example.invalid/space/2',
      },
    ],
    counts: {
      by_node: [{ id: 'SSA-01', name: '空间目标编目', count: 2 }],
      by_country: [{ name: '美国', count: 2 }],
      by_month: [{ month: '2026-11', count: 2 }],
    },
  };
}

function baseTaxonomy() {
  return {
    domains: [
      { code: 'SSA', name: '空间态势感知', description: '覆盖编目、监视与预警的感知类条目' },
      { code: 'SPT', name: '空间目标防护', description: '覆盖在轨防护与抗毁的防护类条目' },
    ],
    nodes: [
      {
        id: 'SSA-01',
        domain: 'SSA',
        level2: '编目',
        name: '空间目标编目',
        boundary: '仅收录编目规模、更新频率与数据源变更；不含探测载荷技术参数',
        keywords_zh: ['空间目标编目', '目标目录'],
        keywords_en: ['space object catalog'],
        systems: ['SBSS'],
        intel_types: ['能力进展'],
        confusions: ['与 CSW-01 反卫试验区分：编目本身不含拦截'],
      },
    ],
  };
}

let wrapper: any;
let overviewFixture: any;

function calls(): string[] { return vi.mocked(api).mock.calls.map(call => String(call[0])); }

beforeEach(() => {
  overviewFixture = baseOverview();
  vi.mocked(api).mockImplementation(async (path: string) => {
    if (path.startsWith('/space/overview')) return structuredClone(overviewFixture);
    if (path === '/space/topics') return structuredClone(baseTopics());
    if (path.startsWith('/space/topics/') && path.includes('/evidence')) return structuredClone(baseEvidence());
    if (path === '/space/taxonomy') return structuredClone(baseTaxonomy());
    return {};
  });
  vi.mocked(post).mockResolvedValue({
    status: 'evidence_only',
    mode: 'evidence',
    manuscript_id: '',
    title: '近地轨道编目能力扩张 · 证据研判卡',
    body_preview: '证据 3 条，节点 SSA-01 命中 2 条。模型未配置，正文由证据摘要拼接。',
    evidence_count: 3,
    error: '',
  });
});

afterEach(() => {
  wrapper?.unmount();
  vi.clearAllMocks();
});

async function start() {
  wrapper = mount(SpaceDomain, { props: { projectId: 'prj_default' } });
  await flushPromises();
  return wrapper;
}

it('reads overview and topics on mount and renders the four KPI values', async () => {
  await start();
  expect(calls()).toContain('/space/overview?project_id=prj_default&hours=2160');
  expect(calls()).toContain('/space/topics');

  const cards = wrapper.findAll('.space-kpi-card');
  expect(cards).toHaveLength(4);
  expect(cards[0].text()).toContain('太空条目数');
  expect(cards[0].text()).toContain('100');
  expect(cards[1].text()).toContain('涉及节点数');
  expect(cards[1].text()).toContain('8');
  expect(cards[2].text()).toContain('航天信源数');
  expect(cards[2].text()).toContain('6');
  expect(cards[3].text()).toContain('专题数');
  expect(cards[3].text()).toContain('12');
});

it('renders five domain bars with backend counts and normalised shares', async () => {
  await start();
  const rows = wrapper.findAll('.space-domain-row');
  expect(rows).toHaveLength(5);

  expect(rows[0].text()).toContain('SSA');
  expect(rows[0].text()).toContain('空间态势感知');
  expect(rows[0].find('.space-domain-share').text()).toBe('50%');
  expect(rows[0].find('.space-domain-count').text()).toBe('50');
  expect((rows[0].find('.space-domain-track i').element as HTMLElement).style.width).toBe('50%');

  expect(rows[1].find('.space-domain-share').text()).toBe('20%');
  expect(rows[2].find('.space-domain-share').text()).toBe('15%');
  expect(rows[3].find('.space-domain-share').text()).toBe('10%');
  expect(rows[4].find('.space-domain-share').text()).toBe('5%');
  expect(rows[4].find('.space-domain-count').text()).toBe('5');
});

it('lists every node by domain and filters the table by id or name', async () => {
  await start();
  const tableRows = () => wrapper.findAll('.space-node-table tbody tr');
  expect(tableRows()).toHaveLength(8);
  expect(wrapper.findAll('.space-node-group')).toHaveLength(4);
  expect(tableRows()[0].text()).toContain('SSA-01');

  await wrapper.get('input[aria-label="搜索太空节点"]').setValue('spt');
  await flushPromises();
  expect(tableRows()).toHaveLength(2);
  expect(wrapper.findAll('.space-node-group')).toHaveLength(1);
  expect(tableRows()[0].text()).toContain('SPT-01');

  await wrapper.get('input[aria-label="搜索太空节点"]').setValue('编目');
  await flushPromises();
  expect(tableRows()).toHaveLength(2);
  expect(tableRows().map((row: any) => row.text()).join(' ')).toContain('SSA-03');
});

it('opens a topic, requests its evidence and renders the items', async () => {
  await start();
  const head = wrapper.findAll('.space-topic-head').find((node: any) => node.text().includes('tp-01'));
  expect(head).toBeTruthy();
  await head.trigger('click');
  await flushPromises();

  const evidenceCalls = calls().filter(path => path.includes('/evidence'));
  expect(evidenceCalls).toEqual(['/space/topics/tp-01/evidence?project_id=prj_default&limit=20']);

  const detail = wrapper.find('.space-topic-detail');
  expect(detail.exists()).toBe(true);
  expect(detail.text()).toContain('编目规模与更新频率');
  expect(detail.text()).toContain('编目目标总数');
  expect(detail.findAll('.space-evidence-item')).toHaveLength(2);
  expect(detail.text()).toContain('商业编目公司新增近地轨道跟踪站点');
  expect(detail.text()).toContain('每日更新');

  await head.trigger('click');
  await flushPromises();
  expect(wrapper.find('.space-topic-detail').exists()).toBe(false);
});

it('refreshes from the manual button and re-reads the open topic evidence', async () => {
  await start();
  await wrapper.findAll('.space-topic-head').find((node: any) => node.text().includes('tp-01')).trigger('click');
  await flushPromises();
  expect(calls().filter(path => path.includes('/evidence'))).toHaveLength(1);

  await wrapper.findAll('button').find((node: any) => node.text() === '手动刷新').trigger('click');
  await flushPromises();

  expect(calls().filter(path => path.startsWith('/space/overview'))).toHaveLength(2);
  expect(calls().filter(path => path.includes('/evidence'))).toHaveLength(2);
  expect(wrapper.findAll('.space-evidence-item')).toHaveLength(2);
  expect(wrapper.find('.space-topic-detail').exists()).toBe(true);
});

it('generates a judgement card and shows the evidence_only notice', async () => {
  await start();
  await wrapper.findAll('.space-topic-head').find((node: any) => node.text().includes('tp-01')).trigger('click');
  await flushPromises();

  await wrapper.findAll('button').find((node: any) => node.text() === '生成研判').trigger('click');
  await flushPromises();

  expect(post).toHaveBeenCalledWith('/space/topics/tp-01/run', { project_id: 'prj_default', publish: false });
  const result = wrapper.find('.space-run-result');
  expect(result.text()).toContain('模型未配置，已产出证据研判卡');
  expect(result.text()).toContain('引用证据 3 条');
  expect(result.find('pre').text()).toContain('正文由证据摘要拼接');
});

it('shows the manuscript id when the run returns a model manuscript', async () => {
  vi.mocked(post).mockResolvedValue({
    status: 'model',
    mode: 'model',
    manuscript_id: 'ms_space_001',
    title: '近地轨道编目能力扩张 · 研判稿',
    body_preview: '成稿正文',
    evidence_count: 3,
    error: '',
  });
  await start();
  await wrapper.findAll('.space-topic-head').find((node: any) => node.text().includes('tp-01')).trigger('click');
  await flushPromises();
  await wrapper.findAll('button').find((node: any) => node.text() === '生成研判').trigger('click');
  await flushPromises();

  const result = wrapper.find('.space-run-result');
  expect(result.text()).toContain('ms_space_001');
  expect(result.text()).toContain('近地轨道编目能力扩张 · 研判稿');
  expect(result.text()).not.toContain('模型未配置');
});

it('surfaces a backend error with the message and retries the load', async () => {
  vi.mocked(api).mockRejectedValue(new Error('采集库未就绪'));
  await start();
  const alert = wrapper.get('[role="alert"]');
  expect(alert.text()).toContain('采集库未就绪');
  expect(wrapper.findAll('.space-kpi-card')).toHaveLength(0);

  vi.mocked(api).mockImplementation(async (path: string) => {
    if (path.startsWith('/space/overview')) return structuredClone(overviewFixture);
    if (path === '/space/topics') return structuredClone(baseTopics());
    return {};
  });
  await wrapper.findAll('button').find((node: any) => node.text() === '重试').trigger('click');
  await flushPromises();

  expect(wrapper.find('[role="alert"]').exists()).toBe(false);
  expect(wrapper.findAll('.space-kpi-card')).toHaveLength(4);
  expect(calls().filter(path => path.startsWith('/space/overview'))).toHaveLength(2);
});

it('shows the collection entry when no space document is collected', async () => {
  overviewFixture = {
    generated_at: '2026-12-08T00:30:00Z',
    totals: { documents: 12, space_documents: 0 },
    domains: [],
    nodes: [],
    sources: { space_feeds: 0, total: 3 },
    topics: [],
  };
  await start();
  expect(wrapper.text()).toContain('尚未采集到太空条目');
  expect(wrapper.findAll('.space-domain-row')).toHaveLength(5);
  const links = wrapper.findAll('a').map((node: any) => node.attributes('href'));
  expect(links).toContain('#sources');
  expect(links).toContain('#intel-feed');
});

it('renders a loading skeleton before the first response arrives', async () => {
  vi.mocked(api).mockImplementation(() => new Promise(() => {}));
  wrapper = mount(SpaceDomain, { props: { projectId: 'prj_default' } });
  await flushPromises();
  expect(wrapper.find('.space-skeleton').exists()).toBe(true);
  expect(wrapper.findAll('.space-kpi-card')).toHaveLength(0);
});

it('loads the taxonomy only when the drawer is expanded', async () => {
  await start();
  expect(calls()).not.toContain('/space/taxonomy');
  expect(wrapper.find('.space-taxonomy-body').exists()).toBe(false);

  await wrapper.findAll('button').find((node: any) => node.text() === '展开词表').trigger('click');
  await flushPromises();
  expect(calls()).toContain('/space/taxonomy');

  const body = wrapper.find('.space-taxonomy-body');
  expect(body.text()).toContain('空间态势感知');
  expect(body.text()).toContain('空间目标编目');
  expect(body.text()).toContain('仅收录编目规模、更新频率与数据源变更');
  expect(body.text()).toContain('与 CSW-01 反卫试验区分');

  await wrapper.findAll('button').find((node: any) => node.text() === '收起词表').trigger('click');
  await flushPromises();
  expect(wrapper.find('.space-taxonomy-body').exists()).toBe(false);
  expect(calls().filter(path => path === '/space/taxonomy')).toHaveLength(1);
});
