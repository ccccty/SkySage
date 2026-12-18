export interface Project {
  id: string;
  name: string;
}
export interface IntelItem {
  id: string;
  project_id: string;
  version_id: string;
  title: string;
  original_title: string;
  snippet: string;
  kind: string;
  source: string;
  source_name?: string;
  topic: string;
  section: string;
  countries: string[];
  published_at: string;
  scheduled: boolean;
  imported_at: string;
  url: string;
}
export interface IntelDetail extends IntelItem {
  content: string;
  content_scope: string;
  summary_language: string;
  collected_at: string;
  run: { id: string; status: string; updated_at: string } | null;
  origin: { project_id: string; document_id: string } | null;
  crawler_record: { platform: string; item_id: string } | null;
}
export interface Edition {
  revision: number;
  published_at: string;
}
export interface Report extends Edition {
  manuscript_id: string;
  title: string;
  summary: string;
  topic: string;
  kind: string;
}
export interface ReportDetail extends Report {
  content: string;
  editions: Edition[];
  evidence: { id: string; quote: string; note: string; document_id: string; title: string; version_id: string; url: string }[];
  attachments: { id: string; formats: string[]; download_url: string; files: { name: string }[] }[];
}
export interface DatasetPreview {
  label: string;
  url: string;
}
export interface PortalDataset {
  id: string;
  job_id: string;
  name: string;
  scene: string;
  scene_label: string;
  frames: number;
  modalities: { key: string; label: string }[];
  status: string;
  seed: number | null;
  bytes: number;
  file_count: number;
  quality_passed: boolean;
  previews: DatasetPreview[];
  download_url: string;
  created_at: string;
}
export interface ResultPage<T> {
  items: T[];
  total: number;
  page: number;
  limit: number;
}
export type Facet = 'kind' | 'topic' | 'region' | 'source';
export interface SourceChannel {
  name: string;
  label: string;
  count: number;
  sources: number;
}
export interface TimelinePoint {
  day: string;
  count: number;
}
export interface IntelPage extends ResultPage<IntelItem> {
  facets: Record<Facet, { name: string; count: number }[]>;
  timeline?: TimelinePoint[];
  channel_mix?: SourceChannel[];
}
export const intelKinds: Record<string, string> = {
  intel: '情报资讯', rss: '订阅摘要', webpage: '公开网页', legacy_excerpt: '历史情报',
};
export const reportKinds: Record<string, string> = {
  proposal: '项目书', intelligence: '专题研判',
};
export function publishDate(value: string) {
  const parsed = new Date(value);
  if (!Number.isFinite(parsed.getTime())) return '—';
  return new Intl.DateTimeFormat('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit' }).format(parsed);
}

export interface DatasetTrack {
  key: string;
  label: string;
  dir: string;
  frames: number[];
  boxes: number[];
  count: number;
}
export interface FrameFact {
  frame: number;
  range_m: number | null;
  target_px: number | null;
  points: number | null;
  clutter: number | null;
  snr_db: number | null;
  detected: boolean | null;
}
export interface PortalDatasetDetail {
  id: string;
  job_id: string;
  name: string;
  scene: string;
  scene_label: string;
  status: string;
  created_at: string;
  frames: number;
  dt: number | null;
  fps: number | null;
  seed: number | null;
  bytes: number;
  file_count: number;
  quality_passed: boolean;
  quality: { passed: boolean; image_counts: Record<string, number>; labelled_frames: Record<string, number> };
  weather: { name: string; label: string; cloud_cover: number | null; visibility_m: number | null; rain_mmh: number | null; sun_elev_deg: number | null };
  interference: { enabled: boolean; label: string; events?: number };
  sensors: { radar_band?: string; ir_bands?: string[]; optical?: { fov_deg?: number | null; width?: number | null; height?: number | null } };
  tracks: DatasetTrack[];
  frame_facts: FrameFact[];
  download_url: string;
}
