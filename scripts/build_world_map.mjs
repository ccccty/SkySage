// 生成内置世界地图 assets（apps/web/src/maps/world110m.ts）供 IntelMap 使用。
// 数据源：world-atlas@2 countries-110m.json（Natural Earth 110m，TopoJSON）。
// 用法：node scripts/build_world_map.mjs  （需要网络访问 unpkg；产物提交进仓库后即可离线运行）
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(__dirname, '..');
const W = 1000, H = 500;
function merc(lon, lat) {
  const clat = Math.max(-85, Math.min(85, lat));
  const x = ((lon + 180) / 360) * W;
  const rad = (clat * Math.PI) / 180;
  const y = ((1 - Math.log(Math.tan(Math.PI / 4 + rad / 2)) / Math.PI) / 2) * H;
  return [x, y];
}
const url = 'https://unpkg.com/world-atlas@2/countries-110m.json';
const res = await fetch(url, { signal: AbortSignal.timeout(30000) });
if (!res.ok) throw new Error('fetch failed ' + res.status);
const topo = await res.json();
function decodeArc(arc, t) {
  let x = 0, y = 0; const out = [];
  for (const [dx, dy] of arc) { x += dx; y += dy; out.push([x * t.scale[0] + t.translate[0], y * t.scale[1] + t.translate[1]]); }
  return out;
}
const arcs = topo.arcs.map((a) => decodeArc(a, topo.transform));
function pathOf(geometry) {
  let d = '';
  const polys = geometry.type === 'Polygon' ? [geometry.arcs] : geometry.arcs;
  for (const poly of polys) for (const ring of poly) {
    let first = true;
    for (const idx of ring) {
      const arc = arcs[Math.abs(idx)];
      const pts = idx < 0 ? arc.slice().reverse() : arc;
      for (const p of pts) { const [x, y] = merc(p[0], p[1]); d += (first ? 'M' : 'L') + x.toFixed(2) + ' ' + y.toFixed(2); first = false; }
    }
    d += 'Z';
  }
  return d;
}
const countries = [];
for (const g of topo.objects.countries.geometries) {
  if (!g.properties || !g.properties.name) continue;
  countries.push({ id: String(g.id), name: g.properties.name, d: pathOf(g) });
}
countries.sort((a, b) => a.name.localeCompare(b.name));
const outDir = path.join(root, 'apps', 'web', 'src', 'maps');
fs.mkdirSync(outDir, { recursive: true });
fs.writeFileSync(path.join(outDir, 'countries-110m.json'), JSON.stringify(topo), 'utf8');
const body = '// 世界地图底图（生成自 scripts/build_world_map.mjs；数据源 world-atlas@2 countries-110m.json，Natural Earth 110m）。\n'
  + '// 每条为 { id: ISO3166-1 数字码, name: 英文国名, d: SVG path }；path 已按 Mercator 投影烘焙到 viewBox "0 0 1000 500"。\n'
  + '// 本文件随仓库提交，运行时零外部请求、零 npm 依赖。\n\n'
  + 'export interface WorldCountry { id: string; name: string; d: string; }\n\n'
  + 'export const WORLD_COUNTRIES: WorldCountry[] = ' + JSON.stringify(countries) + ';\n';
fs.writeFileSync(path.join(outDir, 'world110m.ts'), body, 'utf8');
console.log('written', countries.length, 'countries -> apps/web/src/maps/world110m.ts');
