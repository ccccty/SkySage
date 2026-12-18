import { createApp } from 'vue';
import PlatformRoot from './PlatformRoot.vue';
import './style.css';
import './workspace.css';
import './workbench-theme.css';
import './themes.css';
import { applyAppearance } from './theme';

// 先落 <html data-theme/data-bg/data-wallpaper>，再挂载；index.html 的首屏脚本做同一件事，
// 这里保证脚本未执行（被 CSP 拦、旧页面缓存）时也能回到一致状态。
applyAppearance();
createApp(PlatformRoot).mount('#app');
