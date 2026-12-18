<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue';
import { Check, Palette, RotateCcw, X } from 'lucide-vue-next';
import {
  BACKGROUNDS,
  THEMES,
  WALLPAPER_STRENGTHS,
  appearance,
  resetAppearance,
  resolveBackground,
  setBackground,
  setTheme,
  setWallpaperStrength,
} from './theme';

const visible = ref(false);
const triggerEl = ref<HTMLButtonElement | null>(null);
const dialogEl = ref<HTMLElement | null>(null);

const currentTheme = computed(() => THEMES.find((item) => item.id === appearance.theme) ?? THEMES[0]!);
const resolvedBackground = computed(() => resolveBackground(appearance));
const wallpaperEnabled = computed(() => resolvedBackground.value === 'wallpaper');
const triggerTitle = computed(() => '更换主题与背景（当前：' + currentTheme.value.name + '）');

let previousOverflow = '';

async function open(): Promise<void> {
  visible.value = true;
  await nextTick();
  dialogEl.value?.focus();
}

function close(): void {
  if (!visible.value) return;
  visible.value = false;
  void nextTick(() => triggerEl.value?.focus());
}

function onWindowKey(event: KeyboardEvent): void {
  if (event.key === 'Escape') {
    event.stopPropagation();
    close();
  }
}

function trapFocus(event: KeyboardEvent): void {
  if (event.key !== 'Tab' || !dialogEl.value) return;
  const items = Array.from(
    dialogEl.value.querySelectorAll<HTMLElement>('button:not([disabled]), [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'),
  );
  if (!items.length) return;
  const first = items[0]!;
  const last = items[items.length - 1]!;
  if (event.shiftKey && (document.activeElement === first || document.activeElement === dialogEl.value)) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}

watch(visible, (value) => {
  if (value) {
    previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    document.addEventListener('keydown', onWindowKey, true);
  } else {
    document.body.style.overflow = previousOverflow;
    document.removeEventListener('keydown', onWindowKey, true);
  }
});

onBeforeUnmount(() => {
  document.removeEventListener('keydown', onWindowKey, true);
  if (visible.value) document.body.style.overflow = previousOverflow;
});
</script>

<template>
  <button
    ref="triggerEl"
    type="button"
    class="icon-btn theme-trigger"
    :title="triggerTitle"
    aria-label="更换主题与背景"
    aria-haspopup="dialog"
    :aria-expanded="visible"
    @click="open"
  >
    <Palette :size="16" />
  </button>

  <Teleport to="body">
    <div v-if="visible" class="appearance-backdrop" @click.self="close">
      <section
        ref="dialogEl"
        class="appearance-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="appearance-title"
        tabindex="-1"
        @keydown.tab="trapFocus"
      >
        <header class="appearance-head">
          <div>
            <h2 id="appearance-title">外观与主题</h2>
            <p>配色与背景只保存在本机浏览器，可随时恢复默认。</p>
          </div>
          <button type="button" class="icon-btn" aria-label="关闭外观设置" @click="close">
            <X :size="18" />
          </button>
        </header>

        <div class="appearance-body">
          <fieldset class="appearance-group">
            <legend>主题<span>当前：{{ currentTheme.name }}</span></legend>
            <div class="theme-grid" role="radiogroup" aria-label="主题">
              <button
                v-for="item in THEMES"
                :key="item.id"
                type="button"
                role="radio"
                :aria-checked="appearance.theme === item.id"
                :class="['theme-card', { selected: appearance.theme === item.id }]"
                @click="setTheme(item.id)"
              >
                <span class="theme-mini" :data-theme="item.id" aria-hidden="true">
                  <span class="mini-shell"></span>
                  <span class="mini-bar"></span>
                  <span class="mini-panel one"></span>
                  <span class="mini-panel two"></span>
                  <span class="mini-accent"></span>
                </span>
                <span class="theme-text">
                  <strong>{{ item.name }}</strong>
                  <small>{{ item.summary }}</small>
                </span>
                <Check v-if="appearance.theme === item.id" :size="15" class="theme-check" aria-hidden="true" />
              </button>
            </div>
          </fieldset>

          <fieldset class="appearance-group">
            <legend>背景<span>{{ resolvedBackground === 'wallpaper' ? '当前：壁纸' : resolvedBackground === 'grid' ? '当前：网格' : '当前：纯色' }}</span></legend>
            <div class="background-grid" role="radiogroup" aria-label="背景">
              <button
                v-for="item in BACKGROUNDS"
                :key="item.id"
                type="button"
                role="radio"
                :aria-checked="appearance.background === item.id"
                :class="['background-card', { selected: appearance.background === item.id }]"
                @click="setBackground(item.id)"
              >
                <span class="bg-thumb" :class="'tile-' + item.id" aria-hidden="true"></span>
                <span class="bg-text">
                  <strong>{{ item.name }}</strong>
                  <small>{{ item.summary }}</small>
                </span>
                <Check v-if="appearance.background === item.id" :size="15" class="bg-check" aria-hidden="true" />
              </button>
            </div>
          </fieldset>

          <fieldset class="appearance-group" :class="{ 'is-muted': !wallpaperEnabled }">
            <legend>
              壁纸浓度
              <span>{{ wallpaperEnabled ? '淡→浓，只影响壁纸可见度' : '当前背景不是壁纸，选择壁纸后可调' }}</span>
            </legend>
            <div class="strength-row">
              <button
                v-for="item in WALLPAPER_STRENGTHS"
                :key="item.id"
                type="button"
                :disabled="!wallpaperEnabled"
                :aria-pressed="appearance.wallpaper === item.id"
                :class="['strength-btn', { selected: appearance.wallpaper === item.id }]"
                @click="setWallpaperStrength(item.id)"
              >
                {{ item.name }}
              </button>
            </div>
          </fieldset>
        </div>

        <footer class="appearance-foot">
          <button type="button" class="button secondary small" @click="resetAppearance">
            <RotateCcw :size="14" />恢复默认
          </button>
          <span class="appearance-note">已自动保存到本机</span>
          <button type="button" class="button primary small" @click="close">完成</button>
        </footer>
      </section>
    </div>
  </Teleport>
</template>

<style scoped>
.appearance-backdrop {
  position: fixed;
  inset: 0;
  z-index: 120;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--s4);
  background: color-mix(in srgb, var(--bg-shell) 58%, transparent);
}

.appearance-dialog {
  display: flex;
  flex-direction: column;
  width: min(760px, 100%);
  max-height: min(88vh, 920px);
  overflow: hidden;
  background: var(--bg-surface);
  border: 1px solid var(--line);
  border-radius: var(--r-lg);
  box-shadow: var(--shadow-overlay);
  outline: none;
}

.appearance-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--s4);
  padding: var(--s5) var(--s5) var(--s4);
  border-bottom: 1px solid var(--line);
}

.appearance-head h2 {
  margin: 0;
  color: var(--text-1);
  font-size: var(--fs-18);
  font-weight: 600;
}

.appearance-head p {
  margin: var(--s1) 0 0;
  color: var(--text-3);
  font-size: var(--fs-13);
}

.appearance-body {
  display: grid;
  gap: var(--s5);
  padding: var(--s5);
  overflow-y: auto;
}

.appearance-group {
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

.appearance-group legend {
  display: flex;
  align-items: baseline;
  gap: var(--s2);
  width: 100%;
  margin-bottom: var(--s3);
  padding: 0;
  color: var(--text-2);
  font-size: var(--fs-13);
  font-weight: 600;
}

.appearance-group legend span {
  color: var(--text-3);
  font-size: var(--fs-12);
  font-weight: 400;
}

.appearance-group.is-muted .strength-row {
  opacity: .55;
}

/* 主题卡与迷你预览：预览块自带 data-theme，直接复用主题令牌 */
.theme-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--s3);
}

.theme-card {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: var(--s2);
  padding: var(--s2);
  background: var(--bg-surface);
  border: 1px solid var(--line);
  border-radius: var(--r);
  color: inherit;
  text-align: left;
  cursor: pointer;
  transition: border-color var(--t-fast), background var(--t-fast), box-shadow var(--t-fast);
}

.theme-card:hover {
  background: var(--bg-subtle);
  border-color: var(--line-strong);
}

.theme-card.selected {
  background: var(--bg-surface);
  border-color: var(--accent);
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--accent) 20%, transparent);
}

.theme-mini {
  position: relative;
  display: block;
  height: 56px;
  overflow: hidden;
  background: var(--bg-canvas);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
}

.mini-shell {
  position: absolute;
  inset: 0 auto 0 0;
  width: 26%;
  background: linear-gradient(180deg, var(--bg-shell), var(--bg-shell-2));
}

.mini-bar {
  position: absolute;
  inset: 0 0 auto 26%;
  height: 14px;
  background: var(--bg-surface);
  border-bottom: 1px solid var(--line);
}

.mini-panel {
  position: absolute;
  top: 22px;
  height: 22px;
  background: var(--bg-surface);
  border: 1px solid var(--line);
  border-radius: 2px;
}

.mini-panel.one {
  left: 32%;
  width: 27%;
}

.mini-panel.two {
  left: 62%;
  width: 26%;
}

.mini-accent {
  position: absolute;
  left: 32%;
  bottom: 5px;
  width: 24%;
  height: 4px;
  background: var(--accent);
  border-radius: 999px;
}

.theme-text strong,
.bg-text strong {
  display: block;
  color: var(--text-1);
  font-size: var(--fs-13);
  font-weight: 600;
  line-height: 1.4;
}

.theme-text small,
.bg-text small {
  display: block;
  margin-top: 1px;
  color: var(--text-3);
  font-size: var(--fs-12);
  line-height: 1.45;
}

.theme-check {
  position: absolute;
  top: 12px;
  right: 12px;
  padding: 2px;
  background: var(--bg-surface);
  border-radius: 999px;
  color: var(--accent);
}

.background-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--s2);
}

.background-card {
  position: relative;
  display: flex;
  align-items: center;
  gap: var(--s3);
  padding: var(--s2);
  background: var(--bg-surface);
  border: 1px solid var(--line);
  border-radius: var(--r);
  color: inherit;
  text-align: left;
  cursor: pointer;
  transition: border-color var(--t-fast), background var(--t-fast), box-shadow var(--t-fast);
}

.background-card:hover {
  background: var(--bg-subtle);
  border-color: var(--line-strong);
}

.background-card.selected {
  border-color: var(--accent);
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--accent) 20%, transparent);
}

.bg-thumb {
  flex: none;
  width: 56px;
  height: 40px;
  background-color: var(--bg-canvas);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
}

.tile-auto {
  background-image: linear-gradient(90deg, var(--bg-shell) 0 30%, transparent 30%),
    linear-gradient(180deg, var(--bg-surface) 0 22%, var(--bg-canvas) 22% 100%);
}

.tile-plain {
  background-color: var(--bg-canvas);
}

.tile-wallpaper {
  background-image: url("/theme/bubu-bears.jpg");
  background-position: center;
  background-size: cover;
}

.tile-grid {
  background-image:
    repeating-linear-gradient(0deg, color-mix(in srgb, var(--line) 90%, transparent) 0 1px, transparent 1px 8px),
    repeating-linear-gradient(90deg, color-mix(in srgb, var(--line) 90%, transparent) 0 1px, transparent 1px 8px);
}

.bg-check {
  margin-left: auto;
  color: var(--accent);
}

.strength-row {
  display: flex;
  gap: var(--s1);
}

.strength-btn {
  min-width: 64px;
  height: 30px;
  padding: 0 var(--s3);
  background: var(--bg-surface);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  color: var(--text-2);
  font-size: var(--fs-12);
  cursor: pointer;
  transition: background var(--t-fast), border-color var(--t-fast), color var(--t-fast);
}

.strength-btn:hover:not(:disabled) {
  background: var(--bg-subtle);
  border-color: var(--line-strong);
}

.strength-btn.selected {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--bg-surface);
}

.strength-btn:disabled {
  cursor: not-allowed;
}

.appearance-foot {
  display: flex;
  align-items: center;
  gap: var(--s3);
  padding: var(--s4) var(--s5);
  border-top: 1px solid var(--line);
}

.appearance-note {
  margin-left: auto;
  color: var(--text-3);
  font-size: var(--fs-12);
}

@media (max-width:720px) {
  .theme-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .background-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .appearance-note {
    display: none;
  }
}

@media (prefers-reduced-motion:reduce) {

  .theme-card,
  .background-card,
  .strength-btn {
    transition: none;
  }
}
</style>
