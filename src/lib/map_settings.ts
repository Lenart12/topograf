import { derived, writable } from 'svelte/store';
import proj4 from '$lib/proj';
import { inside_dtk50 } from '$lib/dtk50_borders';
import type { BoxCorner, CreateMapBaseRequest, Layout, RasterType } from './api/dto';

// Paper long and short side in metres
export const PAPER = { a5: [0.21, 0.148], a4: [0.297, 0.21], a3: [0.42, 0.297] };

const INITIAL = {
  velikost: 'a4' as 'a5' | 'a4' | 'a3' | 'custom',
  postavitev: 'l' as 'l' | 'p', // landscape or portrait, ignored for custom
  custom_w_cm: 29.7,
  custom_h_cm: 21,
  target_scale: 25000,
  // Map centre in WGS84, the area around it follows from the paper, frame and scale (sheet_bounds)
  map_center_n: 45.79622469212008,
  map_center_e: 14.36317920687543,
  raster_type: 'dtk50' as RasterType,
  zoom_adjust: 0,
  pas_mix_on: false,
  pas_mix: 100, // % of lidar hillshade multiplied over the base layer, when pas_mix_on
  epsg: 'EPSG:3794',
  edge_wgs84: true,
  layout: 'footer' as Layout,
  box_corner: 'se' as BoxCorner, // where the markings box goes in the full page layout
  mag_north: false // magnetic north lines over the map
};
export type MapSettings = typeof INITIAL;
export const map_settings = writable(INITIAL);

// Reambulation layers drawn over the raster. Files, so kept out of map_settings and the requests derived from it
export const reambulation_layers = writable<FileList | undefined>();

// Paper width and height in metres
export function paper_size(s: MapSettings) {
  if (s.velikost === 'custom') return [s.custom_w_cm / 100, s.custom_h_cm / 100];
  const [long, short] = PAPER[s.velikost];
  return s.postavitev === 'l' ? [long, short] : [short, long];
}

// Map area in D96/TM [w, s, e, n]: the paper inside the margins at the scale, around the centre, rounded to metres
export function sheet_bounds(s: MapSettings) {
  const [w, h] = paper_size(s);
  const m = grid_margin_m(s, w);
  const half_w = ((w - m[1] - m[3]) * s.target_scale) / 2;
  const half_h = ((h - m[0] - m[2]) * s.target_scale) / 2;
  const [e, n] = proj4('EPSG:4326', 'EPSG:3794', [s.map_center_e, s.map_center_n]);
  return [e - half_w, n - half_h, e + half_w, n + half_h].map(Math.round);
}

// Fields every map request (preview, reambulation, create) shares
export const base_request = derived(map_settings, (s): CreateMapBaseRequest => {
  const [w, h] = paper_size(s);
  const [map_w, map_s, map_e, map_n] = sheet_bounds(s);
  return {
    map_w,
    map_s,
    map_e,
    map_n,
    epsg: s.epsg,
    raster_type: s.raster_type,
    zoom_adjust: s.zoom_adjust,
    pas_mix: s.pas_mix_on ? s.pas_mix : 0,
    map_size_w_m: w,
    map_size_h_m: h
  };
});

export const inside_border = derived(base_request, (r) => inside_dtk50(r.map_w, r.map_s, r.map_e, r.map_n));

// Paper the frame outside the map takes by WGS84 edge and grid: [top, sides, the labels band below the map]. Top and
// sides hold the grid labels and the WGS84 edge with its labels, or only a paper edge without them.
// Same as FRAME_M in create_map/common.py
const FRAME_M = {
  wgs84_grid: [0.011, 0.0142, 0.0038],
  wgs84: [0.0092, 0.0108, 0.002],
  grid: [0.0071, 0.009, 0.0039],
  none: [0.0045, 0.005, 0]
};
// The footer below the labels band: a two line title and the paper edge, narrower paper gets a row above it for the title
const FOOTER_M = 0.0157;
const TWO_ROW_FOOTER_MAX_W_M = 0.2;
const TWO_ROW_FOOTER_TITLE_M = 0.011;

// Paper margin around the map [top, right, bottom, left], same as grid_margin_m in create_map/common.py
export function grid_margin_m(s: MapSettings, map_size_w_m: number) {
  const grid = s.raster_type === 'dtk25' || s.epsg !== 'Brez'; // DTK25 maps always get the D48/GK grid
  const [top, side, band] =
    FRAME_M[s.edge_wgs84 ? (grid ? 'wgs84_grid' : 'wgs84') : grid ? 'grid' : 'none'];
  if (s.layout === 'full_page') return [top, side, top, side];
  const title = map_size_w_m < TWO_ROW_FOOTER_MAX_W_M ? TWO_ROW_FOOTER_TITLE_M : 0;
  return [top, side, band + FOOTER_M + title, side];
}

// GURS tile levels in m/px, finest last. Mirrors the level choice in create_map/raster.py (get_raster_map_gurs)
const GURS_LEVEL_RES = [2.8, 1.4, 0.7, 0.28, 0.14, 0.07];
// Finest level with real detail, the orthophoto is about 0.25 m
export const GURS_MAX_DETAIL_RES = 0.28;

// m/px that PAS and POF will be fetched at for the current area
export const gurs_res = derived(base_request, (r) => {
  const wanted = (r.map_e - r.map_w) / 3600;
  return GURS_LEVEL_RES.find((res) => res <= wanted) ?? GURS_LEVEL_RES[GURS_LEVEL_RES.length - 1];
});
