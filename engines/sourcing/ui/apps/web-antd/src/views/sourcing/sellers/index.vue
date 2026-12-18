<!-- 货源看板 · 卖家排行 -->
<script lang="ts" setup>
import type { TableColumnsType, TablePaginationConfig } from 'ant-design-vue';

import type { Seller, SellerSort } from '#/api/sourcing';

import { onMounted, reactive, ref } from 'vue';

import {
  AutoComplete,
  Button,
  Empty,
  Select,
  Spin,
  Table,
  Tag,
} from 'ant-design-vue';

import { fetchBoardOverview, fetchSellers } from '#/api/sourcing';

import {
  formatInt,
  formatMoney,
  formatPercent,
  openExternal,
  pickArea,
  xianyuSellerUrl,
} from '../format';

defineOptions({ name: 'SourcingSellers' });

const loading = ref(false);
const loadFailed = ref(false);
const rows = ref<Seller[]>([]);
const provOptions = ref<{ label: string; value: string }[]>([]);

const filters = reactive<{ prov: string; sort: SellerSort }>({
  prov: '',
  sort: 'item_count_desc',
});

const sortOptions = [
  { label: '在售数最多', value: 'item_count_desc' },
  { label: '均价最高', value: 'avg_price_desc' },
  { label: '好评率最高', value: 'good_rate_desc' },
];

const pagination = reactive<TablePaginationConfig>({
  current: 1,
  pageSize: 20,
  pageSizeOptions: ['20', '50', '100'],
  showSizeChanger: true,
  showTotal: (total: number) => `共 ${total} 位卖家`,
  total: 0,
});

const columns: TableColumnsType = [
  { dataIndex: 'nickname', ellipsis: true, key: 'nickname', title: '昵称' },
  { key: 'area', title: '地区', width: 150 },
  { align: 'right', key: 'good_rate', title: '好评率', width: 110 },
  { align: 'right', dataIndex: 'sold_cnt', key: 'sold_cnt', title: '销量', width: 100 },
  { align: 'right', dataIndex: 'item_count', key: 'item_count', title: '在售数', width: 100 },
  { align: 'right', dataIndex: 'avg_price', key: 'avg_price', title: '均价', width: 110 },
  { key: 'action', title: '操作', width: 108 },
];

async function load() {
  loading.value = true;
  loadFailed.value = false;
  try {
    const result = await fetchSellers({
      page: pagination.current ?? 1,
      prov: filters.prov || undefined,
      size: pagination.pageSize ?? 20,
      sort: filters.sort,
    });
    rows.value = result.sellers;
    pagination.total = result.total;
  } catch {
    rows.value = [];
    pagination.total = 0;
    loadFailed.value = true;
  } finally {
    loading.value = false;
  }
}

async function loadProvOptions() {
  try {
    const overview = await fetchBoardOverview({}, { silent: true });
    provOptions.value = (overview.regions ?? [])
      .filter((region) => region.prov)
      .sort((a, b) => (b.count ?? 0) - (a.count ?? 0))
      .map((region) => ({
        label: `${region.prov}（${region.count}）`,
        value: region.prov,
      }));
  } catch {
    provOptions.value = [];
  }
}

function search() {
  pagination.current = 1;
  void load();
}

function reset() {
  filters.prov = '';
  filters.sort = 'item_count_desc';
  pagination.current = 1;
  void load();
}

function handleTableChange(page: TablePaginationConfig) {
  pagination.current = page.current ?? 1;
  pagination.pageSize = page.pageSize ?? 20;
  void load();
}

function sellerLink(record: Seller) {
  return record.url || xianyuSellerUrl(record.seller_id);
}

function customRow(record: Seller) {
  return {
    onClick: () => openExternal(sellerLink(record)),
    style: { cursor: 'pointer' },
  };
}

onMounted(() => {
  void loadProvOptions();
  void load();
});
</script>

<template>
  <div class="ss-page">
    <div class="ss-head">
      <div>
        <div class="ss-title">卖家排行</div>
        <div class="ss-sub">
          按省份筛选 · 点击行打开卖家闲鱼主页
        </div>
      </div>
      <Button :loading="loading" @click="load">刷新</Button>
    </div>

    <div class="ss-card ss-filters">
      <AutoComplete
        v-model:value="filters.prov"
        :options="provOptions"
        allow-clear
        placeholder="选择或输入省份"
        style="width: 200px"
        @select="search"
      />
      <Select
        v-model:value="filters.sort"
        :options="sortOptions"
        style="width: 160px"
        @change="search"
      />
      <Button type="primary" @click="search">查询</Button>
      <Button @click="reset">重置</Button>
    </div>

    <div class="ss-card">
      <Spin :spinning="loading">
        <Table
          :columns="columns"
          :custom-row="customRow"
          :data-source="rows"
          :pagination="pagination"
          :scroll="{ x: 900 }"
          row-key="seller_id"
          size="middle"
          @change="handleTableChange"
        >
          <template #emptyText>
            <Empty
              :image="Empty.PRESENTED_IMAGE_SIMPLE"
              :description="
                loadFailed
                  ? '加载失败，请确认后端服务已启动后重试'
                  : '没有符合条件的卖家'
              "
            />
          </template>
          <template #bodyCell="{ column, record }">
            <template v-if="column.key === 'nickname'">
              <span class="ss-nick">{{ record.nickname || '未命名卖家' }}</span>
            </template>
            <template v-else-if="column.key === 'area'">
              {{ pickArea(record.prov, record.city) }}
            </template>
            <template v-else-if="column.key === 'good_rate'">
              <Tag
                :color="
                  (record.good_rate ?? 0) >= 0.98
                    ? 'green'
                    : (record.good_rate ?? 0) >= 0.95
                      ? 'blue'
                      : 'default'
                "
              >
                {{ formatPercent(record.good_rate) }}
              </Tag>
            </template>
            <template v-else-if="column.key === 'sold_cnt'">
              {{ formatInt(record.sold_cnt) }}
            </template>
            <template v-else-if="column.key === 'item_count'">
              <span class="ss-count">{{ formatInt(record.item_count) }}</span>
            </template>
            <template v-else-if="column.key === 'avg_price'">
              <span class="ss-price">{{ formatMoney(record.avg_price) }}</span>
            </template>
            <template v-else-if="column.key === 'action'">
              <Button
                size="small"
                type="link"
                @click.stop="openExternal(sellerLink(record))"
              >
                打开主页
              </Button>
            </template>
          </template>
        </Table>
      </Spin>
    </div>
  </div>
</template>

<style scoped>
.ss-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px;
}

.ss-head {
  align-items: flex-end;
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  justify-content: space-between;
}

.ss-title {
  color: #e2e8f0;
  font-size: 18px;
  font-weight: 600;
}

.ss-sub {
  color: #7c8ca3;
  font-size: 12px;
  margin-top: 4px;
}

.ss-card {
  background:
    linear-gradient(160deg, rgba(17, 24, 39, 0.96), rgba(9, 13, 21, 0.96));
  border: 1px solid rgba(148, 163, 184, 0.16);
  border-radius: 10px;
  padding: 12px 14px;
}

.ss-filters {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.ss-nick {
  color: #e2e8f0;
}

.ss-count {
  color: #34d399;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

.ss-price {
  color: #fbbf24;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}
</style>
