/** 货源看板通用格式化与跳转工具 */

const EMPTY = '—';

function isNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

export function formatInt(value?: null | number): string {
  if (!isNumber(value)) {
    return EMPTY;
  }
  return new Intl.NumberFormat('zh-CN').format(Math.round(value));
}

export function formatMoney(value?: null | number, digits = 0): string {
  if (!isNumber(value)) {
    return EMPTY;
  }
  return `¥${value.toLocaleString('zh-CN', {
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  })}`;
}

export function formatPercent(value?: null | number, digits = 1): string {
  if (!isNumber(value)) {
    return EMPTY;
  }
  return `${(value * 100).toFixed(digits)}%`;
}

export function formatScore(value?: null | number): string {
  if (!isNumber(value)) {
    return EMPTY;
  }
  return value.toFixed(2);
}

function pad(num: number): string {
  return String(num).padStart(2, '0');
}

export function formatDateTime(value?: null | string): string {
  if (!value) {
    return EMPTY;
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return String(value);
  }
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(
    date.getDate(),
  )} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function formatDate(value?: null | string): string {
  if (!value) {
    return EMPTY;
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return String(value);
  }
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function pickArea(
  prov?: null | string,
  city?: null | string,
): string {
  const parts = [prov, city].filter((part) => part && part !== '未知');
  return parts.length > 0 ? parts.join(' · ') : EMPTY;
}

/** 闲鱼商品详情地址（无 url 字段时按 item_id 拼接） */
export function xianyuItemUrl(itemId?: null | string): string {
  return itemId ? `https://www.goofish.com/item?id=${itemId}` : '';
}

/** 闲鱼卖家主页地址（无 url 字段时按 seller_id 拼接） */
export function xianyuSellerUrl(sellerId?: null | string): string {
  return sellerId
    ? `https://www.goofish.com/personal?userId=${sellerId}`
    : '';
}

/** 新窗口打开外部链接 */
export function openExternal(url?: null | string): void {
  if (!url) {
    return;
  }
  window.open(url, '_blank', 'noopener,noreferrer');
}

export function scoreTone(score?: null | number): 'high' | 'mid' | 'low' {
  if (!isNumber(score)) {
    return 'low';
  }
  if (score >= 0.7) {
    return 'high';
  }
  if (score >= 0.4) {
    return 'mid';
  }
  return 'low';
}
