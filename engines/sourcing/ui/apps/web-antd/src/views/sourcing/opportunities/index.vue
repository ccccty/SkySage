<!-- 货源看板 · 机会榜单 -->
<script lang="ts" setup>
import type { Opportunity } from '#/api/sourcing';

import { computed, onMounted, ref } from 'vue';

import { Button, Empty, Select, Spin, Tag } from 'ant-design-vue';

import { fetchOpportunities } from '#/api/sourcing';

import {
  formatMoney,
  formatPercent,
  formatScore,
  openExternal,
  pickArea,
  scoreTone,
  xianyuItemUrl,
  xianyuSellerUrl,
} from '../format';

defineOptions({ name: 'SourcingOpportunities' });

const loading = ref(true);
const loadFailed = ref(false);
const rows = ref<Opportunity[]>([]);
const limit = ref(20);

const limitOptions = [
  { label: '前 20 条', value: 20 },
  { label: '前 50 条', value: 50 },
  { label: '前 100 条', value: 100 },
];

const isEmpty = computed(() => rows.value.length === 0);

async function load() {
  loading.value = true;
  loadFailed.value = false;
  try {
    rows.value = await fetchOpportunities(limit.value);
  } catch {
    rows.value = [];
    loadFailed.value = true;
  } finally {
    loading.value = false;
  }
}

function itemLink(record: Opportunity) {
  return record.item_url || xianyuItemUrl(record.item_id);
}

function sellerLink(record: Opportunity) {
  return record.seller_url || xianyuSellerUrl((record as any)?.seller_id);
}

function scorePercent(record: Opportunity): number {
  const score = Number(record.score ?? 0);
  return Math.max(0, Math.min(100, Math.round(score * 100)));
}

function toneClass(record: Opportunity): string {
  const tone = scoreTone(record.score);
  return tone === 'high' ? 'tone-high' : tone === 'mid' ? 'tone-mid' : 'tone-low';
}

onMounted(load);
</script>

<template>
  <div class="so-page">
    <div class="so-head">
      <div>
        <div class="so-title">机会榜单</div>
        <div class="so-sub">
          按机会评分降序 · 评分综合售价、预估转售价与利润空间
        </div>
      </div>
      <div class="so-tools">
        <Select
          v-model:value="limit"
          :options="limitOptions"
          style="width: 128px"
          @change="load"
        />
        <Button :loading="loading" @click="load">刷新</Button>
      </div>
    </div>

    <Spin :spinning="loading">
      <Empty
        v-if="isEmpty"
        :image="Empty.PRESENTED_IMAGE_SIMPLE"
        class="so-empty"
      >
        <template #description>
          <div class="so-empty-title">
            {{ loadFailed ? '机会榜加载失败' : '暂无机会' }}
          </div>
          <div class="so-empty-hint">
            {{
              loadFailed
                ? '请确认后端服务（http://127.0.0.1:8700）已启动后点击右上角「刷新」'
                : '当前采集到的商品都还没达到机会条件：预估转售价与售价的差值不足、或缺少可比价参照。补充采集或放宽筛选阈值后，达标商品会自动出现在这里。'
            }}
          </div>
        </template>
        <Button v-if="!loading" :loading="loading" type="primary" @click="load">
          {{ loadFailed ? '重新加载' : '刷新数据' }}
        </Button>
      </Empty>

      <div v-else class="so-grid">
        <div
          v-for="record in rows"
          :key="record.item_id"
          class="so-card"
          @click="openExternal(itemLink(record))"
        >
          <div class="so-card-head">
            <div class="so-card-title" :title="record.title">
              {{ record.title || '未命名商品' }}
            </div>
            <div class="so-score" :class="toneClass(record)">
              {{ formatScore(record.score) }}
            </div>
          </div>

          <div class="so-bar">
            <div
              class="so-bar-inner"
              :class="toneClass(record)"
              :style="{ width: scorePercent(record) + '%' }"
            ></div>
          </div>

          <div class="so-metrics">
            <div class="so-metric">
              <span class="so-metric-label">当前售价</span>
              <span class="so-metric-value tone-amber">{{
                formatMoney(record.price)
              }}</span>
            </div>
            <div class="so-metric">
              <span class="so-metric-label">预估转售</span>
              <span class="so-metric-value">{{ formatMoney(record.est_resale) }}</span>
            </div>
            <div class="so-metric">
              <span class="so-metric-label">预估利润</span>
              <span class="so-metric-value tone-green">{{
                formatMoney(record.margin)
              }}</span>
            </div>
            <div class="so-metric">
              <span class="so-metric-label">利润率</span>
              <span class="so-metric-value tone-cyan">{{
                formatPercent(record.margin_rate)
              }}</span>
            </div>
          </div>

          <div class="so-foot">
            <span class="so-area">{{ pickArea(record.prov, record.city) }}</span>
            <div class="so-tags">
              <Tag
                v-for="flag in record.risk_flags ?? []"
                :key="flag"
                color="red"
              >
                {{ flag }}
              </Tag>
            </div>
          </div>

          <div class="so-actions">
            <Button
              size="small"
              type="primary"
              @click.stop="openExternal(itemLink(record))"
            >
              打开原帖
            </Button>
            <Button
              size="small"
              @click.stop="openExternal(sellerLink(record))"
            >
              查看卖家
            </Button>
          </div>
        </div>
      </div>
    </Spin>
  </div>
</template>

<style scoped>
.so-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px;
}

.so-head {
  align-items: flex-end;
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  justify-content: space-between;
}

.so-title {
  color: #e2e8f0;
  font-size: 18px;
  font-weight: 600;
}

.so-sub {
  color: #7c8ca3;
  font-size: 12px;
  margin-top: 4px;
}

.so-tools {
  display: flex;
  gap: 8px;
}

.so-empty {
  padding: 64px 0;
}

.so-empty-title {
  color: #cbd5e1;
  font-size: 15px;
  font-weight: 600;
  margin-bottom: 6px;
}

.so-empty-hint {
  color: #64748b;
  font-size: 12px;
  line-height: 1.7;
  margin: 0 auto 14px;
  max-width: 520px;
}

.so-grid {
  display: grid;
  gap: 12px;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
}

.so-card {
  background:
    linear-gradient(160deg, rgba(17, 24, 39, 0.96), rgba(9, 13, 21, 0.96));
  border: 1px solid rgba(148, 163, 184, 0.16);
  border-radius: 10px;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
  transition:
    border-color 0.2s ease,
    transform 0.2s ease;
}

.so-card:hover {
  border-color: rgba(96, 165, 250, 0.5);
  transform: translateY(-2px);
}

.so-card-head {
  align-items: flex-start;
  display: flex;
  gap: 10px;
  justify-content: space-between;
}

.so-card-title {
  color: #e2e8f0;
  display: -webkit-box;
  font-size: 14px;
  font-weight: 600;
  line-height: 1.45;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.so-score {
  flex: 0 0 auto;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 20px;
  font-weight: 700;
}

.so-bar {
  background: rgba(148, 163, 184, 0.18);
  border-radius: 3px;
  height: 4px;
  overflow: hidden;
}

.so-bar-inner {
  border-radius: 3px;
  height: 100%;
}

.so-bar-inner.tone-high {
  background: linear-gradient(90deg, #22d3ee, #34d399);
}

.so-bar-inner.tone-mid {
  background: linear-gradient(90deg, #fbbf24, #f59e0b);
}

.so-bar-inner.tone-low {
  background: linear-gradient(90deg, #64748b, #94a3b8);
}

.so-metrics {
  display: grid;
  gap: 6px 10px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.so-metric {
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.so-metric-label {
  color: #64748b;
  font-size: 11px;
}

.so-metric-value {
  color: #cbd5e1;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 14px;
  font-weight: 600;
}

.so-foot {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: space-between;
}

.so-area {
  color: #94a3b8;
  font-size: 12px;
}

.so-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.so-actions {
  border-top: 1px solid rgba(148, 163, 184, 0.16);
  display: flex;
  gap: 8px;
  padding-top: 10px;
}

.tone-high {
  color: #34d399;
}

.tone-mid {
  color: #fbbf24;
}

.tone-low {
  color: #94a3b8;
}

.tone-amber {
  color: #fbbf24;
}

.tone-green {
  color: #34d399;
}

.tone-cyan {
  color: #22d3ee;
}
</style>
