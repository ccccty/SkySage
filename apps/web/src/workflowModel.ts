export type WorkflowKind = 'paper' | 'proposal' | 'patent' | 'intel' | 'simulation';
export type NodeState = 'pending' | 'running' | 'done' | 'skipped' | 'waiting' | 'failed' | 'interrupted';
export interface SourceExcerpt {
  source: string;
  document_id: string;
  title: string;
  version_id: string;
  location: string;
  excerpt: string;
}
export interface RunEvent {
  seq: number;
  node: string;
  state: NodeState;
  message: string;
  created_at: string;
  data: { metrics?: Record<string, unknown>; evidence?: SourceExcerpt[] };
}
export interface FlowNode { id: string; label: string; parents: string[] }
export interface FlowLayer { title: string; nodes: FlowNode[] }
export interface RunSummary {
  id: string;
  kind: WorkflowKind;
  task_kind: string;
  title: string;
  status: string;
  attempt: number;
  manuscript_id?: string;
  created_at: string;
  updated_at: string;
}
export interface RunDetail extends RunSummary {
  layers: FlowLayer[];
  events: RunEvent[];
  error: string;
  phase: string;
  frames_target: number | null;
  has_delivery: boolean;
}
export interface NodeView {
  state: NodeState;
  message: string;
  started_at: string;
  updated_at: string;
  metrics: Record<string, unknown>;
  evidence: SourceExcerpt[];
}

export const nodeLabels: Record<NodeState, string> = {
  pending: '未开始', done: '已完成', running: '执行中', skipped: '未使用',
  waiting: '待补充', failed: '有错误', interrupted: '已中断',
};
export const metricLabels: Record<string, [string, string]> = {
  candidate_documents: ['候选资料', '份'], search_leads: ['在线检索线索', '条'],
  evidence_count: ['原文片段', '段'], matched_documents: ['命中资料', '份'], coverage_percent: ['资料覆盖率', '%'],
  stages_done: ['已完成步骤', '步'], model_calls: ['模型调用', '次'], review_issues: ['检查问题', '项'],
  collected: ['采集条目', '条'], candidates: ['待导入条目', '条'], classified: ['含分类条目', '条'],
  clusters: ['事件簇', '个'], duplicates: ['重复条目', '条'], skipped: ['跳过条目', '条'],
  imported: ['新增入库', '条'], characters: ['正文长度', '字符'],
  frames: ['已写出帧', '帧'], frames_target: ['目标帧数', '帧'], modalities: ['生成模态', '路'],
  files: ['文件数', '个'], bytes: ['压缩包大小', 'B'],
};

export function nodeSnapshot(events: RunEvent[], status?: string): Record<string, NodeView> {
  const nodes: Record<string, NodeView> = {};
  for (const event of events) {
    const old = nodes[event.node];
    nodes[event.node] = {
      state: event.state,
      message: event.message,
      started_at: old?.started_at || event.created_at,
      updated_at: event.created_at,
      metrics: { ...old?.metrics, ...event.data.metrics },
      evidence: event.data.evidence ?? old?.evidence ?? [],
    };
  }
  const active = Object.values(nodes).filter(node => node.state === 'running');
  for (const node of active) {
    if (status === 'WAITING_INPUT') node.state = 'waiting';
    if (status === 'FAILED') node.state = active.length === 1 ? 'failed' : 'interrupted';
    if (status === 'CANCELED') node.state = 'interrupted';
  }
  return nodes;
}

export function compactMetrics(kind: WorkflowKind, nodes: Record<string, NodeView>, target: number | null) {
  if (kind === 'intel') {
    const value = (name: string) => Object.values(nodes).find(node => typeof node.metrics[name] === 'number')?.metrics[name];
    const count = typeof value('candidates') === 'number' ? Number(value('candidates')) : Number(value('collected'));
    const duplicates = value('duplicates');
    const ratio = count > 0 && typeof duplicates === 'number' ? (100 * duplicates / count).toFixed(1) : undefined;
    return [
      ['collected', value('collected'), '上游采集回执'], ['imported', value('imported'), '写入当前项目'],
      ['clusters', value('clusters'), '按原始事件簇编号'], ['duplicate_rate', ratio, '重复条目 ÷ 待导入条目'],
    ];
  }
  if (kind === 'simulation') {
    return Object.entries({ optical: 'RGB', sar: 'SAR', lidar: 'LiDAR', ir: '红外', radar: '雷达' })
      .filter(([id]) => nodes[id]).map(([id, name]) => {
        const measured = nodes.quality?.metrics.image_counts as Record<string, number> | undefined;
        const files = measured?.[id];
        const frameCount = typeof files === 'number' ? files : nodes[id]?.metrics.frames;
        return [name, typeof frameCount === 'number' && target ? `${frameCount} / ${target}` : frameCount,
          typeof files === 'number' ? '样本检查统计的文件数' : '引擎写帧回执'];
      });
  }
  const sourceCount = ['dsh', 'crawler', 'knowledge'].filter(id => nodes[id]?.state === 'done').length;
  const extract = nodes.extract?.metrics || {};
  return [
    ['sources', ['dsh','crawler','knowledge'].some(id => nodes[id]) ? `${sourceCount} / 3` : undefined, '显示实际使用的信源'],
    ['candidate_documents', extract.candidate_documents, '冻结到任务的资料版本'],
    ['evidence_count', extract.evidence_count, '带版本和字符定位'],
    ['coverage_percent', extract.coverage_percent, '抽取命中的资料 ÷ 候选资料'],
  ];
}
