
import fs from 'node:fs';
import path from 'node:path';
const UA = 'TianqiongResearch/1.0 (local research fixture)';
const ASSETS = 'D:\\work\\天穹谋断\\破甲\\研判\\assets';
fs.mkdirSync(ASSETS, { recursive: true });
const plan = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const info = JSON.parse(fs.readFileSync('D:\\work\\天穹谋断\\_img_meta.json', 'utf8'));
function meta(em, k) { return (em?.[k]?.value || '').replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim(); }
const byTitle = {};
for (const p of Object.values(info)) if (p.title) byTitle[p.title.replace(/^File:/, '')] = p;

const out = [];
for (const item of plan) {
  const page = byTitle[item.file];
  if (!page || !page.imageinfo) { console.log('NOMETA ' + item.out); continue; }
  const ii = page.imageinfo[0];
  const em = ii.extmetadata || {};
  const dest = path.join(ASSETS, item.out);
  let ok = fs.existsSync(dest) && fs.statSync(dest).size > 20000;
  if (!ok) {
    const urls = [
      'https://commons.wikimedia.org/wiki/Special:FilePath/' + encodeURIComponent(item.file.replace(/ /g, '_')) + '?width=1600',
      ii.thumburl,
      ii.url,
    ].filter(Boolean);
    outer: for (let attempt = 0; attempt < 3; attempt++) {
      for (const u of urls) {
        try {
          const r = await fetch(u, { headers: { 'User-Agent': UA, 'Referer': 'https://commons.wikimedia.org/' }, redirect: 'follow', signal: AbortSignal.timeout(120000) });
          if (!r.ok) { console.log('  ' + r.status + ' ' + item.out); continue; }
          const buf = Buffer.from(await r.arrayBuffer());
          if (buf.length < 5000) { console.log('  tiny ' + item.out); continue; }
          fs.writeFileSync(dest, buf); ok = true;
          console.log('OK ' + item.out + ' ' + buf.length + 'B');
          break outer;
        } catch (e) { console.log('  err ' + item.out + ' ' + e.message); }
      }
      await new Promise(x => setTimeout(x, 8000));
    }
  } else console.log('SKIP ' + item.out);
  if (!ok) { console.log('FAIL ' + item.out); continue; }
  out.push({ out: item.out, file: item.file, license: meta(em, 'LicenseShortName'),
    artist: meta(em, 'Artist'), credit: meta(em, 'Credit'), desc: meta(em, 'ImageDescription').slice(0, 400),
    page: ii.descriptionurl, origUrl: ii.url, origW: ii.width, origH: ii.height });
  await new Promise(x => setTimeout(x, 3000));
}
fs.writeFileSync('D:\\work\\天穹谋断\\_img_sources_raw.json', JSON.stringify(out, null, 2), 'utf8');
console.log('DONE ' + out.length + '/' + plan.length);
