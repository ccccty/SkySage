
import fs from 'node:fs/promises';

const BASE = 'https://i.utenet.cn';
const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const outDir = 'D:/work/天穹谋断/破甲';

const html = await (await fetch(BASE + '/', { headers: { 'User-Agent': UA } })).text();
await fs.writeFile(outDir + '/_raw/index.html', html, 'utf8');
const scripts = [...html.matchAll(/(?:src|href)="(\/static\/[^"]+\.(?:js|css))"/g)].map(m => m[1]);
const uniq = [...new Set(scripts)];
console.log('SCRIPTS', uniq.length);
console.log(uniq.join('\n'));

// download all js chunks
let total = 0;
for (const p of uniq.filter(s => s.endsWith('.js'))) {
  try {
    const r = await fetch(BASE + p, { headers: { 'User-Agent': UA } });
    const b = Buffer.from(await r.arrayBuffer());
    const name = p.split('/').pop();
    await fs.writeFile(outDir + '/js/' + name, b);
    total += b.length;
  } catch (e) { console.log('FAIL', p, e.message); }
}
console.log('JS BYTES', total);
