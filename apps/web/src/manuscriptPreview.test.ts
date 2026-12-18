import {it,expect} from 'vitest';
import {manuscriptPreview} from './manuscriptPreview';
it('renders editable-style mathematical previews and numbered display maths',()=>{
 const html=manuscriptPreview('其中 $x_i$ 为样本。\n\n$$\nz=\\frac{1}{N}\\sum_i x_i\n$$ (3)');
 expect(html).toContain('katex');expect(html).toContain('<math');expect(html).toContain('equation-number');expect(html).toContain('(3)');
});
it('renders registered artifact images while blocking remote images and raw HTML',()=>{
 const html=manuscriptPreview('![图1](artifact://art_1234567890abcdef)\n\n![跟踪](https://tracker.example/a.png)\n\n<img src="https://tracker.example/raw.png" onerror="alert(1)">');
 expect(html).toContain('/api/v1/artifacts/art_1234567890abcdef/download?inline=true');expect(html).not.toContain('tracker.example');expect(html).not.toContain('onerror');
});
it('renders bundled research assets from the archive while keeping remote images blocked',()=>{
 const html=manuscriptPreview('![战斧发射](assets/w02_1.jpg)\n\n![站内](/research-assets/w03_1.jpg)\n\n![远端](https://example.org/x.jpg)');
 expect(html).toContain('src="/research-assets/w02_1.jpg"');
 expect(html).toContain('src="/research-assets/w03_1.jpg"');
 expect(html).not.toContain('example.org');
});
it('does not allow math links to become active script URLs',()=>{
 const html=manuscriptPreview('$\\href{javascript:alert(1)}{点击}$');
 expect(html).not.toContain('href="javascript:');expect(html).not.toContain('<script');
});
