# -*- coding: utf-8 -*-
import io, sys
p = r'D:\work\天穹谋断\apps\web\src\IntelPortal.vue'
s = io.open(p, encoding='utf-8').read()
before = len(s)
report = []

old_html = "const reportHtml = computed(() => report.value && manuscriptPreview(report.value.content));"
new_html = "const reportHtml = computed(() => report.value && manuscriptPreview(report.value.content.replace(/^\\s*#\\s+.*\\n/, '')));"
if old_html in s:
    s = s.replace(old_html, new_html); report.append('h1-strip')

old_ref = "const report = ref<ReportDetail>();"
new_ref = "const report = ref<ReportDetail>();\nconst related = ref<IntelItem[]>([]);\nconst relatedReports = ref<Report[]>([]);"
if old_ref in s:
    s = s.replace(old_ref, new_ref, 1); report.append('refs')

old_block = """    } else if (page === 'intel-detail') {
      intel.value = undefined;
      const item = await get<IntelDetail>('intelligence/' + detailId(), params, signal);
      if (!signal.aborted) intel.value = item;
    } else if (page === 'report-detail') {
      report.value = undefined;
      const item = await get<ReportDetail>('reports/' + detailId(), params, signal);
      if (!signal.aborted) report.value = item;
    }"""
new_block = """    } else if (page === 'intel-detail') {
      intel.value = undefined;
      related.value = [];
      const item = await get<IntelDetail>('intelligence/' + detailId(), params, signal);
      if (!signal.aborted) intel.value = item;
      if (!signal.aborted && item.topic) {
        const peer = new URLSearchParams({ project_id: project, limit: '6', topic: item.topic });
        const batch = await get<IntelPage>('intelligence', peer, signal).catch(() => undefined);
        if (!signal.aborted && batch) related.value = batch.items.filter(row => row.id !== item.id).slice(0, 5);
      }
    } else if (page === 'report-detail') {
      report.value = undefined;
      relatedReports.value = [];
      const item = await get<ReportDetail>('reports/' + detailId(), params, signal);
      if (!signal.aborted) report.value = item;
      if (!signal.aborted) {
        const peer = new URLSearchParams({ project_id: project, limit: '6' });
        if (item.kind) peer.set('kind', item.kind);
        const batch = await get<ResultPage<Report>>('reports', peer, signal).catch(() => undefined);
        if (!signal.aborted && batch) relatedReports.value = batch.items.filter(row => row.manuscript_id !== item.manuscript_id).slice(0, 4);
      }
    }"""
if old_block in s:
    s = s.replace(old_block, new_block, 1); report.append('load-branch')

intel_anchor = """            <section class="portal-card portal-reference">
              <h2><Database :size="18" />来源与采集</h2>"""
intel_card = """            <section v-if="related.length" class="portal-card portal-reference">
              <h2><Radio :size="18" />同主题情报</h2>
              <a v-for="item in related" :key="item.id" :href="intelHref(item)"><span>{{ item.title }}</span><ArrowUpRight :size="14" /></a>
            </section>
            <section class="portal-card portal-reference">
              <h2><Database :size="18" />来源与采集</h2>"""
if intel_anchor in s:
    s = s.replace(intel_anchor, intel_card, 1); report.append('intel-card')

rep_anchor = """            <section class="portal-card portal-reference"><h2><FileText :size="18" />上架版本</h2>"""
rep_card = """            <section v-if="relatedReports.length" class="portal-card portal-reference">
              <h2><BookOpen :size="18" />相关研报</h2>
              <a v-for="item in relatedReports" :key="item.manuscript_id" :href="reportHref(item)"><span>{{ item.title }}</span><ArrowUpRight :size="14" /></a>
            </section>
            <section class="portal-card portal-reference"><h2><FileText :size="18" />上架版本</h2>"""
if rep_anchor in s:
    s = s.replace(rep_anchor, rep_card, 1); report.append('report-card')

io.open(p, 'w', encoding='utf-8').write(s)
print({'applied': report, 'size': (before, len(s))})
