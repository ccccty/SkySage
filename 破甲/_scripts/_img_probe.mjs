
import fs from 'node:fs';
import path from 'node:path';

const API = 'https://commons.wikimedia.org/w/api.php';
const UA = 'TianqiongResearch/1.0 (local research fixture)';

async function j(url) {
  let last;
  for (let i = 0; i < 4; i++) {
    try {
      const r = await fetch(url, { headers: { 'User-Agent': UA }, signal: AbortSignal.timeout(30000) });
      if (r.status === 429) { await new Promise(x => setTimeout(x, 6000 * (i + 1))); last = new Error('HTTP 429'); continue; }
      if (!r.ok) throw new Error('HTTP ' + r.status + ' ' + url);
      return await r.json();
    } catch (e) { last = e; await new Promise(x => setTimeout(x, 4000 * (i + 1))); }
  }
  throw last;
}

export async function search(q, limit = 12) {
  const u = API + '?action=query&format=json&generator=search&gsrnamespace=6&gsrlimit=' + limit +
    '&gsrsearch=' + encodeURIComponent('filetype:bitmap ' + q) +
    '&prop=imageinfo&iiprop=url|size|extmetadata&iiurlwidth=1600';
  const d = await j(u);
  const pages = d.query?.pages ? Object.values(d.query.pages) : [];
  return pages.map(p => {
    const ii = p.imageinfo?.[0] || {};
    const em = ii.extmetadata || {};
    const g = k => (em[k]?.value || '').replace(/<[^>]+>/g, '').trim();
    return {
      title: p.title,
      w: ii.width, h: ii.height,
      thumb: ii.thumburl, url: ii.url,
      descUrl: ii.descriptionurl,
      license: g('LicenseShortName'),
      artist: g('Artist'),
      credit: g('Credit'),
      desc: g('ImageDescription').slice(0, 160),
    };
  }).filter(x => x.thumb);
}
export { j, API, UA };

const queries = process.argv.slice(2);
for (const q of queries) {
  await new Promise(r => setTimeout(r, 4000));
  console.log('\n===== ' + q + ' =====');
  try {
    const res = await search(q);
    for (const x of res) {
      const ok = /public domain|^pd|cc0|cc by/i.test(x.license || '');
      console.log((ok ? 'OK ' : '-- ') + x.title + ' | ' + x.license + ' | ' + x.w + 'x' + x.h + ' | ' + x.artist.slice(0,60));
    }
  } catch (e) { console.log('ERR ' + e.message); }
}
