<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';
import { Check, Circle, Pause, X, Minus, Radio } from 'lucide-vue-next';
import { nodeLabels, type FlowLayer, type NodeView } from './workflowModel';

const props = defineProps<{
  layers: FlowLayer[]; nodes: Record<string, NodeView>; selected: string;
  neural?: boolean; motionEpoch: number; animate: boolean;
}>();
const emit = defineEmits<{ select: [id: string] }>();
const root = ref<HTMLElement>();
const edges = ref<{ id: string; path: string; phase: string }[]>([]);
const reduced = ref(false);
let watcher: ResizeObserver | undefined;
let frame: number | undefined;
let media: MediaQueryList | undefined;
const icon = { done: Check, pending: Circle, running: Radio, skipped: Minus, waiting: Pause, failed: X, interrupted: X };
const complete = computed(() => Object.values(props.nodes).filter(node => node.state === 'done').length);
const total = computed(() => props.layers.reduce((sum, layer) => sum + layer.nodes.length, 0));
const particles = computed(() => props.animate && !reduced.value && edges.value.some(edge => edge.phase === 'running' || edge.phase === 'done'));

function edgePath(from: DOMRect, to: DOMRect, origin: DOMRect, mobile: boolean) {
  const x1 = (mobile ? from.left + from.width / 2 : from.right) - origin.left;
  const x2 = (mobile ? to.left + to.width / 2 : to.left) - origin.left;
  const y1 = (mobile ? from.bottom : from.top + from.height / 2) - origin.top;
  const y2 = (mobile ? to.top : to.top + to.height / 2) - origin.top;
  const lead = Math.max(0, Math.min(12, (mobile ? y2 - y1 : x2 - x1) / 4));
  return mobile ? `M${x1},${y1} L${x1},${y1 + lead} L${x2},${y2 - lead} L${x2},${y2}`
    : `M${x1},${y1} L${x1 + lead},${y1} L${x2 - lead},${y2} L${x2},${y2}`;
}
function draw() {
  const canvas = root.value;
  if (!canvas || !canvas.clientWidth) return;
  const vertical = canvas.clientWidth < 590;
  const bounds = canvas.getBoundingClientRect();
  const anchors = new Map<string, DOMRect>();
  for (const button of Array.from(canvas.querySelectorAll<HTMLElement>('[data-node]'))) {
    const pin = props.neural && !vertical ? button.querySelector<HTMLElement>('.flow-neuron') : button;
    if (pin && button.dataset.node) anchors.set(button.dataset.node, pin.getBoundingClientRect());
  }
  edges.value = props.layers.flatMap(layer => layer.nodes.flatMap(node => node.parents.flatMap(parent => {
    const from = anchors.get(parent), to = anchors.get(node.id);
    if (!from || !to) return [];
    const source = props.nodes[parent]?.state;
    const target = props.nodes[node.id]?.state ?? 'pending';
    const phase = source === 'done' || source === 'skipped' ? target : 'pending';
    return [{ id: parent + ':' + node.id, path: edgePath(from,to,bounds,vertical), phase }];
  })));
}
function schedule() {
  if (frame !== undefined) cancelAnimationFrame(frame);
  frame = requestAnimationFrame(draw);
}
function handleMedia() { reduced.value = !!media?.matches; }
function startSignals(group: unknown) {
  if (!(group instanceof Element)) return;
  void nextTick(() => {
    for (const animation of Array.from(group.querySelectorAll<SVGAnimationElement>('animate,animateMotion'))) {
      animation.beginElementAt?.(Number(animation.dataset.delay || 0));
    }
  });
}
watch(() => [props.layers, props.nodes], () => { void nextTick(schedule); });
onMounted(() => {
  if (typeof ResizeObserver !== 'undefined' && root.value) {
    watcher = new ResizeObserver(schedule);
    watcher.observe(root.value);
  }
  media = window.matchMedia?.('(prefers-reduced-motion: reduce)');
  media?.addEventListener('change',handleMedia);
  handleMedia();
  window.addEventListener('resize',schedule);
  schedule();
});
onUnmounted(() => {
  watcher?.disconnect();
  media?.removeEventListener('change',handleMedia);
  window.removeEventListener('resize',schedule);
  if (frame !== undefined) cancelAnimationFrame(frame);
});
</script>

<template>
  <section class="flow-diagram" :class="{ 'flow-neural': neural }" aria-label="任务流程拓扑">
    <div class="flow-diagram-head"><strong>{{ neural ? '情报处理网络' : '任务拓扑' }}</strong><span>{{ complete }} / {{ total }} 节点完成</span></div>
    <div ref="root" class="flow-map" :style="{ '--flow-columns': layers.length }">
      <svg aria-hidden="true" class="flow-wires">
        <path v-for="edge in edges" :key="edge.id" :d="edge.path" :data-state="edge.phase" />
        <g v-if="particles" :key="motionEpoch" :ref="startSignals">
          <template v-for="edge in edges.filter(e => e.phase === 'running' || e.phase === 'done')" :key="edge.id">
            <path class="flow-tail" :d="edge.path" :data-state="edge.phase" />
            <circle v-for="index in (edge.phase === 'running' ? 3 : 2)" :key="index" :r="index===1?2.6:1.8" opacity="0">
              <animate attributeName="opacity" values="0;1;.85;0" keyTimes="0;.12;.84;1" begin="indefinite" :data-delay="(index-1)*.19" dur="1.05s" />
              <animateMotion :path="edge.path" begin="indefinite" :data-delay="(index-1)*.19" dur="1.05s" />
            </circle>
          </template>
        </g>
      </svg>
      <section v-for="layer in layers" :key="layer.title" class="flow-layer" :class="{ 'is-working': layer.nodes.some(n => nodes[n.id]?.state === 'running') }">
        <h3>{{ layer.title }}<small>{{ layer.nodes.filter(n => nodes[n.id]?.state === 'done').length }}/{{ layer.nodes.length }}</small></h3>
        <div class="flow-nodes">
          <button v-for="node in layer.nodes" :key="node.id" type="button" class="flow-node" :data-node="node.id"
                  :data-state="nodes[node.id]?.state || 'pending'" :aria-pressed="selected === node.id" @click="emit('select',node.id)">
            <span class="flow-neuron"><component :is="icon[nodes[node.id]?.state || 'pending']" :size="14" aria-hidden="true" /></span>
            <strong>{{ node.label }}</strong>
            <small>{{ nodeLabels[nodes[node.id]?.state || 'pending'] }}<template v-if="typeof nodes[node.id]?.metrics.frames === 'number'"> · {{ nodes[node.id]?.metrics.frames }} 帧</template></small>
          </button>
        </div>
      </section>
    </div>
  </section>
</template>

<style scoped>
.flow-diagram{background:var(--bg-shell);border:1px solid var(--bg-shell-3);border-radius:var(--r-lg);overflow:hidden;color:var(--text-on-shell);container-type:inline-size}
.flow-diagram-head{display:flex;justify-content:space-between;align-items:center;padding:var(--s3) var(--s4);border-bottom:1px solid var(--line-shell);font-size:var(--fs-13)}
.flow-diagram-head span{color:var(--text-on-shell-dim);font-size:var(--fs-12);font-variant-numeric:tabular-nums}
.flow-map{display:grid;grid-template-columns:repeat(var(--flow-columns),minmax(0,1fr));gap:clamp(var(--s2),2vw,var(--s7));position:relative;isolation:isolate;padding:var(--s4) var(--s3);background:radial-gradient(circle,color-mix(in srgb,var(--text-on-shell) 14%,transparent) 1px,transparent 1px);background-size:18px 18px}
.flow-wires{position:absolute;inset:0;width:100%;height:100%;z-index:1;pointer-events:none;overflow:visible}
.flow-wires path{fill:none;stroke:color-mix(in srgb,var(--text-on-shell) 34%,transparent);opacity:.9;stroke-width:1.5;stroke-linejoin:round}
.flow-wires path[data-state=done]{stroke:var(--flow-done)}
.flow-wires path[data-state=running]{stroke:var(--flow-running);opacity:1;stroke-width:1.5}
.flow-wires path[data-state=waiting]{stroke:var(--flow-waiting)}
.flow-wires path[data-state=failed],.flow-wires path[data-state=interrupted]{stroke:var(--flow-failed)}
.flow-wires circle{fill:var(--flow-running)}
.flow-wires .flow-tail{stroke:var(--accent-glow);stroke-width:1.5;stroke-dasharray:12 34;animation:signal 1.25s ease-out both}
@keyframes signal{from{stroke-dashoffset:46;opacity:.85}to{stroke-dashoffset:0;opacity:0}}
.flow-layer{position:relative;min-width:0;display:grid;grid-template-rows:auto 1fr;padding:var(--s2) var(--s1);border-radius:var(--r-lg);isolation:auto}
.flow-layer::before{content:"";position:absolute;inset:0;z-index:0;border:1px solid var(--line-shell);background:var(--bg-shell-2);border-radius:var(--r-lg);box-shadow:none}
.flow-layer.is-working::before{border-color:var(--accent)}
.flow-layer h3{z-index:2;position:relative;display:flex;align-items:center;justify-content:space-between;gap:var(--s1);padding:0 var(--s1) var(--s2);margin:0 0 var(--s2);color:var(--text-on-shell);font-size:var(--fs-12);font-weight:600;border-bottom:1px solid var(--line-shell)}
.flow-layer h3 small{color:var(--text-on-shell-dim);font-family:var(--font-mono);font-size:var(--fs-12);line-height:1.2}
.flow-nodes{display:grid;align-content:center;gap:var(--s2);min-height:152px}
.flow-node{z-index:2;position:relative;min-width:0;display:grid;grid-template-columns:auto minmax(0,1fr);align-items:center;gap:var(--s1);text-align:left;padding:var(--s2);min-height:48px;border:1px solid var(--line-shell);border-radius:var(--r);color:var(--text-on-shell);background:var(--bg-shell-3);--state-color:var(--flow-pending);transition:border-color var(--t-fast),background var(--t-fast)}
.flow-node strong{overflow-wrap:anywhere;font-size:var(--fs-12);line-height:1.3;color:var(--text-on-shell)}
.flow-node small{grid-column:2;color:var(--state-color);font-size:var(--fs-12)}
.flow-neuron{display:grid;place-items:center;color:var(--state-color)}
.flow-node[data-state=running]{--state-color:var(--flow-running);background:var(--bg-shell-3);border-color:var(--accent)}
.flow-node[data-state=done]{--state-color:var(--flow-done)}
.flow-node[data-state=waiting]{--state-color:var(--flow-waiting);border-color:var(--state-color)}
.flow-node[data-state=failed],.flow-node[data-state=interrupted]{--state-color:var(--flow-failed);border-color:var(--state-color)}
.flow-node[aria-pressed=true]{outline:2px solid var(--accent);outline-offset:2px}
.flow-node:focus-visible{outline:2px solid var(--accent-glow);outline-offset:2px}
.flow-neural .flow-layer::before{inset:var(--s8) auto var(--s2) 50%;width:1px;border:0;background:linear-gradient(transparent,color-mix(in srgb,var(--text-on-shell) 22%,transparent),transparent);box-shadow:none}
.flow-neural .flow-layer h3{justify-content:center;border:0;color:var(--accent-glow)}
.flow-neural .flow-layer:nth-child(4) h3{color:var(--accent-glow)}
.flow-neural .flow-node{grid-template-columns:1fr;justify-items:center;text-align:center;background:transparent;border-color:transparent;gap:var(--s1)}
.flow-neural .flow-node[aria-pressed=true]{background:color-mix(in srgb,var(--accent) 22%,transparent);outline-color:var(--accent)}
.flow-neural .flow-node strong,.flow-neural .flow-node small{background:var(--bg-shell);padding:0 var(--s1);grid-column:1;border-radius:var(--r-sm)}
.flow-neural .flow-neuron{width:32px;height:32px;border-radius:50%;background:var(--bg-shell-3);border:1px solid var(--state-color);box-shadow:0 0 0 3px var(--bg-shell),0 0 0 4px var(--line-shell)}
.flow-neural .flow-node[data-state=running] .flow-neuron{background:var(--bg-shell-3);box-shadow:0 0 0 3px var(--bg-shell),0 0 0 4px var(--flow-running)}
@container(max-width:589px){
  .flow-map{grid-template-columns:minmax(0,1fr);gap:var(--s3)}
  .flow-layer{grid-template-rows:none;grid-template-columns:64px minmax(0,1fr);gap:var(--s1)}
  .flow-layer h3{border:0;justify-content:center;flex-direction:column;align-items:start;padding:0;margin:0}
  .flow-nodes{min-height:0;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:var(--s1)}
  .flow-node{grid-template-columns:1fr;justify-items:center;text-align:center;padding:var(--s1)}
  .flow-node small{grid-column:1}
  .flow-neural .flow-layer::before{inset:50% var(--s2) auto 68px;width:auto;height:1px}
}
@media(prefers-reduced-motion:reduce){.flow-wires .flow-tail{animation:none;opacity:0}}
</style>
