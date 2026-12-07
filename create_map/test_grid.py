import io
import math
import os
import tempfile
import img2pdf
import numpy as np
import pikepdf
import pyproj
import rasterio.transform
from PIL import Image, ImageDraw
import common
import control_points
import dto
import layout
from create_map import draw_footer, draw_grid, draw_markings_box, georeference_pdf, get_grid_and_map, grid_label, grid_line_pixels, grid_lines, labelled_lines, markings_text
from raster import warp_to_bounds

assert grid_label(461000, True) == '⁴61' and grid_label(461500, True) == '⁴61,5' and grid_label(401000, False) == '01'
assert grid_label(99500, True) == '99,5' and grid_label(461050, False) == '61,05'

# Only whole km get labels, every few km when they are too close; every line when no whole km crosses the map
lines = [(v, None, None) for v in range(458500, 462001, 500)]
assert [l[0] for l in labelled_lines(lines, 0.1, 80)] == [459000, 460000, 461000, 462000]
assert [l[0] for l in labelled_lines(lines, 0.05, 80)] == [460000, 462000]
assert [l[0] for l in labelled_lines(lines[:1], 0.1, 80)] == [458500]

# A map smaller than the step falls back to a finer one with lines both ways
bounds = (458345.37, 99131.37, 458882.37, 99488.37)
step, eastings, northings = grid_lines(bounds, (537, 357), 'EPSG:3794', 2000)
assert step == 200 and [v for v, *_ in eastings] == [458400, 458600, 458800] and [v for v, *_ in northings] == [99200, 99400]

# 2 px lines centred on the line in both directions: pixels round(c) - 1 and round(c) of the grid
bounds = (458345.37, 99131.37, 458345.37 + 6715, 99131.37 + 4495)
map_img, grid_img, m2w, g2w, r2m, (gx, gy), _ = get_grid_and_map((0.297, 0.21), bounds, [0.011, 0.0142, 0.0195, 0.0142], dto.RasterType.DTK50, '', [], 0, 0, '')
draw_grid(map_img, grid_img, (gx, gy), bounds, m2w, g2w, r2m, 'EPSG:3794', 500, False, False)
black = (np.asarray(map_img) == 0).all(axis=2)
_, eastings, northings = grid_lines(bounds, grid_img.size, 'EPSG:3794', 500)
for v, (c, _), _ in eastings:
    assert list(np.nonzero(black[gy + 500, gx + round(c) - 3:gx + round(c) + 3])[0] - 3) == [-1, 0], v
for v, (_, r), _ in northings:
    assert list(np.nonzero(black[gy + round(r) - 3:gy + round(r) + 3, gx + 500])[0] - 3) == [-1, 0], v

# Out-of-bounds parts of a tilted grid line are masked, not clamped to column 0
on_line = grid_line_pixels((100, 100), [(460000, (-0.7, 100.0), (0.9, 0.0))], [], False)
assert on_line[88:, 0].sum() == 0

# Sub-km decimal north labels (with commas) stay outside the map raster
sub_bounds = (460000.0, 100000.0, 460500.0, 100350.0)
margin = layout.grid_margin_m(True, 'EPSG:3794', 0.297, 'footer')
map_img, grid_img, m2w, g2w, r2m, (gx, gy), _ = get_grid_and_map((0.297, 0.21), sub_bounds, margin, dto.RasterType.DTK50, '', [], 0, 0, '')
green = Image.new('RGB', grid_img.size, (0, 255, 0))
draw_grid(map_img, green, (gx, gy), sub_bounds, m2w, g2w, r2m, 'EPSG:3794', 1000, True, False)
arr = np.asarray(map_img)
_, sub_east, _ = grid_lines(sub_bounds, grid_img.size, 'EPSG:3794', 1000)
for _, _, (cn, _) in sub_east:
    x = gx + round(cn)
    patch = arr[gy:gy + 10, x - 30:x + 30]
    mask = np.ones((10, 60), bool)
    mask[:, 29:31] = False
    assert (patch[mask] == (0, 255, 0)).all()

# Control points centre within 0.26 px across fractional positions and never overwrite the 2 px map frame
gw, gh = grid_img.size
grid_rect = (gx, gy, gx + gw, gy + gh)
res_x, res_y = (sub_bounds[2] - sub_bounds[0]) / gw, (sub_bounds[3] - sub_bounds[1]) / gh
for frac in (0.0, 0.25, 0.5, 0.75, 0.99):
    img = Image.new('RGB', map_img.size, 'white')
    cfg = dto.ControlPointsConfig(
        cp_size=0.0025, cp_name_shadow=False, cp_center_dot=False,
        cp_line_start_offset=0.0005, cp_font=dto.ControlPointFont.SANS,
        cps=[dto.ControlPointOptions(e=sub_bounds[0] + (500 + frac) * res_x, n=sub_bounds[3] - (500 + frac) * res_y, name=' ', kind=dto.ControlPointKind.CIRCLE, color='#ff0000', color_line='#ff0000', connect_next=False)]
    )
    control_points.draw_control_points(img, m2w, grid_rect, cfg)
    w_arr = (255 - np.asarray(img)[:, :, 1]).astype(float)
    ys, xs = np.nonzero(w_arr > 0)
    cx = (w_arr[ys, xs] * (xs + 0.5)).sum() / w_arr[ys, xs].sum()
    cy = (w_arr[ys, xs] * (ys + 0.5)).sum() / w_arr[ys, xs].sum()
    assert abs(cx - (gx + 500 + frac)) <= 0.26 and abs(cy - (gy + 500 + frac)) <= 0.26

img = Image.new('RGB', map_img.size, 'white')
ImageDraw.Draw(img).rectangle((gx - 2, gy - 2, gx + gw + 1, gy + gh + 1), outline='black', width=2)
edge_cfg = dto.ControlPointsConfig(
    cp_size=0.0025, cp_name_shadow=False, cp_center_dot=False,
    cp_line_start_offset=0.0005, cp_font=dto.ControlPointFont.SANS,
    cps=[
        dto.ControlPointOptions(e=sub_bounds[0], n=(sub_bounds[1] + sub_bounds[3]) / 2, name=' ', kind=dto.ControlPointKind.CIRCLE, color='#ff0000', color_line='#ff0000', connect_next=False),
        dto.ControlPointOptions(e=sub_bounds[2], n=(sub_bounds[1] + sub_bounds[3]) / 2, name=' ', kind=dto.ControlPointKind.CIRCLE, color='#ff0000', color_line='#ff0000', connect_next=False),
        dto.ControlPointOptions(e=(sub_bounds[0] + sub_bounds[2]) / 2, n=sub_bounds[3], name=' ', kind=dto.ControlPointKind.CIRCLE, color='#ff0000', color_line='#ff0000', connect_next=False),
        dto.ControlPointOptions(e=(sub_bounds[0] + sub_bounds[2]) / 2, n=sub_bounds[1], name=' ', kind=dto.ControlPointKind.CIRCLE, color='#ff0000', color_line='#ff0000', connect_next=False),
    ]
)
control_points.draw_control_points(img, m2w, grid_rect, edge_cfg)
arr = np.asarray(img)
assert arr[gy:gy + gh, gx - 2:gx, 0].sum() == 0 and arr[gy:gy + gh, gx + gw:gx + gw + 2, 0].sum() == 0
assert arr[gy - 2:gy, gx:gx + gw, 0].sum() == 0 and arr[gy + gh:gy + gh + 2, gx:gx + gw, 0].sum() == 0

# Single logo + title is centred as a unit around the footer midpoint
with tempfile.TemporaryDirectory() as td:
    logo_fn = os.path.join(td, 'logo.png')
    Image.new('RGB', (120, 120), (0, 0, 0)).save(logo_fn)
    m_sl = layout.grid_margin_m(True, 'EPSG:3794', 0.297, 'footer')
    mp_sl, mpx_sl, (gw_sl, gh_sl) = layout.grid_pixels(0.297, 0.21, m_sl)
    r_sl = (mpx_sl[3], mpx_sl[0], mpx_sl[3] + gw_sl, mpx_sl[0] + gh_sl)
    bb_sl = r_sl[3] + 1 + 47
    im_base = Image.new('RGB', mp_sl, 'white')
    draw_footer(im_base, r_sl, bb_sl, (0, bb_sl), '', '', '', '', [' '], [], 25000, False, '')
    im_sl = Image.new('RGB', mp_sl, 'white')
    draw_footer(im_sl, r_sl, bb_sl, (0, bb_sl), 'Karta za orientacijo', '', logo_fn, '', [' '], [], 25000, False, '')
    group_cols = np.nonzero((np.asarray(im_sl) < 250).any(axis=2) & ~((np.asarray(im_base) < 250).any(axis=2)))[1]
    mid = (group_cols.min() + group_cols.max()) / 2
    assert abs(mid - (r_sl[0] + r_sl[2]) / 2) <= 3, (mid, (r_sl[0] + r_sl[2]) / 2)

# WGS84 minute markers land on the exact meridian intersection with the map frame edge and GeoPDF keeps 10 decimals
wgs_tr = pyproj.Transformer.from_crs(3794, 4326)
m_a2 = layout.grid_margin_m(True, 'Brez', 0.594, 'footer')
_, _, (gw2, gh2) = layout.grid_pixels(0.594, 0.42, m_a2)
b_a2 = (390000.0 - gw2 * 2, 90000.0 - gh2 * 2, 390000.0 + gw2 * 2, 90000.0 + gh2 * 2)
mi2, gi2, m2w2, g2w2, r2m2, (gx2, gy2), _ = get_grid_and_map((0.594, 0.42), b_a2, m_a2, dto.RasterType.DTK50, '', [], 0, 0, '')
draw_grid(mi2, gi2, (gx2, gy2), b_a2, m2w2, g2w2, r2m2, 'Brez', 1000, True, False)
arr2 = np.asarray(mi2)
w2, s2, e2, n2 = b_a2
nw2, ne2 = wgs_tr.transform(w2, n2), wgs_tr.transform(e2, n2)
band_row = gy2 - 2 - round(0.002 * common.PX_PER_M) + 5
black_cols = set(np.nonzero((arr2[band_row, gx2:gx2 + gw2] == 0).all(axis=1))[0])
for sec in range(math.ceil(nw2[1] * 60), math.floor(ne2[1] * 60) + 1):
    lo, hi = w2, e2
    for _ in range(40):
        mid = (lo + hi) / 2
        if wgs_tr.transform(mid, n2)[1] < sec / 60:
            lo = mid
        else:
            hi = mid
    exact_x = round((lo - w2) / (e2 - w2) * gw2)
    assert exact_x - 1 in black_cols and exact_x in black_cols

buf = io.BytesIO()
mi2.save(buf, format='png', dpi=(common.TARGET_DPI, common.TARGET_DPI))
buf.seek(0)
pdf_bytes = georeference_pdf(img2pdf.convert([buf], layout_fun=img2pdf.get_fixed_dpi_layout_fun((common.TARGET_DPI, common.TARGET_DPI))), [(mi2.size, (gx2, gy2, gx2 + gw2, gy2 + gh2), b_a2)])
with pikepdf.open(io.BytesIO(pdf_bytes)) as pdf:
    gpts = pdf.pages[0].VP[0].Measure.GPTS
    assert len(str(gpts[0]).split('.')[1]) >= 9

# Reambulation renders on blank base maps at full print resolution
with tempfile.TemporaryDirectory() as td:
    ov = Image.new('RGBA', (400, 400), (0, 0, 0, 0))
    ov.paste((255, 0, 0, 255), (199, 0, 201, 400))
    fn = os.path.join(td, '0' * 32 + '-line-460000_100000_461000_101000.png')
    ov.save(fn)
    m_b = layout.grid_margin_m(False, 'Brez', 0.21, 'full_page')
    _, gi_b, _, _, _, _, kept = get_grid_and_map((0.21, 0.21), (460000.0, 100000.0, 461000.0, 101000.0), m_b, dto.RasterType.EMPTY, '', [fn], 0, 0, os.path.join(td, 'in'))
    assert (np.asarray(gi_b)[:, :, 1] < 128).sum() > 0 and len(kept) == 2

# The mosaic lands on the exact bounds: a 1 px line at x 50..51 on bounds starting at x 10.5 splits over columns 39, 40
src = np.full((3, 100, 100), 255, np.uint8)
src[:, :, 50] = 0
mosaic = warp_to_bounds([(src, rasterio.transform.from_origin(0, 100, 1, 1), 'EPSG:3794')], (10.5, 10, 60.5, 90), 1)
dark = 255 - mosaic[0, 40].astype(int)
assert dark[39] > 50 and abs(dark[39] - dark[40]) < 10 and dark[38] < 50 and dark[41] < 50, dark[37:43]
print('ok')
