import { readFileSync } from 'node:fs';
import { beforeEach, describe, expect, it } from 'vitest';
import {
  APPEARANCE_KEY,
  appearance,
  applyAppearance,
  readAppearance,
  resetAppearance,
  resolveBackground,
  setBackground,
  setTheme,
  setWallpaperStrength,
} from './theme';

const read = (name: string) => readFileSync(new URL('./' + name, import.meta.url), 'utf8');

function hexTokens(block: string): Record<string, string> {
  const tokens: Record<string, string> = {};
  for (const match of block.matchAll(/(--[\w-]+)\s*:\s*(#[0-9a-fA-F]{3,8})\s*;/g)) tokens[match[1]!] = match[2]!.toLowerCase();
  return tokens;
}

function themeBlock(css: string, id: string): string {
  const start = css.indexOf('[data-theme="' + id + '"]');
  expect(start, 'missing theme block: ' + id).toBeGreaterThanOrEqual(0);
  const open = css.indexOf('{', start);
  let depth = 0;
  for (let index = open; index < css.length; index++) {
    if (css[index] === '{') depth++;
    else if (css[index] === '}' && --depth === 0) return css.slice(open + 1, index);
  }
  throw new Error('unterminated theme block: ' + id);
}

const typographyAndShape = new Set<string>();

describe('theme tokens', () => {
  const styleCss = read('style.css');
  const themesCss = read('themes.css');
  const rootBlock = styleCss.slice(styleCss.indexOf(':root'), styleCss.indexOf('}', styleCss.indexOf(':root')));
  const rootTokens = hexTokens(rootBlock);

  it('keeps the command theme identical to the :root palette in style.css', () => {
    const command = hexTokens(themeBlock(themesCss, 'command'));
    expect(Object.keys(rootTokens).length).toBeGreaterThan(20);
    for (const [token, value] of Object.entries(rootTokens)) {
      if (typographyAndShape.has(token)) continue;
      expect(command[token], token + ' drifted from style.css :root').toBe(value);
    }
  });

  it('defines every colour token for every theme', () => {
    const required = Object.keys(rootTokens);
    for (const id of ['bubu', 'sky', 'midnight']) {
      const tokens = hexTokens(themeBlock(themesCss, id));
      for (const token of required) expect(tokens[token], id + ' missing ' + token).toBeTruthy();
    }
  });
});

describe('theme contrast (WCAG AA for 13px text)', () => {
  const css = read('themes.css');

  const hex = (value: string): [number, number, number] => {
    const raw = value.replace('#', '');
    const full = raw.length === 3 ? [...raw].map((c) => c + c).join('') : raw;
    return [0, 2, 4].map((i) => parseInt(full.slice(i, i + 2), 16)) as [number, number, number];
  };
  const channel = (value: number): number => {
    const c = value / 255;
    return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  };
  const luminance = (value: string): number => {
    const [r, g, b] = hex(value);
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
  };
  const ratio = (a: string, b: string): number => {
    const one = luminance(a);
    const two = luminance(b);
    const [hi, lo] = one > two ? [one, two] : [two, one];
    return (hi + 0.05) / (lo + 0.05);
  };

  for (const id of ['command', 'bubu', 'sky', 'midnight']) {
    it(id + ' keeps text, accent and status colours readable on all surfaces', () => {
      const tokens = hexTokens(themeBlock(css, id));
      const surfaces = ['--bg-surface', '--bg-subtle', '--bg-canvas', '--bg-inset'].map((key) => tokens[key]!);
      for (const key of ['--text-1', '--text-2', '--text-3', '--text-4', '--accent', '--accent-ink']) {
        for (const surface of surfaces) {
          expect(ratio(tokens[key]!, surface), id + ' ' + key + ' on ' + surface).toBeGreaterThanOrEqual(4.5);
        }
      }
      // 主按钮：accent 底 + bg-surface 文字
      expect(ratio(tokens['--bg-surface']!, tokens['--accent']!)).toBeGreaterThanOrEqual(4.5);
      // 外壳：侧栏文字与强调光
      for (const shell of ['--bg-shell', '--bg-shell-2', '--bg-shell-3']) {
        expect(ratio(tokens['--text-on-shell']!, tokens[shell]!)).toBeGreaterThanOrEqual(4.5);
        expect(ratio(tokens['--accent-glow']!, tokens[shell]!)).toBeGreaterThanOrEqual(4.5);
      }
      // 状态色对：标签文字落在 wash 底上
      for (const key of ['--ok', '--warn', '--danger', '--info']) {
        expect(ratio(tokens[key]!, tokens[key + '-wash']!)).toBeGreaterThanOrEqual(4.5);
      }
      // 工作流拓扑状态色：深/浅外壳上都可读；command 仍是 mix 表达式，只强制另外三套
      for (const key of ['--flow-pending', '--flow-done', '--flow-running', '--flow-waiting', '--flow-failed']) {
        if (!tokens[key]) {
          expect(id, id + ' must define a literal ' + key).toBe('command');
          continue;
        }
        for (const shell of ['--bg-shell', '--bg-shell-2', '--bg-shell-3']) {
          expect(ratio(tokens[key]!, tokens[shell]!), id + ' ' + key + ' on ' + shell).toBeGreaterThanOrEqual(4.5);
        }
      }
      // 浅色主视觉上的深字：一二布布用 hero-ink，晴空用 text-1
      if (id === 'bubu' || id === 'sky') {
        const ink = tokens['--hero-ink'] ?? tokens['--text-1']!;
        for (const bg of ['--hero-bg-1', '--hero-bg-2', '--hero-bg-3']) {
          expect(ratio(ink, tokens[bg]!)).toBeGreaterThanOrEqual(4.5);
        }
      }
    });
  }
});

describe('appearance state', () => {
  beforeEach(() => {
    localStorage.clear();
    resetAppearance();
  });

  it('resolves the background from the theme when auto is selected', () => {
    expect(resolveBackground({ ...appearance, theme: 'bubu', background: 'auto' })).toBe('wallpaper');
    expect(resolveBackground({ ...appearance, theme: 'midnight', background: 'auto' })).toBe('plain');
    expect(resolveBackground({ ...appearance, background: 'grid' })).toBe('grid');
  });

  it('writes theme, background and wallpaper strength to the document root', () => {
    setTheme('bubu');
    expect(document.documentElement.dataset.theme).toBe('bubu');
    expect(document.documentElement.dataset.bg).toBe('wallpaper');
    setBackground('grid');
    expect(document.documentElement.dataset.bg).toBe('grid');
    setWallpaperStrength('strong');
    expect(document.documentElement.dataset.wallpaper).toBe('strong');
  });

  it('persists the selection and restores it', () => {
    setTheme('sky');
    setBackground('wallpaper');
    const stored = JSON.parse(localStorage.getItem(APPEARANCE_KEY)!) as { theme: string; background: string };
    expect(stored).toMatchObject({ theme: 'sky', background: 'wallpaper' });
    appearance.theme = 'midnight';
    expect(readAppearance().theme).toBe('sky');
    resetAppearance();
    expect(document.documentElement.dataset.theme).toBe('command');
    expect(document.documentElement.dataset.bg).toBe('plain');
  });

  it('ignores unknown stored values', () => {
    localStorage.setItem(APPEARANCE_KEY, JSON.stringify({ theme: 'neon', background: 'video', wallpaper: 3 }));
    expect(readAppearance()).toEqual({ theme: 'command', background: 'auto', wallpaper: 'standard' });
    applyAppearance();
    expect(document.documentElement.dataset.theme).toBe('command');
  });
});
