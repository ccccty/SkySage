<!-- 货源看板 · 数据展板 -->
<script lang="ts" setup>
import type { EchartsUIType } from '@vben/plugins/echarts';

import type {
  BoardOverview,
  DailyStat,
  PriceBand,
  RegionStat,
} from '#/api/sourcing';

import { computed, nextTick, onMounted, ref } from 'vue';

import { EchartsUI, useEcharts } from '@vben/plugins/echarts';

import { Button, Empty, Select, Spin } from 'ant-design-vue';

import { fetchBoardOverview } from '#/api/sourcing';

import { formatDateTime, formatInt, formatMoney } from '../format';

defineOptions({ name: 'SourcingBoard' });

const loading = ref(true);
const overview = ref<BoardOverview | null>(null);
const days = ref(7);

const daysOptions = [
  { label: '近 7 天', value: 7 },
  { label: '近 14 天', value: 14 },
  { label: '近 30 天', value: 30 },
];

const priceBandRef = ref<EchartsUIType>();
const regionRef = ref<EchartsUIType>();
const dailyRef = ref<EchartsUIType>();
const priceBandChart = useEcharts(priceBandRef);
const regionChart = useEcharts(regionRef);
const dailyChart = useEcharts(dailyRef);

const isEmpty = computed(() => {
  const data = overview.value;
  if (!data) {
    return true;
  }
  return (
    (data.total_items ?? 0) === 0 &&
    (data.total_sellers ?? 0) === 0 &&
    (data.price_bands?.length ?? 0) === 0
  );
});

const kpis = computed(() => {
  const data = overview.value;
  return [
    {
      label: '在售商品数',
      sub: `均价 ${formatMoney(data?.avg_price)}`,
      tone: 'tone-blue',
      unit: '件',
      value: formatInt(data?.total_items),
    },
    {
      label: '卖家数',
      sub: '在售商品所属卖家去重',
      tone: 'tone-cyan',
      unit: '人',
      value: formatInt(data?.total_sellers),
    },
    {
      label: '中位价',
      sub: '全量在售商品价格中位数',
      tone: 'tone-amber',
      unit: '',
      value: formatMoney(data?.median_price),
    },
    {
      label: '7 日新增',
      sub: '近 7 日新挂出的商品',
      tone: 'tone-green',
      unit: '件',
      value: formatInt(data?.new_items_7d),
    },
  ];
});

function emptyOption(): any {
  return {
    title: {
      left: 'center',
      text: '暂无数据',
      textStyle: { color: '#64748b', fontSize: 13, fontWeight: 'normal' },
      top: 'middle',
    },
  };
}

const axisLine = { lineStyle: { color: 'rgba(148, 163, 184, 0.25)' } };
const axisLabel = { color: '#94a3b8', fontSize: 11 };

function bandOption(bands: PriceBand[]): any {
  if (bands.length === 0) {
    return emptyOption();
  }
  return {
    grid: { bottom: 4, containLabel: true, left: 4, right: 8, top: 24 },
    series: [
      {
        barWidth: '46%',
        data: bands.map((band) => band.count),
        itemStyle: {
          borderRadius: [4, 4, 0, 0],
          color: {
            colorStops: [
              { color: '#38bdf8', offset: 0 },
              { color: 'rgba(56, 189, 248, 0.12)', offset: 1 },
            ],
            type: 'linear',
            x: 0,
            x2: 0,
            y: 0,
            y2: 1,
          },
        },
        label: {
          color: '#e2e8f0',
          fontSize: 11,
          position: 'top',
          show: true,
        },
        type: 'bar',
      },
    ],
    tooltip: { axisPointer: { type: 'shadow' }, trigger: 'axis' },
    xAxis: {
      axisLabel,
      axisLine,
      axisTick: { show: false },
      data: bands.map((band) => band.band),
      type: 'category',
    },
    yAxis: {
      axisLabel,
      splitLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.12)' } },
      type: 'value',
    },
  };
}

function regionOption(regions: RegionStat[]): any {
  if (regions.length === 0) {
    return emptyOption();
  }
  return {
    grid: { bottom: 4, containLabel: true, left: 4, right: 36, top: 8 },
    series: [
      {
        barWidth: '54%',
        data: regions.map((region) => region.count),
        itemStyle: {
          borderRadius: [0, 4, 4, 0],
          color: {
            colorStops: [
              { color: 'rgba(52, 211, 153, 0.25)', offset: 0 },
              { color: '#34d399', offset: 1 },
            ],
            type: 'linear',
            x: 0,
            x2: 1,
            y: 0,
            y2: 0,
          },
        },
        label: {
          color: '#cbd5e1',
          fontSize: 11,
          position: 'right',
          show: true,
        },
        type: 'bar',
      },
    ],
    tooltip: { axisPointer: { type: 'shadow' }, trigger: 'axis' },
    xAxis: {
      axisLabel,
      splitLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.12)' } },
      type: 'value',
    },
    yAxis: {
      axisLabel,
      axisLine,
      axisTick: { show: false },
      data: regions.map((region) => region.prov),
      type: 'category',
    },
  };
}

function shortDate(value: string): string {
  return value.length >= 10 ? value.slice(5, 10) : value;
}

function dailyOption(daily: DailyStat[]): any {
  if (daily.length === 0) {
    return emptyOption();
  }
  return {
    grid: { bottom: 4, containLabel: true, left: 4, right: 12, top: 20 },
    series: [
      {
        barMaxWidth: 26,
        data: daily.map((point) => point.new_items),
        itemStyle: { borderRadius: [3, 3, 0, 0], color: '#818cf8' },
        type: 'bar',
      },
    ],
    tooltip: { trigger: 'axis' },
    xAxis: {
      axisLabel,
      axisLine,
      axisTick: { show: false },
      boundaryGap: true,
      data: daily.map((point) => shortDate(String(point.date ?? ''))),
      type: 'category',
    },
    yAxis: {
      axisLabel,
      minInterval: 1,
      splitLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.12)' } },
      type: 'value',
    },
  };
}

function renderCharts() {
  if (isEmpty.value) {
    return;
  }
  const data = overview.value;
  priceBandChart.renderEcharts(bandOption(data?.price_bands ?? []));
  const regions = [...(data?.regions ?? [])]
    .sort((a, b) => (b.count ?? 0) - (a.count ?? 0))
    .slice(0, 10)
    .reverse();
  regionChart.renderEcharts(regionOption(regions));
  dailyChart.renderEcharts(dailyOption(data?.daily ?? []));
}

async function load() {
  loading.value = true;
  try {
    overview.value = await fetchBoardOverview({ days: days.value });
  } catch {
    overview.value = null;
  } finally {
    loading.value = false;
    await nextTick();
    renderCharts();
  }
}

onMounted(load);
</script>

<template>
  <div class="sb-page">
    <div class="sb-head">
      <div>
        <div class="sb-title">闲鱼美容护理货源 · 量化展板</div>
        <div class="sb-sub">
          <template v-if="overview">
            更新时间 {{ formatDateTime(overview.updated_at) }} · 平台
            {{ overview.platform || 'xianyu' }} · 时间范围 {{ days }} 天
          </template>
          <template v-else> 数据来源 /api/v1/board/overview </template>
        </div>
      </div>
      <div class="sb-tools">
        <Select
          v-model:value="days"
          :options="daysOptions"
          style="width: 118px"
          @change="load"
        />
        <Button :loading="loading" type="primary" @click="load">
          刷新数据
        </Button>
      </div>
    </div>

    <Spin :spinning="loading">
      <Empty
        v-if="isEmpty"
        :image="Empty.PRESENTED_IMAGE_SIMPLE"
        class="sb-empty"
        description="暂无看板数据，请先在后端触发一次采集"
      />

      <template v-else>
        <div class="sb-kpis">
          <div
            v-for="item in kpis"
            :key="item.label"
            class="sb-card sb-kpi"
          >
            <div class="sb-kpi-label">{{ item.label }}</div>
            <div class="sb-kpi-value" :class="item.tone">
              {{ item.value
              }}<span v-if="item.unit" class="sb-kpi-unit">{{
                item.unit
              }}</span>
            </div>
            <div class="sb-kpi-sub">{{ item.sub }}</div>
          </div>
        </div>

        <div class="sb-charts">
          <div class="sb-card">
            <div class="sb-card-title">
              价格带分布<span class="sb-card-hint">在售商品数 / 价格区间</span>
            </div>
            <EchartsUI ref="priceBandRef" height="232px" />
          </div>
          <div class="sb-card">
            <div class="sb-card-title">
              地区分布<span class="sb-card-hint">Top 10 省份 / 在售数量</span>
            </div>
            <EchartsUI ref="regionRef" height="232px" />
          </div>
        </div>

        <div class="sb-card">
          <div class="sb-card-title">
            每日新增挂出<span class="sb-card-hint">按挂出日期统计</span>
          </div>
          <EchartsUI ref="dailyRef" height="220px" />
        </div>
      </template>
    </Spin>
  </div>
</template>

<style scoped>
.sb-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px;
}

.sb-head {
  align-items: flex-end;
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  justify-content: space-between;
}

.sb-title {
  color: #e2e8f0;
  font-size: 18px;
  font-weight: 600;
  letter-spacing: 0.4px;
}

.sb-sub {
  color: #7c8ca3;
  font-size: 12px;
  margin-top: 4px;
}

.sb-tools {
  display: flex;
  gap: 8px;
}

.sb-card {
  background:
    linear-gradient(160deg, rgba(17, 24, 39, 0.96), rgba(9, 13, 21, 0.96));
  border: 1px solid rgba(148, 163, 184, 0.16);
  border-radius: 10px;
  padding: 12px 14px;
}

.sb-card-title {
  color: #cbd5e1;
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.3px;
  margin-bottom: 6px;
}

.sb-card-hint {
  color: #64748b;
  font-size: 11px;
  font-weight: 400;
  margin-left: 8px;
}

.sb-kpis {
  display: grid;
  gap: 12px;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin-bottom: 12px;
}

.sb-kpi {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 14px 16px;
}

.sb-kpi-label {
  color: #94a3b8;
  font-size: 12px;
  letter-spacing: 0.6px;
}

.sb-kpi-value {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 30px;
  font-variant-numeric: tabular-nums;
  font-weight: 700;
  line-height: 1.25;
}

.sb-kpi-unit {
  color: #64748b;
  font-size: 13px;
  font-weight: 500;
  margin-left: 4px;
}

.sb-kpi-sub {
  color: #64748b;
  font-size: 11px;
}

.tone-blue {
  color: #60a5fa;
}

.tone-cyan {
  color: #22d3ee;
}

.tone-amber {
  color: #fbbf24;
}

.tone-green {
  color: #34d399;
}

.sb-charts {
  display: grid;
  gap: 12px;
  grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr);
  margin-bottom: 12px;
}

.sb-empty {
  padding: 64px 0;
}

@media (max-width: 1100px) {
  .sb-kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .sb-charts {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
