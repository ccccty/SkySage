<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';
import IntelPortal from './IntelPortal.vue';
import { inPortal, readHash, type PortalPage } from './portalRoutes';

const Workbench = defineAsyncComponent(() => import('./App.vue'));
const hash = ref(location.hash);
const route = computed(() => readHash(hash.value));
const portal = computed(() => inPortal(route.value.page));
const portalPage = computed(() => (route.value.page || 'portal') as PortalPage);

// Give the workbench's unsaved-edit guard time to restore its URL.
function syncHash() {
  queueMicrotask(() => { hash.value = location.hash; });
}
onMounted(() => window.addEventListener('hashchange', syncHash));
onUnmounted(() => window.removeEventListener('hashchange', syncHash));
watch(() => route.value.page, async () => {
  if (!portal.value) return;
  window.scrollTo({ top: 0 });
  await nextTick();
  document.querySelector<HTMLElement>('.portal h1')?.focus({ preventScroll: true });
});
</script>

<template>
  <IntelPortal v-if="portal" :page="portalPage" :params="route.params" />
  <Workbench v-else />
</template>

