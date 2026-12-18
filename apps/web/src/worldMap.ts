// 世界地图投影工具（自包含，零依赖）。
// 底图路径 world110m.ts 已在生成时按 Mercator 烘焙到 viewBox "0 0 1000 500"；
// 打点也用同一投影，保证标记与底图严格对齐。
export { WORLD_COUNTRIES } from './maps/world110m';

export const MAP_W = 1000;
export const MAP_H = 500;

export interface MapPoint { x: number; y: number; }

export function project(lon: number, lat: number): MapPoint {
  const clat = Math.max(-85, Math.min(85, lat));
  const x = ((lon + 180) / 360) * MAP_W;
  const rad = (clat * Math.PI) / 180;
  const y = ((1 - Math.log(Math.tan(Math.PI / 4 + rad / 2)) / Math.PI) / 2) * MAP_H;
  return { x, y };
}
