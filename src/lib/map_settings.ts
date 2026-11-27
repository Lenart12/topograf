import { derived, writable } from 'svelte/store';
import type { CreateMapBaseRequest, RasterType } from './api/dto';

// Paper long and short side in metres
const PAPER = { a5: [0.21, 0.148], a4: [0.297, 0.21], a3: [0.42, 0.297] };

export const map_settings = writable({
  velikost: 'a4' as 'a5' | 'a4' | 'a3' | 'custom',
  postavitev: 'l' as 'l' | 'p', // landscape or portrait, ignored for custom
  custom_w_cm: 29.7,
  custom_h_cm: 21,
  target_scale: 25000,
  // Map centre in WGS84, the area around it is computed by CoordSelector
  map_center_n: 45.79622469212008,
  map_center_e: 14.36317920687543,
  // Map area in D96/TM, set by CoordSelector (NaN until then)
  map_w: NaN,
  map_s: NaN,
  map_e: NaN,
  map_n: NaN,
  inside_border: undefined as boolean | undefined,
  raster_type: 'dtk50' as RasterType,
  zoom_adjust: 0,
  pas_mix_on: false,
  pas_mix: 100, // % of lidar hillshade multiplied over the base layer, when pas_mix_on
  epsg: 'EPSG:3794',
  edge_wgs84: true
});

// Fields every map request (preview, reambulation, create) shares
export const base_request = derived(map_settings, (s): CreateMapBaseRequest => {
  const [long, short] = s.velikost === 'custom' ? [0, 0] : PAPER[s.velikost];
  const [w, h] =
    s.velikost === 'custom'
      ? [s.custom_w_cm / 100, s.custom_h_cm / 100]
      : s.postavitev === 'l'
        ? [long, short]
        : [short, long];
  return {
    map_w: s.map_w,
    map_s: s.map_s,
    map_e: s.map_e,
    map_n: s.map_n,
    epsg: s.epsg,
    raster_type: s.raster_type,
    zoom_adjust: s.zoom_adjust,
    pas_mix: s.pas_mix_on ? s.pas_mix : 0,
    map_size_w_m: w,
    map_size_h_m: h
  };
});

// GURS tile levels in m/px, finest last. Mirrors the level choice in create_map/raster.py (get_raster_map_gurs)
const GURS_LEVEL_RES = [2.8, 1.4, 0.7, 0.28, 0.14, 0.07];
// Finest level with real detail, the orthophoto is about 0.25 m
export const GURS_MAX_DETAIL_RES = 0.28;

// m/px that PAS and POF will be fetched at for the current area
export const gurs_res = derived(map_settings, (s) => {
  const wanted = (s.map_e - s.map_w) / 3600;
  return GURS_LEVEL_RES.find((res) => res <= wanted) ?? GURS_LEVEL_RES[GURS_LEVEL_RES.length - 1];
});
