# -*- coding: utf-8 -*-
import io
# 1) 路由常量
p1 = r'D:\work\天穹谋断\apps\web\src\portalRoutes.ts'
s1 = io.open(p1, encoding='utf-8').read()
s1 = s1.replace("export const PORTAL_PAGES = ['portal', 'intelligence-search', 'global-situation', 'intel-detail', 'reports', 'report-detail'] as const;",
                "export const PORTAL_PAGES = ['portal', 'intelligence-search', 'global-situation', 'weapons', 'weapon-detail', 'intel-detail', 'reports', 'report-detail'] as const;")
io.open(p1, 'w', encoding='utf-8').write(s1)
print('routes ok', "'weapons'" in s1)

# 2) 门户组件
p2 = r'D:\work\天穹谋断\apps\web\src\IntelPortal.vue'
s = io.open(p2, encoding='utf-8').read()

if "from './WeaponModels.vue'" not in s:
    s = s.replace("import './portal.css';", "import WeaponModels from './WeaponModels.vue';\nimport './portal.css';")

s = s.replace("""const navigation = [
  { page: 'portal', label: '门户首页' },
  { page: 'intelligence-search', label: '情报检索' },
  { page: 'global-situation', label: '全球态势' },
  { page: 'reports', label: '研报中心' },
];""",
"""const navigation = [
  { page: 'portal', label: '门户首页' },
  { page: 'intelligence-search', label: '情报检索' },
  { page: 'weapons', label: '武器型号' },
  { page: 'global-situation', label: '全球态势' },
  { page: 'reports', label: '研报中心' },
];""")

s = s.replace("const activeNav = computed(() => props.page === 'intel-detail' ? 'intelligence-search' : props.page === 'report-detail' ? 'reports' : props.page);",
              "const activeNav = computed(() => props.page === 'intel-detail' ? 'intelligence-search' : props.page === 'report-detail' ? 'reports' : props.page === 'weapon-detail' ? 'weapons' : props.page);")

anchor = """      <div v-else class="portal-container portal-reading-page">"""
insert = """      <WeaponModels v-else-if="page === 'weapons'" mode="list" :params="params" />

      <WeaponModels v-else-if="page === 'weapon-detail'" mode="detail" :params="params" />

      <div v-else class="portal-container portal-reading-page">"""
if anchor in s and 'WeaponModels v-else-if' not in s:
    s = s.replace(anchor, insert, 1)
    print('view branch added')
io.open(p2, 'w', encoding='utf-8').write(s)
print('portal ok', s.count('WeaponModels'))
