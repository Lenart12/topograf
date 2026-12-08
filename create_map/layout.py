import math
from common import PX_PER_M

# Paper the frame outside the map takes by (WGS84 edge, grid): (top, sides, the labels band below the map). Top and sides
# hold the grid labels and the WGS84 edge with its labels, or only a paper edge without them.
# Keep in sync with src/lib/layout.ts.
FRAME_M = {
    (True, True): (0.011, 0.0142, 0.0038),
    (True, False): (0.0092, 0.0108, 0.002), # The WGS84 band shrinks to 2 mm without grid labels in it
    (False, True): (0.0071, 0.009, 0.0039),
    (False, False): (0.0045, 0.005, 0),
}
# The footer below the labels band: a two line title at full size (2 × 67 px, 10.7 mm) and the paper edge (5 mm, see
# draw_footer), narrower paper gets a row above it for the title. That row starts below the bottom WGS84 λ labels and
# fits the full size title above four info lines (with magnetic north).
FOOTER_M = 0.016
TWO_ROW_FOOTER_MAX_W_M = 0.2
TWO_ROW_FOOTER_TITLE_M = 0.011
TWO_ROW_FOOTER_LON_M = 0.0028

def grid_margin_m(edge_wgs84: bool, epsg: str, map_size_w_m: float, layout: str) -> list[float]:
    """Paper margin around the map [top, right, bottom, left]. Keep in sync with grid_margin_m in src/lib/layout.ts."""
    top, side, band = FRAME_M[edge_wgs84, epsg != 'Brez']
    if layout == 'full_page':
        return [top, side, top, side]
    title = TWO_ROW_FOOTER_TITLE_M + (TWO_ROW_FOOTER_LON_M if edge_wgs84 else 0)
    bottom = band + FOOTER_M + (title if map_size_w_m < TWO_ROW_FOOTER_MAX_W_M else 0)
    return [top, side, bottom, side]

def round_px(m: float) -> int:
    """Metres on paper to pixels, matching JavaScript's Math.round (half up) so frontend and backend agree."""
    return math.floor(m * PX_PER_M + 0.5)

def grid_pixels(map_size_w_m: float, map_size_h_m: float, grid_margin: list[float]):
    """Paper size in px, [top, right, bottom, left] margins in px, and map frame size in px.
    Keep in sync with grid_pixels in src/lib/layout.ts."""
    map_px = [round_px(map_size_w_m), round_px(map_size_h_m)]
    margin_px = [round_px(m) for m in grid_margin]
    grid_px = [map_px[0] - margin_px[1] - margin_px[3], map_px[1] - margin_px[0] - margin_px[2]]
    return map_px, margin_px, grid_px

SCALE_BAR_SIZES = (1000000, 500000, 200000, 100000, 50000, 20000, 10000, 5000, 2000, 1000, 500, 200, 100, 50, 20, 10, 5)

def scale_bar_size(max_length_m: float, target_scale: int) -> float:
    """The largest round distance in meters whose scale bar fits max_length_m of paper.
    Keep in sync with scale_bar_size in src/lib/layout.ts."""
    return next((s for s in SCALE_BAR_SIZES if s / target_scale <= max_length_m), max_length_m * target_scale)

# Rough widths at 317.5 DPI for the form's limits: times.ttf 60 px is about 36 px a character in capitals, timesi.ttf
# 28 px about 11 in ordinary text. Wider text is shrunk to fit when drawn.
TITLE_CHAR_PX = 36
INFO_CHAR_PX = 11
# The usual widest fixed lines in timesi.ttf 28 px: Koord. sistem: D96/TM, WGS84 and a DTK source line. Wider ones
# (UTM, OTM/OSM with PAS) also get the title shrunk.
INFO_W_PX = 366
SOURCE_W_PX = 725
LOGO_M = 0.008

def markings_char_limits(map_size_w_m: float, map_size_h_m: float, edge_wgs84: bool, epsg: str, raster_type: str,
                         target_scale: int, layout: str, n_logos: int) -> tuple[int, int]:
    """Typical characters of each title line and of the extra source line (max_title, max_dodatno), twice as many are
    accepted.
    Keep in sync with markings_char_limits in src/lib/layout.ts."""
    margin = grid_margin_m(edge_wgs84, 'EPSG:3912' if raster_type == 'dtk25' else epsg, map_size_w_m, layout)
    map_px, _, (gw, _) = grid_pixels(map_size_w_m, map_size_h_m, margin)
    if layout == 'full_page':
        gap = round_px(0.004)
        box_w = gw - 2 * round_px(0.003) - 2 * round_px(0.0015)
        title_px, dodatno_px = box_w - n_logos * (round_px(LOGO_M) + gap), box_w
    else:
        gap = 30
        scale_max_m = min(0.05 if map_px[0] >= map_px[1] else 0.03, gw / PX_PER_M * (0.2 if map_size_w_m < TWO_ROW_FOOTER_MAX_W_M else 0.15))
        info_w = round_px(scale_bar_size(scale_max_m, target_scale) / target_scale) + 10 + INFO_W_PX
        logos_w = n_logos * (round_px(LOGO_M) + gap)
        if map_size_w_m < TWO_ROW_FOOTER_MAX_W_M:
            # The title on its own row, the extra line beside the bottom map info line
            title_px, dodatno_px = gw - logos_w, gw - info_w - gap
        else:
            # Map info left, sources right, as wide on both sides so the title between them stays centred
            side = max(info_w, SOURCE_W_PX, gw * 0.3)
            title_px, dodatno_px = gw - 2 * (side + gap) - logos_w, side
    return int(max(0, title_px) // TITLE_CHAR_PX), int(max(0, dodatno_px) // INFO_CHAR_PX)
