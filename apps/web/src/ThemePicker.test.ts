import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import ThemePicker from './ThemePicker.vue';
import { APPEARANCE_KEY, resetAppearance } from './theme';

let wrapper: VueWrapper | undefined;

beforeEach(() => {
  localStorage.clear();
  resetAppearance();
  document.body.innerHTML = '';
});

afterEach(() => {
  wrapper?.unmount();
  wrapper = undefined;
  document.body.innerHTML = '';
});

async function openPicker(): Promise<HTMLElement> {
  wrapper = mount(ThemePicker, { attachTo: document.body });
  await wrapper.find('.theme-trigger').trigger('click');
  const dialog = document.body.querySelector<HTMLElement>('.appearance-dialog');
  expect(dialog).toBeTruthy();
  return dialog!;
}

async function clickText(scope: ParentNode, text: string): Promise<void> {
  const button = Array.from(scope.querySelectorAll('button')).find((item) => item.textContent?.includes(text));
  expect(button, 'missing button: ' + text).toBeTruthy();
  button!.click();
  await flushPromises();
}

describe('ThemePicker', () => {
  it('opens as a modal dialog from the top bar trigger', async () => {
    wrapper = mount(ThemePicker, { attachTo: document.body });
    const trigger = wrapper.find('.theme-trigger');
    expect(trigger.attributes('aria-haspopup')).toBe('dialog');
    expect(trigger.attributes('aria-expanded')).toBe('false');
    await trigger.trigger('click');
    expect(document.body.querySelector('[role="dialog"]')?.getAttribute('aria-modal')).toBe('true');
    expect(trigger.attributes('aria-expanded')).toBe('true');
  });

  it('renders every theme with its own token preview', async () => {
    const dialog = await openPicker();
    const previews = dialog.querySelectorAll('.theme-mini');
    expect(Array.from(previews).map((item) => item.getAttribute('data-theme'))).toEqual(['command', 'bubu', 'sky', 'midnight']);
  });

  it('switches theme and background immediately, and persists them', async () => {
    const dialog = await openPicker();
    await clickText(dialog, '一二布布');
    expect(document.documentElement.dataset.theme).toBe('bubu');
    expect(document.documentElement.dataset.bg).toBe('wallpaper');

    await clickText(dialog, '网格');
    expect(document.documentElement.dataset.bg).toBe('grid');

    const stored = JSON.parse(localStorage.getItem(APPEARANCE_KEY)!) as { theme: string; background: string };
    expect(stored).toMatchObject({ theme: 'bubu', background: 'grid' });
  });

  it('enables wallpaper strength only for the wallpaper background', async () => {
    const dialog = await openPicker();
    const buttons = () => Array.from(dialog.querySelectorAll<HTMLButtonElement>('.strength-btn'));
    await clickText(dialog, '纯色');
    expect(buttons().every((item) => item.disabled)).toBe(true);

    await clickText(dialog, '壁纸');
    expect(buttons().some((item) => item.disabled)).toBe(false);
    await clickText(dialog, '浓');
    expect(document.documentElement.dataset.wallpaper).toBe('strong');
  });

  it('restores the default appearance', async () => {
    const dialog = await openPicker();
    await clickText(dialog, '夜航值守');
    expect(document.documentElement.dataset.theme).toBe('midnight');
    await clickText(dialog, '恢复默认');
    expect(document.documentElement.dataset.theme).toBe('command');
    expect(document.documentElement.dataset.bg).toBe('plain');
  });

  it('closes with Escape and returns focus to the trigger', async () => {
    const dialog = await openPicker();
    expect(dialog).toBeTruthy();
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    await flushPromises();
    await flushPromises();
    expect(document.body.querySelector('.appearance-dialog')).toBeNull();
    expect(document.activeElement).toBe(wrapper!.find('.theme-trigger').element);
  });
});