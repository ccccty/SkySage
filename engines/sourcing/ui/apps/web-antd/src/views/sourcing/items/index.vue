<!-- 货源看板 · 商品明细 -->
<script lang="ts" setup>
import type { TableColumnsType, TablePaginationConfig } from 'ant-design-vue';

import type { Item, ItemSort } from '#/api/sourcing';

import { computed, onMounted, reactive, ref } from 'vue';

import {
  Button,
  Drawer,
  Empty,
  Image,
  Input,
  InputNumber,
  Select,
  Spin,
  Table,
  Tag,
} from 'ant-design-vue';

import { fetchItemDetail, fetchItems } from '#/api/sourcing';

import {
  formatDateTime,
  formatInt,
  formatMoney,
  openExternal,
  pickArea,
  xianyuItemUrl,
  xianyuSellerUrl,
} from '../format';

defineOptions({ name: 'SourcingItems' });

const loading = ref(false);
const loadFailed = ref(false);
const rows = ref<Item[]>([]);

const filters = reactive<{
  keyword: string;
  max_price?: number;
  min_price?: number;
  prov: string;
  sort: ItemSort;
}>({
  keyword: '',
  max_price: undefined,
  min_price: undefined,
  prov: '',
  sort: 'newest',
});

const sortOptions = [
  { label: '最新挂出', value: 'newest' },
  { label: '价格从低到高', value: 'price_asc' },
  { label: '价格从高到低', value: 'price_desc' },
  { label: '预估利润优先', value: 'margin_desc' },
];

const pagination = reactive<TablePaginationConfig>({
  current: 1,
  pageSize: 20,
  pageSizeOptions: ['20', '50', '100'],
  showSizeChanger: true,
  showTotal: (total: number) => `共 ${total} 条`,
  total: 0,
});

const columns: TableColumnsType = [
  { dataIndex: 'title', ellipsis: true, key: 'title', title: '标题' },
  { align: 'right', dataIndex: 'price', key: 'price', title: '价格', width: 108 },
  { key: 'area', title: '地区', width: 132 },
  { align: 'right', dataIndex: 'browse_cnt', key: 'browse_cnt', title: '浏览', width: 92 },
  { align: 'right', dataIndex: 'want_cnt', key: 'want_cnt', title: '想要', width: 92 },
  { key: 'seller', title: '卖家', width: 150 },
  { key: 'gmt_create', title: '挂出时间', width: 168 },
];

async function load() {
  loading.value = true;
  loadFailed.value = false;
  try {
    const result = await fetchItems({
      keyword: filters.keyword || undefined,
      max_price: filters.max_price,
      min_price: filters.min_price,
      page: pagination.current ?? 1,
      prov: filters.prov || undefined,
      size: pagination.pageSize ?? 20,
      sort: filters.sort,
    });
    rows.value = result.items;
    pagination.total = result.total;
  } catch {
    rows.value = [];
    pagination.total = 0;
    loadFailed.value = true;
  } finally {
    loading.value = false;
  }
}

function search() {
  pagination.current = 1;
  void load();
}

function reset() {
  filters.keyword = '';
  filters.prov = '';
  filters.min_price = undefined;
  filters.max_price = undefined;
  filters.sort = 'newest';
  pagination.current = 1;
  void load();
}

function handleTableChange(page: TablePaginationConfig) {
  pagination.current = page.current ?? 1;
  pagination.pageSize = page.pageSize ?? 20;
  void load();
}

/* ---------------- 详情抽屉 ---------------- */
const drawerOpen = ref(false);
const detailLoading = ref(false);
const activeItem = ref<Item | null>(null);
const detail = ref<Item | null>(null);

const currentItem = computed(() => detail.value ?? activeItem.value);
const pics = computed(() => currentItem.value?.pics ?? []);
const keywords = computed(() => currentItem.value?.keywords ?? []);
const riskFlags = computed(() => currentItem.value?.risk_flags ?? []);
const itemLink = computed(
  () => currentItem.value?.url || xianyuItemUrl(currentItem.value?.item_id),
);
const sellerLink = computed(
  () =>
    (currentItem.value as any)?.seller_url ||
    xianyuSellerUrl(currentItem.value?.seller_id),
);

/**
 * 卖家展示名：优先昵称；昵称为 null（后端标记无卖家）显示「—」；
 * 旧版后端未返回该字段时回退到 seller_id，避免整列空白。
 */
function sellerLabel(record?: Item | null): string {
  if (!record) {
    return '—';
  }
  const nickname = record.seller_nickname;
  if (nickname !== undefined) {
    return nickname.length > 0 ? nickname : '—';
  }
  return record.seller_id || '—';
}

async function openDetail(record: Item) {
  activeItem.value = record;
  detail.value = record;
  drawerOpen.value = true;
  detailLoading.value = true;
  try {
    const result: any = await fetchItemDetail(record.item_id);
    const payload = result?.item ?? result?.data ?? result;
    if (payload && typeof payload === 'object') {
      detail.value = { ...record, ...payload };
    }
  } catch {
    // 单条详情接口不可用时，退回列表数据渲染
  } finally {
    detailLoading.value = false;
  }
}

function customRow(record: Item) {
  return {
    onClick: () => openDetail(record),
    style: { cursor: 'pointer' },
  };
}

onMounted(load);
</script>

<template>
  <div class="si-page">
    <div class="si-head">
      <div>
        <div class="si-title">商品明细</div>
        <div class="si-sub">
          服务端分页 · 支持关键词 / 地区 / 价格区间筛选与价格排序
        </div>
      </div>
      <Button :loading="loading" @click="load">刷新</Button>
    </div>

    <div class="si-card si-filters">
      <Input
        v-model:value="filters.keyword"
        allow-clear
        placeholder="关键词，如：护理 / 美容院"
        style="width: 220px"
        @press-enter="search"
      />
      <Input
        v-model:value="filters.prov"
        allow-clear
        placeholder="省份，如：江苏"
        style="width: 140px"
        @press-enter="search"
      />
      <InputNumber
        v-model:value="filters.min_price"
        :min="0"
        placeholder="最低价"
        style="width: 120px"
      />
      <InputNumber
        v-model:value="filters.max_price"
        :min="0"
        placeholder="最高价"
        style="width: 120px"
      />
      <Select
        v-model:value="filters.sort"
        :options="sortOptions"
        style="width: 152px"
        @change="search"
      />
      <Button type="primary" @click="search">查询</Button>
      <Button @click="reset">重置</Button>
    </div>

    <div class="si-card">
      <Spin :spinning="loading">
        <Table
          :columns="columns"
          :custom-row="customRow"
          :data-source="rows"
          :pagination="pagination"
          :scroll="{ x: 1120 }"
          row-key="item_id"
          size="middle"
          @change="handleTableChange"
        >
          <template #emptyText>
            <Empty
              :image="Empty.PRESENTED_IMAGE_SIMPLE"
              :description="
                loadFailed
                  ? '加载失败，请确认后端服务已启动后重试'
                  : '没有符合条件的商品'
              "
            />
          </template>
          <template #bodyCell="{ column, record }">
            <template v-if="column.key === 'title'">
              <span class="si-title-cell">{{ record.title }}</span>
            </template>
            <template v-else-if="column.key === 'price'">
              <span class="si-price">{{ formatMoney(record.price) }}</span>
              <span
                v-if="record.original_price"
                class="si-origin-price"
                >{{ formatMoney(record.original_price) }}</span
              >
            </template>
            <template v-else-if="column.key === 'area'">
              {{ pickArea(record.prov, record.city) }}
            </template>
            <template v-else-if="column.key === 'browse_cnt'">
              {{ formatInt(record.browse_cnt) }}
            </template>
            <template v-else-if="column.key === 'want_cnt'">
              <span class="si-want">{{ formatInt(record.want_cnt) }}</span>
            </template>
            <template v-else-if="column.key === 'seller'">
              <a
                v-if="record.seller_id"
                :title="`打开卖家主页：${sellerLabel(record)}`"
                class="si-seller-link"
                @click.stop="openExternal(xianyuSellerUrl(record.seller_id))"
              >
                {{ sellerLabel(record) }}
              </a>
              <span v-else class="si-detail-muted">—</span>
            </template>
            <template v-else-if="column.key === 'gmt_create'">
              <span class="si-mono si-time">{{
                formatDateTime(record.gmt_create)
              }}</span>
            </template>
          </template>
        </Table>
      </Spin>
    </div>

    <Drawer
      v-model:open="drawerOpen"
      :title="currentItem?.title || '商品详情'"
      destroy-on-close
      placement="right"
      :width="580"
    >
      <Spin :spinning="detailLoading">
        <div v-if="currentItem" class="si-detail">
          <div class="si-detail-price">
            <span class="si-detail-now">{{ formatMoney(currentItem.price) }}</span>
            <span
              v-if="currentItem.original_price"
              class="si-detail-origin"
              >原价 {{ formatMoney(currentItem.original_price) }}</span
            >
          </div>

          <div class="si-detail-grid">
            <div class="si-detail-item">
              <span class="si-detail-label">地区</span>
              <span>{{ pickArea(currentItem.prov, currentItem.city) }}</span>
            </div>
            <div class="si-detail-item">
              <span class="si-detail-label">浏览</span>
              <span>{{ formatInt(currentItem.browse_cnt) }}</span>
            </div>
            <div class="si-detail-item">
              <span class="si-detail-label">想要</span>
              <span>{{ formatInt(currentItem.want_cnt) }}</span>
            </div>
            <div class="si-detail-item">
              <span class="si-detail-label">挂出时间</span>
              <span>{{ formatDateTime(currentItem.gmt_create) }}</span>
            </div>
            <div class="si-detail-item">
              <span class="si-detail-label">卖家</span>
              <span>{{ sellerLabel(currentItem) }}</span>
            </div>
            <div class="si-detail-item">
              <span class="si-detail-label">商品 ID</span>
              <span class="si-mono">{{ currentItem.item_id }}</span>
            </div>
          </div>

          <div class="si-detail-block">
            <div class="si-detail-block-title">风险旗标</div>
            <div v-if="riskFlags.length > 0" class="si-tags">
              <Tag v-for="flag in riskFlags" :key="flag" color="red">
                {{ flag }}
              </Tag>
            </div>
            <div v-else class="si-detail-muted">暂无风险旗标</div>
          </div>

          <div class="si-detail-block">
            <div class="si-detail-block-title">商品描述</div>
            <div v-if="currentItem.desc" class="si-desc">
              {{ currentItem.desc }}
            </div>
            <div v-else class="si-detail-muted">无描述</div>
          </div>

          <div class="si-detail-block">
            <div class="si-detail-block-title">商品图片</div>
            <div v-if="pics.length > 0" class="si-pics">
              <Image.PreviewGroup>
                <Image
                  v-for="(pic, index) in pics"
                  :key="index"
                  :height="92"
                  :src="pic"
                  :width="92"
                  class="si-pic"
                />
              </Image.PreviewGroup>
            </div>
            <div v-else class="si-detail-muted">无图片</div>
          </div>

          <div v-if="keywords.length > 0" class="si-detail-block">
            <div class="si-detail-block-title">关键词</div>
            <div class="si-tags">
              <Tag v-for="word in keywords" :key="word">{{ word }}</Tag>
            </div>
          </div>

          <div class="si-detail-actions">
            <Button type="primary" @click="openExternal(itemLink)">
              打开闲鱼原帖
            </Button>
            <Button @click="openExternal(sellerLink)">查看卖家</Button>
          </div>
        </div>
        <Empty
          v-else
          :image="Empty.PRESENTED_IMAGE_SIMPLE"
          description="暂无商品数据"
        />
      </Spin>
    </Drawer>
  </div>
</template>

<style scoped>
.si-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px;
}

.si-head {
  align-items: flex-end;
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  justify-content: space-between;
}

.si-title {
  color: #e2e8f0;
  font-size: 18px;
  font-weight: 600;
}

.si-sub {
  color: #7c8ca3;
  font-size: 12px;
  margin-top: 4px;
}

.si-card {
  background:
    linear-gradient(160deg, rgba(17, 24, 39, 0.96), rgba(9, 13, 21, 0.96));
  border: 1px solid rgba(148, 163, 184, 0.16);
  border-radius: 10px;
  padding: 12px 14px;
}

.si-filters {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.si-title-cell {
  color: #e2e8f0;
}

.si-price {
  color: #fbbf24;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-weight: 600;
}

.si-origin-price {
  color: #64748b;
  font-size: 12px;
  margin-left: 6px;
  text-decoration: line-through;
}

.si-want {
  color: #34d399;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

.si-mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
}

.si-seller-link {
  color: #60a5fa;
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  vertical-align: bottom;
  white-space: nowrap;
}

.si-seller-link:hover {
  color: #93c5fd;
  text-decoration: underline;
}

.si-time {
  color: #94a3b8;
}

.si-detail {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.si-detail-price {
  align-items: baseline;
  display: flex;
  gap: 10px;
}

.si-detail-now {
  color: #fbbf24;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 26px;
  font-weight: 700;
}

.si-detail-origin {
  color: #64748b;
  font-size: 12px;
  text-decoration: line-through;
}

.si-detail-grid {
  display: grid;
  gap: 8px 12px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.si-detail-item {
  color: #cbd5e1;
  display: flex;
  font-size: 13px;
  gap: 8px;
}

.si-detail-label {
  color: #64748b;
  flex: 0 0 64px;
}

.si-detail-block-title {
  color: #94a3b8;
  font-size: 12px;
  letter-spacing: 0.5px;
  margin-bottom: 6px;
}

.si-detail-muted {
  color: #64748b;
  font-size: 12px;
}

.si-desc {
  color: #cbd5e1;
  font-size: 13px;
  line-height: 1.7;
  max-height: 220px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-word;
}

.si-pics {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.si-pic {
  border-radius: 6px;
  object-fit: cover;
}

.si-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.si-detail-actions {
  border-top: 1px solid rgba(148, 163, 184, 0.16);
  display: flex;
  gap: 8px;
  padding-top: 14px;
}
</style>
