/**
 * 外观设置：主题（配色 + 形态）与背景（纯色 / 壁纸 / 网格）的状态、持久化与应用。
 *
 * 与 index.html 的首屏脚本共用 storage key 与取值集合；改这里时同步改脚本，
 * 否则刷新瞬间会先按旧值绘制再切换（闪一下）。themes.test.ts 会校验。
 */
import { reactive } from 'vue';

export type ThemeId = 'command' | 'bubu' | 'sky' | 'midnight';
export type BackgroundId = 'auto' | 'plain' | 'wallpaper' | 'grid';
export type WallpaperStrength = 'soft' | 'standard' | 'strong';
export type ResolvedBackground = Exclude<BackgroundId, 'auto'>;

export interface Appearance {
  theme: ThemeId;
  background: BackgroundId;
  wallpaper: WallpaperStrength;
}

export interface ThemeOption {
  id: ThemeId;
  name: string;
  summary: string;
}

export interface BackgroundOption {
  id: BackgroundId;
  name: string;
  summary: string;
}

export const APPEARANCE_KEY = 'tq-appearance-v1';

export const THEMES: readonly ThemeOption[] = [
  { id: 'command', name: '深空指挥台', summary: '深蓝外壳，冷调亮面' },
  { id: 'bubu', name: '一二布布', summary: '奶油棕粉，圆角与角色小卡' },
  { id: 'sky', name: '晴空白昼', summary: '海蓝外壳，浅青强调' },
  { id: 'midnight', name: '夜航值守', summary: '全局深色，暗光作业' },
];

export const BACKGROUNDS: readonly BackgroundOption[] = [
  { id: 'auto', name: '跟随主题', summary: '按主题自动选择' },
  { id: 'plain', name: '纯色', summary: '只用主题底色' },
  { id: 'wallpaper', name: '壁纸', summary: '一二布布插画铺底' },
  { id: 'grid', name: '网格', summary: '发丝级网格纹理' },
];

export const WALLPAPER_STRENGTHS: readonly { id: WallpaperStrength; name: string }[] = [
  { id: 'soft', name: '淡' },
  { id: 'standard', name: '标准' },
  { id: 'strong', name: '浓' },
];

export const DEFAULT_APPEARANCE: Appearance = { theme: 'command', background: 'auto', wallpaper: 'standard' };

const THEME_IDS = THEMES.map((item) => item.id);
const BACKGROUND_IDS = BACKGROUNDS.map((item) => item.id);
const STRENGTH_IDS = WALLPAPER_STRENGTHS.map((item) => item.id);

export function isThemeId(value: unknown): value is ThemeId {
  return typeof value === 'string' && (THEME_IDS as string[]).includes(value);
}

export function isBackgroundId(value: unknown): value is BackgroundId {
  return typeof value === 'string' && (BACKGROUND_IDS as string[]).includes(value);
}

export function isWallpaperStrength(value: unknown): value is WallpaperStrength {
  return typeof value === 'string' && (STRENGTH_IDS as string[]).includes(value);
}

/** auto 的解析规则集中在这里，首屏脚本与它保持一致。 */
export function resolveBackground(value: Appearance): ResolvedBackground {
  if (value.background !== 'auto') return value.background;
  return value.theme === 'bubu' ? 'wallpaper' : 'plain';
}

export function readAppearance(): Appearance {
  try {
    const raw = localStorage.getItem(APPEARANCE_KEY);
    if (!raw) return { ...DEFAULT_APPEARANCE };
    const parsed = JSON.parse(raw) as Partial<Appearance> | null;
    return {
      theme: isThemeId(parsed?.theme) ? parsed.theme : DEFAULT_APPEARANCE.theme,
      background: isBackgroundId(parsed?.background) ? parsed.background : DEFAULT_APPEARANCE.background,
      wallpaper: isWallpaperStrength(parsed?.wallpaper) ? parsed.wallpaper : DEFAULT_APPEARANCE.wallpaper,
    };
  } catch {
    return { ...DEFAULT_APPEARANCE };
  }
}

export const appearance = reactive<Appearance>(readAppearance());


/** 把外观写到 <html data-theme/data-bg/data-wallpaper>，并同步浏览器主题色。 */
export function applyAppearance(value: Appearance = appearance): void {
  const root = document.documentElement;
  root.dataset.theme = value.theme;
  root.dataset.bg = resolveBackground(value);
  root.dataset.wallpaper = value.wallpaper;

  const computed = getComputedStyle(root);
  const shell = computed.getPropertyValue('--bg-shell').trim();
  if (shell) document.querySelector('meta[name="theme-color"]')?.setAttribute('content', shell);

  // 与 index.html 首屏脚本一致：根元素的底色用于超滚动区域与首屏兜底，切换主题时同步更新。
  const canvas = computed.getPropertyValue('--bg-canvas').trim();
  if (canvas) root.style.backgroundColor = canvas;
}

function persist(): void {
  try {
    localStorage.setItem(APPEARANCE_KEY, JSON.stringify({ ...appearance }));
  } catch {
    // 隐私模式或存储已满时只影响下次打开，不阻断当前切换。
  }
}

function commit(): void {
  persist();
  applyAppearance();
}

export function setTheme(theme: ThemeId): void {
  appearance.theme = theme;
  commit();
}

export function setBackground(background: BackgroundId): void {
  appearance.background = background;
  commit();
}

export function setWallpaperStrength(wallpaper: WallpaperStrength): void {
  appearance.wallpaper = wallpaper;
  commit();
}

export function resetAppearance(): void {
  Object.assign(appearance, DEFAULT_APPEARANCE);
  commit();
}
