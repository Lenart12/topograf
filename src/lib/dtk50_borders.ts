import type { LatLngTuple } from "leaflet";
import { booleanContains } from "@turf/boolean-contains";
import proj4 from "$lib/proj";

const _page = [6.6412, 3.2954, 6.6454, 3.6044, 6.6488, 3.9134, 6.6513, 4.2225, 6.653, 4.5317, 6.8321, 4.5301, 6.833, 4.8403, 6.833, 5.1505, 6.8321, 5.4607, 7.0113, 5.4623, 7.0096, 5.7735, 7.0071, 6.0847, 7.0037, 6.3958, 6.9995, 6.7069, 6.8204, 6.7012, 6.6414, 6.6956, 6.4623, 6.69, 6.2832, 6.6845, 6.2873, 6.3775, 6.1082, 6.373, 6.1115, 6.067, 5.9324, 6.0635, 5.7532, 6.0601, 5.7557, 5.756, 5.5765, 5.7536, 5.3973, 5.7512, 5.3989, 5.4489, 5.3997, 5.1467, 5.3997, 4.8444, 5.3989, 4.5422, 5.3973, 4.2399, 5.3949, 3.9377, 5.3917, 3.6356, 5.3877, 3.3334, 5.5668, 3.3282, 5.7459, 3.3228, 5.9249, 3.3174, 6.104, 3.312, 6.2831, 3.3065, 6.4622, 3.3009]
const _raster = [6.6, 3.3333, 6.6, 3.6667, 6.6, 4.0, 6.6, 4.3333, 6.6, 4.6667, 6.8, 4.6667, 6.8, 5.0, 6.8, 5.3333, 6.8, 5.6667, 7.0, 5.6667, 7.0, 6.0, 7.0, 6.3333, 7.0, 6.6667, 6.8, 6.6667, 6.6, 6.6667, 6.4, 6.6667, 6.4, 6.3333, 6.2, 6.3333, 6.2, 6.0, 6.0, 6.0, 5.8, 6.0, 5.8, 5.6667, 5.6, 5.6667, 5.4, 5.6667, 5.4, 5.3333, 5.4, 5.0, 5.4, 4.6667, 5.4, 4.3333, 5.4, 4.0, 5.4, 3.6667, 5.4, 3.3333, 5.6, 3.3333, 5.8, 3.3333, 6.0, 3.3333, 6.2, 3.3333, 6.4, 3.3333]
const _uncmp = (src: number[]): LatLngTuple[] => { const dst = []; while (src.length) dst.push(src.splice(0, 2) as LatLngTuple); dst.forEach(l => { l[0] += 40; l[1] += 10 }); return dst; }
export const { dtk50_pages_border, dtk50_raster_border } = { dtk50_pages_border: _uncmp(_page), dtk50_raster_border: _uncmp(_raster) };
// Map area [w, s, e, n] in D96/TM inside the DTK50 sheets. GeoJSON wants [lng, lat] and a closed ring
const dtk50_border = {
  type: 'Polygon' as const,
  coordinates: [[...dtk50_pages_border, dtk50_pages_border[0]].map(([lat, lng]) => [lng, lat])]
};
export function inside_dtk50(w: number, s: number, e: number, n: number) {
  const corners = [[w, s], [e, s], [e, n], [w, n], [w, s]].map((p) => proj4('EPSG:3794', 'EPSG:4326', p));
  return booleanContains(dtk50_border, { type: 'Polygon', coordinates: [corners] });
}
