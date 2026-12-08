import type { Layout, RasterType } from './api/dto';

// Pixels per metre of paper at 317.5 DPI, same as PX_PER_M in create_map/common.py
export const PX_PER_M = 317.5 / 0.0254;

// Paper the frame outside the map takes by WGS84 edge and grid: [top, sides, the labels band below the map]. Top and
// sides hold the grid labels and the WGS84 edge with its labels, or only a paper edge without them.
// Same as FRAME_M in create_map/layout.py
const FRAME_M = {
  wgs84_grid: [0.011, 0.0142, 0.0038],
  wgs84: [0.0092, 0.0108, 0.002],
  grid: [0.0071, 0.009, 0.0039],
  none: [0.0045, 0.005, 0]
};
// The footer below the labels band: a two line title and the paper edge, narrower paper gets a row above it for the title,
// below the bottom WGS84 λ labels
const FOOTER_M = 0.016;
const TWO_ROW_FOOTER_MAX_W_M = 0.2;
const TWO_ROW_FOOTER_TITLE_M = 0.011;
const TWO_ROW_FOOTER_LON_M = 0.0028;

export function round_px(m: number) {
  return Math.round(m * PX_PER_M);
}

// Paper margin around the map [top, right, bottom, left], same as grid_margin_m in create_map/layout.py
export function grid_margin_m(
  s: { edge_wgs84: boolean; epsg: string; raster_type: RasterType; layout: Layout },
  map_size_w_m: number
) {
  const grid = s.raster_type === 'dtk25' || s.epsg !== 'Brez'; // DTK25 maps always get the D48/GK grid
  const [top, side, band] =
    FRAME_M[s.edge_wgs84 ? (grid ? 'wgs84_grid' : 'wgs84') : grid ? 'grid' : 'none'];
  if (s.layout === 'full_page') return [top, side, top, side];
  const title =
    map_size_w_m < TWO_ROW_FOOTER_MAX_W_M ? TWO_ROW_FOOTER_TITLE_M + (s.edge_wgs84 ? TWO_ROW_FOOTER_LON_M : 0) : 0;
  return [top, side, band + FOOTER_M + title, side];
}

// Paper size in px, [top, right, bottom, left] margins in px, and map frame size in px.
// Keep in sync with grid_pixels in create_map/layout.py
export function grid_pixels(w_m: number, h_m: number, margin: number[]) {
  const map_px: [number, number] = [round_px(w_m), round_px(h_m)];
  const margin_px = margin.map(round_px);
  const grid_px: [number, number] = [
    map_px[0] - margin_px[1] - margin_px[3],
    map_px[1] - margin_px[0] - margin_px[2]
  ];
  return { map_px, margin_px, grid_px };
}

const SCALE_BAR_SIZES = [
  1000000, 500000, 200000, 100000, 50000, 20000, 10000, 5000, 2000, 1000, 500, 200, 100, 50, 20, 10, 5
];

// Keep in sync with scale_bar_size in create_map/layout.py
export function scale_bar_size(max_length_m: number, target_scale: number) {
  return SCALE_BAR_SIZES.find((s) => s / target_scale <= max_length_m) ?? max_length_m * target_scale;
}

// Rough widths at 317.5 DPI for the form's limits, same as create_map/layout.py: times.ttf 60 px is about 36 px a
// character in capitals, timesi.ttf 28 px about 11 in ordinary text. Wider text is shrunk to fit when drawn.
const TITLE_CHAR_PX = 36;
const INFO_CHAR_PX = 11;
// The usual widest fixed lines in timesi.ttf 28 px: Koord. sistem: D96/TM, WGS84 and a DTK source line
const INFO_W_PX = 366;
const SOURCE_W_PX = 725;
const LOGO_M = 0.008;

// Typical characters of each title line and of the extra source line, twice as many are accepted.
// Same as markings_char_limits in create_map/layout.py
export function markings_char_limits(
  s: { edge_wgs84: boolean; epsg: string; raster_type: RasterType; layout: Layout; target_scale: number },
  map_size_w_m: number,
  map_size_h_m: number,
  n_logos: number
) {
  const { map_px, grid_px: [gw] } = grid_pixels(map_size_w_m, map_size_h_m, grid_margin_m(s, map_size_w_m));
  let title_px: number, dodatno_px: number;
  if (s.layout === 'full_page') {
    const gap = round_px(0.004);
    const box_w = gw - 2 * round_px(0.003) - 2 * round_px(0.0015);
    [title_px, dodatno_px] = [box_w - n_logos * (round_px(LOGO_M) + gap), box_w];
  } else {
    const gap = 30;
    const scale_max_m = Math.min(map_px[0] >= map_px[1] ? 0.05 : 0.03, (gw / PX_PER_M) * (map_size_w_m < TWO_ROW_FOOTER_MAX_W_M ? 0.2 : 0.15));
    const info_w = round_px(scale_bar_size(scale_max_m, s.target_scale) / s.target_scale) + 10 + INFO_W_PX;
    const logos_w = n_logos * (round_px(LOGO_M) + gap);
    if (map_size_w_m < TWO_ROW_FOOTER_MAX_W_M) {
      // The title on its own row, the extra line beside the bottom map info line
      [title_px, dodatno_px] = [gw - logos_w, gw - info_w - gap];
    } else {
      // Map info left, sources right, as wide on both sides so the title between them stays centred
      const side = Math.max(info_w, SOURCE_W_PX, gw * 0.3);
      [title_px, dodatno_px] = [gw - 2 * (side + gap) - logos_w, side];
    }
  }
  return {
    max_title: Math.floor(Math.max(0, title_px) / TITLE_CHAR_PX),
    max_dodatno: Math.floor(Math.max(0, dodatno_px) / INFO_CHAR_PX)
  };
}
