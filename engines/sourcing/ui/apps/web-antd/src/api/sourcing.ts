import { useAppConfig } from '@vben/hooks';
import { RequestClient } from '@vben/request';

import { message } from 'ant-design-vue';

const { apiURL } = useAppConfig(import.meta.env, import.meta.env.PROD);

/** 后端接口前缀，契约见 sourcing/docs/API_CONTRACT.md */
const API_PREFIX = '/v1';

export interface PriceBand {
  band: string;
  count: number;
}

export interface RegionStat {
  prov: string;
  count: number;
  avg_price?: null | number;
  median?: null | number;
  p25?: null | number;
  p75?: null | number;
}

export interface DailyStat {
  date: string;
  new_items: number;
}

export interface BoardOverview {
  platform: string;
  total_items: number;
  new_items_7d: number;
  total_sellers: number;
  median_price?: null | number;
  avg_price?: null | number;
  price_bands: PriceBand[];
  regions: RegionStat[];
  daily: DailyStat[];
  updated_at?: null | string;
}

export interface Item {
  item_id: string;
  platform?: string;
  title: string;
  price?: null | number;
  original_price?: null | number;
  desc?: null | string;
  url?: null | string;
  seller_id?: null | string;
  seller_nickname?: null | string;
  seller_url?: null | string;
  prov?: null | string;
  city?: null | string;
  browse_cnt?: null | number;
  want_cnt?: null | number;
  gmt_create?: null | string;
  first_seen?: null | string;
  last_seen?: null | string;
  pics?: string[];
  category_id?: null | string;
  keywords?: string[];
  risk_flags?: string[];
}

export interface PagedItems {
  total: number;
  page: number;
  size: number;
  items: Item[];
}

export interface Seller {
  seller_id: string;
  platform?: string;
  nickname?: null | string;
  prov?: null | string;
  city?: null | string;
  good_rate?: null | number;
  sold_cnt?: null | number;
  join_years?: null | number;
  item_count?: null | number;
  avg_price?: null | number;
  url?: null | string;
}

export interface PagedSellers {
  total: number;
  page: number;
  size: number;
  sellers: Seller[];
}

export interface Opportunity {
  item_id: string;
  title: string;
  price?: null | number;
  est_resale?: null | number;
  margin?: null | number;
  margin_rate?: null | number;
  prov?: null | string;
  city?: null | string;
  seller_url?: null | string;
  item_url?: null | string;
  risk_flags?: string[];
  score?: null | number;
}

export type ItemSort = 'margin_desc' | 'newest' | 'price_asc' | 'price_desc';
export type SellerSort =
  | 'avg_price_desc'
  | 'good_rate_desc'
  | 'item_count_desc';

export interface ItemQuery {
  city?: string;
  keyword?: string;
  max_price?: number;
  min_price?: number;
  page?: number;
  platform?: string;
  prov?: string;
  size?: number;
  sort?: ItemSort | string;
}

export interface SellerQuery {
  page?: number;
  platform?: string;
  prov?: string;
  size?: number;
  sort?: SellerSort | string;
}

export interface RequestOptions {
  /** 静默请求：失败时不弹出全局错误提示 */
  silent?: boolean;
}

function cleanParams(params?: Record<string, any>) {
  const result: Record<string, any> = {};
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== '' && value !== null && value !== undefined) {
      result[key] = value;
    }
  }
  return result;
}

function resolveErrorMessage(error: any): string {
  const data = error?.response?.data;
  const detail = data?.detail;
  if (typeof detail === 'string' && detail) {
    return detail;
  }
  if (detail && typeof detail === 'object') {
    const text = detail.message ?? detail.code;
    if (text) {
      return String(text);
    }
  }
  if (data?.message) {
    return String(data.message);
  }
  const status = error?.response?.status;
  if (!status && (error?.code === 'ERR_NETWORK' || String(error?.message ?? '').includes('Network Error'))) {
    return '无法连接后端服务（http://127.0.0.1:8700），请确认服务已启动';
  }
  if (status) {
    return `接口请求失败（HTTP ${status}）`;
  }
  return '接口请求失败';
}

function createSourcingClient() {
  const client = new RequestClient({
    baseURL: apiURL,
    responseReturn: 'body',
    timeout: 20_000,
  });

  // 后端返回裸 JSON（无 code/data 信封），这里直接取响应体
  client.addResponseInterceptor({
    fulfilled: (response: any) => (response && 'data' in response ? response.data : response),
  });

  client.addResponseInterceptor({
    rejected: (error: any) => {
      if (!error?.config?.silent) {
        message.error(resolveErrorMessage(error));
      }
      return Promise.reject(error);
    },
  });

  return client;
}

export const sourcingClient = createSourcingClient();

function withSilent(options?: RequestOptions) {
  return options?.silent ? { silent: true } : {};
}

/** 看板总览：KPI + 价格带 + 地区分布 + 每日新增 */
export async function fetchBoardOverview(
  params: { days?: number; platform?: string } = {},
  options?: RequestOptions,
): Promise<BoardOverview> {
  const result = await sourcingClient.get<BoardOverview>(
    `${API_PREFIX}/board/overview`,
    {
      params: cleanParams({
        days: params.days,
        platform: params.platform ?? 'xianyu',
      }),
      ...withSilent(options),
    },
  );
  return {
    ...result,
    daily: result?.daily ?? [],
    price_bands: result?.price_bands ?? [],
    regions: result?.regions ?? [],
  };
}

/** 商品分页表 */
export async function fetchItems(
  query: ItemQuery = {},
  options?: RequestOptions,
): Promise<PagedItems> {
  const result = await sourcingClient.get<any>(`${API_PREFIX}/items`, {
    params: cleanParams({ platform: 'xianyu', ...query }),
    ...withSilent(options),
  });
  const items: Item[] = Array.isArray(result) ? result : (result?.items ?? []);
  return {
    items,
    page: Number(result?.page ?? query.page ?? 1),
    size: Number(result?.size ?? query.size ?? 20),
    total: Number(result?.total ?? items.length),
  };
}

/** 商品详情（单条） */
export async function fetchItemDetail(
  itemId: string,
  platform = 'xianyu',
): Promise<Item> {
  return sourcingClient.get<Item>(
    `${API_PREFIX}/${platform}/item/${encodeURIComponent(itemId)}`,
    { silent: true } as any,
  );
}

/** 卖家分页表 */
export async function fetchSellers(
  query: SellerQuery = {},
  options?: RequestOptions,
): Promise<PagedSellers> {
  const result = await sourcingClient.get<any>(`${API_PREFIX}/sellers`, {
    params: cleanParams({ platform: 'xianyu', ...query }),
    ...withSilent(options),
  });
  const sellers: Seller[] = Array.isArray(result)
    ? result
    : (result?.sellers ?? []);
  return {
    page: Number(result?.page ?? query.page ?? 1),
    sellers,
    size: Number(result?.size ?? query.size ?? 20),
    total: Number(result?.total ?? sellers.length),
  };
}

/** 机会榜 */
export async function fetchOpportunities(
  limit = 20,
  options?: RequestOptions,
): Promise<Opportunity[]> {
  const result = await sourcingClient.get<any>(`${API_PREFIX}/opportunities`, {
    params: { limit },
    ...withSilent(options),
  });
  const rows: Opportunity[] = Array.isArray(result)
    ? result
    : (result?.items ?? []);
  return [...rows].sort((a, b) => Number(b?.score ?? 0) - Number(a?.score ?? 0));
}
