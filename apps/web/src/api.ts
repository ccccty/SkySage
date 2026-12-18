export async function api<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' };
  const response = await fetch('/api/v1' + path, { ...options, headers: { ...headers, ...options.headers } });
  const data = await response.json();
  if (!response.ok) {
    const message = data.error?.message || (Array.isArray(data.detail) ? data.detail.map((x: any) => x.msg).join('；') : data.detail) || data.provider_statuses?.map((x: any) => x.message).join('；') || '请求失败';
    throw new Error(message);
  }
  return data;
}
export const post = (path: string, body: unknown = {}) => api(path, { method: 'POST', body: JSON.stringify(body) });
export const labels: Record<string, string> = { QUEUED: '等待执行', RUNNING: '执行中', SUCCEEDED: '已完成', FAILED: '失败', WAITING_INPUT: '等待配置', CANCELED: '已取消', CANCEL_REQUESTED: '正在取消', ready: '可使用', configured: '已配置', not_configured: '待配置', proposal: '项目书', paper: '论文', patent: '发明专利', intelligence: '情报简报', PREVIEWED: '预览已生成', GENERATED: '已生成', collect: '资料采集', 'source.collect': '信源采集', write: '主脑写作', export: '文档导出', simulate: '数据仿真' };
labels['legacy.import'] = '历史资料导入';
labels['writing.workflow'] = '分阶段写作';
labels['writing.autopilot'] = '技能式一键生成';
labels['portfolio.import'] = '已有成果复用';
labels['simulation.benchmark'] = '仿真性能检测';
labels['QUALITY_FAILED'] = '质检未通过';
export const label = (value: string) => labels[value] || value;
export const date = (value: string) => value ? new Date(value).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }) : '—';
export const size = (n: number) => n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`;

labels['writing.visuals']='图式生成';
labels['authoring.selftest']='图式环境自检';
