import type { RouteRecordRaw } from 'vue-router';

/**
 * 闲鱼美容护理货源量化看板路由
 * 数据全部来自本地 FastAPI 后端（只读），见 sourcing/docs/API_CONTRACT.md
 */
const routes: RouteRecordRaw[] = [
  {
    meta: {
      icon: 'lucide:layout-grid',
      order: 1,
      title: '货源看板',
    },
    name: 'Sourcing',
    path: '/sourcing',
    children: [
      {
        component: () => import('#/views/sourcing/board/index.vue'),
        meta: {
          affixTab: true,
          icon: 'lucide:gauge',
          title: '数据展板',
        },
        name: 'SourcingBoard',
        path: 'board',
      },
      {
        component: () => import('#/views/sourcing/items/index.vue'),
        meta: {
          icon: 'lucide:package-search',
          title: '商品明细',
        },
        name: 'SourcingItems',
        path: 'items',
      },
      {
        component: () => import('#/views/sourcing/sellers/index.vue'),
        meta: {
          icon: 'lucide:users',
          title: '卖家排行',
        },
        name: 'SourcingSellers',
        path: 'sellers',
      },
      {
        component: () => import('#/views/sourcing/opportunities/index.vue'),
        meta: {
          icon: 'lucide:trending-up',
          title: '机会榜单',
        },
        name: 'SourcingOpportunities',
        path: 'opportunities',
      },
    ],
  },
];

export default routes;
