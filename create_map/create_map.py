import argparse
import datetime
from decimal import Decimal
import json
import logging
import math
import numpy as np
import os
import sys
import tempfile
import traceback
import zipfile
import img2pdf
import io
import pikepdf
import pyproj
import pyproj.enums
import rasterio.plot
import rasterio.transform
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pygeomag import GeoMag
import common
import dto
from common import logger, TARGET_DPI, PX_PER_M, PDF_AUTHOR, SITE_HOST, USE_CACHE, get_cache_dir, deg_to_deg_min_sec, write_atomic, UPLOAD_IMAGE_FORMATS
from layout import SOURCE_W_PX, TWO_ROW_FOOTER_MAX_W_M, grid_margin_m, grid_pixels, round_px, scale_bar_size
from control_points import draw_control_points
from cp_report import create_control_point_report
from progress import ProgressTracker, NoProgress, ProgressError
from raster import GURS_WMTS_URL, get_raster_map, mix_pas, reambulate_raster, prune_caches

def get_grid_and_map(map_size_m: tuple[float], map_bounds: tuple[float], grid_margin: list[float], raster_type: dto.RasterType, raster_folder: str, reambulation_layers: list[str], zoom_adjust: int, pas_mix: int, inputs_dir: str, pt: ProgressTracker = NoProgress):
    """
    Returns the map image, the grid image, the transformers for converting between the map and the world, and the
    grid's top left corner in the map's pixels.

    Parameters
    ----------
    map_size_m : tuple (width, height)
        The size of the map in meters.
    map_bounds : tuple (west, south, east, north)
        The bounds of the map in EPSG:3794.
    grid_margin : list [top, right, bottom, left]
        The paper margin around the grid in meters.
    raster_folder : str
        The folder containing the raster files.
    """
    pt.step(0)
    # Convert from meters to pixels
    target_pxpm = PX_PER_M
    real_to_map_tr = rasterio.transform.AffineTransformer(
        rasterio.transform.from_bounds(
            0, map_size_m[1],
            map_size_m[0], 0,
            map_size_m[0] * target_pxpm,
            map_size_m[1] * target_pxpm)
            )

    # Calculate the size of the map and grid in pixels, matching src/lib/map_settings.ts
    map_size_px, grid_margin_px, grid_size_px = grid_pixels(map_size_m[0], map_size_m[1], grid_margin)
    map_img = Image.new('RGB', map_size_px, 0xFFFFFF)

    # Get the raster map at print resolution, then overlay reambulation layers at full DPI
    kept_layers = [] # Reambulation layers as drawn, saved in inputs_dir
    if raster_folder != '':
        grid_raster = get_raster_map(raster_type, raster_folder, zoom_adjust, map_bounds, pt.sub(0.1, 0.5))
        grid_img = Image.fromarray(rasterio.plot.reshape_as_image(grid_raster), 'RGB')
        grid_img = grid_img.resize(grid_size_px, resample=Image.Resampling.LANCZOS)
        pt.step(0.55)
    else:
        logger.info('Skipping raster map.')
        grid_img = Image.new('RGB', grid_size_px, 0xFFFFFF)
        pt.step(0.55)

    if len(reambulation_layers) > 0:
        pt.msg('Reambulacija karte')
        grid_img, kept_layers = reambulate_raster(grid_img, map_bounds, reambulation_layers, inputs_dir, pt.sub(0.55, 0.9))
    else:
        pt.step(0.9)

    if pas_mix > 0 and raster_type != dto.RasterType.PAS:
        pt.msg('Mešanje lidar senčenja')
        grid_img = mix_pas(grid_img, map_bounds, pas_mix, pt.sub(0.9, 0.95))

    # Create a transformer for converting between the grid and the world
    grid_to_world_tr = rasterio.transform.AffineTransformer(rasterio.transform.from_bounds(*map_bounds, *grid_img.size))

    # Create a transformer for converting between the map and the world: the grid's pixel edges extended by the margins
    w, s, e, n = map_bounds
    res_x, res_y = (e - w) / grid_size_px[0], (n - s) / grid_size_px[1]
    map_to_world_tr = rasterio.transform.AffineTransformer(rasterio.transform.from_bounds(
        w - grid_margin_px[3] * res_x, s - grid_margin_px[2] * res_y,
        e + grid_margin_px[1] * res_x, n + grid_margin_px[0] * res_y, *map_img.size))

    # Add a helper function that swaps returned columns and rows
    def add_colrow_to_transformer(tr):
        tr.colrow = lambda x, y: tr.rowcol(x, y)[::-1]
        return tr

    logger.info(f'Created map and grid images. ({map_size_px} - {map_bounds})')

    pt.step(1)
    return map_img, grid_img, add_colrow_to_transformer(map_to_world_tr), add_colrow_to_transformer(grid_to_world_tr), add_colrow_to_transformer(real_to_map_tr), (grid_margin_px[3], grid_margin_px[0]), kept_layers


GRID_FALLBACK_STEPS = (1000, 500, 200, 100, 50, 20, 10) # For maps narrower or lower than the chosen step
GRID_MASK_RADIUS_PX = 6 # A grid line shows the map darkened instead of black this close to dark map detail
SUPERSCRIPT = str.maketrans('0123456789', '⁰¹²³⁴⁵⁶⁷⁸⁹')

def grid_lines(bounds, size, epsg, step):
    """Lines of the epsg grid over an image of size px covering bounds (D96/TM). Returns the step and the eastings
    and northings, each as its value and its south and north (west and east) ends in pixel edge coordinates. A map
    narrower or lower than step gets the next finer step that crosses it both ways."""
    w, s, e, n = bounds
    to_grid = pyproj.Transformer.from_crs(3794, int(epsg.split(':')[1]), always_xy=True)
    to_d96 = pyproj.Transformer.from_crs(int(epsg.split(':')[1]), 3794, always_xy=True)
    corners = [to_grid.transform(x, y) for x in (w, e) for y in (s, n)]
    lo = [min(c[i] for c in corners) for i in (0, 1)]
    hi = [max(c[i] for c in corners) for i in (0, 1)]

    def px(x, y):
        x, y = to_d96.transform(x, y)
        return (x - w) / (e - w) * size[0], (n - y) / (n - s) * size[1]

    for step in [step, *(f for f in GRID_FALLBACK_STEPS if f < step)]:
        values = [range(math.ceil(lo[i] / step) * step, math.floor(hi[i] / step) * step + 1, step) for i in (0, 1)]
        eastings = [(v, px(v, lo[1]), px(v, hi[1])) for v in values[0]]
        northings = [(v, px(lo[0], v), px(hi[0], v)) for v in values[1]]
        eastings = [l for l in eastings if 0 < (l[1][0] + l[2][0]) / 2 < size[0]]
        northings = [l for l in northings if 0 < (l[1][1] + l[2][1]) / 2 < size[1]]
        if eastings and northings:
            break
    return step, eastings, northings

def labelled_lines(lines, px_per_m, min_px):
    """The lines that get a label: the whole km, every km or every few km so the labels are min_px apart. A map
    smaller than a km labels every line."""
    km = [l for l in lines if l[0] % 1000 == 0]
    every = 1000
    while every * px_per_m < min_px:
        every += 1000
    return [l for l in km if l[0] % every == 0] or km or lines

def grid_label(v, superscript):
    """km within 100 km (decimals between whole km), the 100 km digit in front in superscript when asked and not 0"""
    km = f'{v % 100000 / 1000:06.3f}'.rstrip('0').rstrip('.').replace('.', ',')
    hundred = v // 100000 % 10
    return (str(hundred).translate(SUPERSCRIPT) if superscript and hundred else '') + km

def grow(a, r):
    """Boolean image a with every True pixel grown to the (2r + 1) px square around it"""
    for _ in range(2):
        b = a.copy()
        for d in range(1, r + 1):
            b[d:] |= a[:-d]
            b[:-d] |= a[d:]
        a = b.T
    return a

def grid_line_pixels(size, eastings, northings, raster_km_lines):
    """The grid lines' pixels, 2 px wide and centred on the line: in each row (column) pixels round(c) - 1 and round(c).
    raster_km_lines: the whole km lines are printed on the raster and left out."""
    w, h = size
    on_line = np.zeros((h, w), bool)
    rows, cols = np.arange(h), np.arange(w)
    for v, (c0, r0), (c1, r1) in eastings:
        if not (raster_km_lines and v % 1000 == 0):
            c = np.round(c0 + (c1 - c0) * (rows + 0.5 - r0) / (r1 - r0)).astype(int)
            for col in (c - 1, c):
                inside = (col >= 0) & (col < w)
                on_line[rows[inside], col[inside]] = True
    for v, (c0, r0), (c1, r1) in northings:
        if not (raster_km_lines and v % 1000 == 0):
            r = np.round(r0 + (r1 - r0) * (cols + 0.5 - c0) / (c1 - c0)).astype(int)
            for row in (r - 1, r):
                inside = (row >= 0) & (row < h)
                on_line[row[inside], cols[inside]] = True
    return on_line

def draw_grid_lines(img, on_line):
    """img with the grid lines black, but the map darkened instead within GRID_MASK_RADIUS_PX of dark detail"""
    rgb = np.asarray(img.convert('RGB'))
    near = on_line & grow((rgb < 20).all(axis=2), GRID_MASK_RADIUS_PX)
    out = rgb.copy()
    out[on_line] = 0
    out[near] = np.clip(rgb[near].astype(np.int16) - 90, 0, 255)
    return Image.fromarray(out)

def grid_labels(eastings, northings, px_per_m, font, label_w):
    """The labelled eastings and northings as (text, one end, other end), the first and last with the 100 km digit, and
    the northings' font: beside the map there is room for labels label_w wide, so when a map under a km needs wider
    ones with decimals, they all shrink to fit"""
    def line_labels(lines):
        lines = labelled_lines(lines, px_per_m, label_w + 20)
        return [(grid_label(v, i in (0, len(lines) - 1)), end0, end1) for i, (v, end0, end1) in enumerate(lines)]

    east, north = line_labels(eastings), line_labels(northings)
    widest = max(font.getlength(txt) for txt, _, _ in north)
    return east, north, font if widest <= label_w else font.font_variant(size=int(font.size * label_w / widest))

def draw_grid(map_img, grid_img, grid_xy, bounds, map_to_world_tr, grid_to_world_tr, real_to_map_tr, epsg, grid_step, edge_wgs84, raster_km_lines, pt: ProgressTracker = NoProgress):
    """The map raster with its grid lines at grid_xy on the map, its frame and the labels around it. raster_km_lines:
    the whole km lines are printed on the raster, only their labels are drawn. Returns the bottom of the frame and its
    labels, and the right and bottom edge of the SW longitude label, in pixels."""
    map_draw = ImageDraw.Draw(map_img)
    gx, gy = grid_xy
    gw, gh = grid_img.size
    grid_font = ImageFont.truetype('timesi.ttf', 48)
    label_w = grid_font.getlength('⁸88') # The frame beside the map fits labels this wide
    border_bottom_px = 0
    labels = [] # Grid labels (xy, text, anchor, font), drawn last with a white outline that parts them from the ticks
    pt.step(0)

    if epsg != 'Brez':
        logger.info(f'Drawing coordinate system. - ({epsg})')
        _, eastings, northings = grid_lines(bounds, grid_img.size, epsg, grid_step)
        grid_img = draw_grid_lines(grid_img, grid_line_pixels(grid_img.size, eastings, northings, raster_km_lines))
    pt.step(0.3)

    logger.info('Drawing grid.')
    map_img.paste(grid_img, grid_xy)
    # The 2 px frame just outside the raster, which is all map: the area the GeoPDF georeferences
    grid_border = (gx - 2, gy - 2, gx + gw + 1, gy + gh + 1)
    map_draw.rectangle(grid_border, outline='black', width=2)
    pt.step(0.4)

    if epsg != 'Brez':
        east, north, north_font = grid_labels(eastings, northings, gw / (bounds[2] - bounds[0]), grid_font, label_w)
        for txt, (cs, _), (cn, _) in east:
            labels.append(((gx + round(cs), grid_border[3] + 4), txt, 'mt', grid_font))
            labels.append(((gx + round(cn), grid_border[1] - 4), txt, 'mb', grid_font))
        pt.step(0.5)
        for txt, (_, rw), (_, r_e) in north:
            labels.append(((grid_border[0] - 3, gy + round(rw)), txt, 'rm', north_font))
            labels.append(((grid_border[2] + 3, gy + round(r_e)), txt, 'lm', north_font))
        pt.step(0.6)
        border_bottom_px = grid_font.getbbox('⁸88')[3] + 5
    else:
        logger.info('Skipping coordinate system drawing.')
        pt.step(0.6)
    
    # Draw the edge of the map in WGS84
    if edge_wgs84:
        pt.step(0.7)
        logger.info('Drawing WGS84 edge.')
        # Outer edge; the band between the frames fits the grid labels, without a grid only the minute markers
        if epsg != 'Brez':
            border_margins = [px*1.1 for px in grid_font.getbbox('⁸88')][2:]
        else:
            border_margins = [0.002 * PX_PER_M] * 2
        wgs_border = tuple(round(v) for v in (grid_border[0] - border_margins[0], grid_border[1] - border_margins[1], grid_border[2] + border_margins[0], grid_border[3] + border_margins[1]))
        map_draw.rectangle(wgs_border, outline='black', width=2)

        # Filled pixel rectangles, corners included: unlike a 2 px wide line they don't shift with the drawing direction
        bar = lambda x0, y0, x1, y1: map_draw.rectangle((x0, y0, x1, y1), fill='black')

        # Extend the map frame's 2 px to the border
        bar(grid_border[0], wgs_border[1], grid_border[0] + 1, wgs_border[3])
        bar(grid_border[2] - 1, wgs_border[1], grid_border[2], wgs_border[3])
        bar(wgs_border[0], grid_border[1], wgs_border[2], grid_border[1] + 1)
        bar(wgs_border[0], grid_border[3] - 1, wgs_border[2], grid_border[3])

        def a4_draw_text_rotate(xy, xof, yof, text, angle, font):
            # Draw text with rotation
            size = font.getbbox(text)
            text_img = Image.new('RGBA', (size[2] - size[0], size[3] - size[1]), 0)
            text_draw = ImageDraw.Draw(text_img)
            text_draw.text((0, 0), text, font=font, anchor='lt', fill='black')
            text_img = text_img.rotate(angle, expand=True)
            map_img.paste(text_img, (int(xy[0] + xof * text_img.width), int(xy[1] + yof * text_img.height)), text_img)

        crs_from = pyproj.CRS.from_epsg(3794)
        crs_to = pyproj.CRS.from_epsg(4326)
        wgs_tr = pyproj.Transformer.from_crs(crs_from, crs_to)

        txt_lat = lambda lat: f'φ = {deg_to_deg_min_sec(lat)}'
        txt_lon = lambda lon: f'λ = {deg_to_deg_min_sec(lon)}'

        # Show NW corner
        wgs_nw = wgs_tr.transform(*grid_to_world_tr.xy(0, 0, offset='ul'))
        a4_draw_text_rotate((wgs_border[0] - 5, grid_border[1]), -1, 0, txt_lat(wgs_nw[0]), 90, grid_font)
        map_draw.text((grid_border[0], wgs_border[1] - 5), txt_lon(wgs_nw[1]), fill='black', align='center', anchor='lb', font=grid_font)

        # Show NE corner
        wgs_ne = wgs_tr.transform(*grid_to_world_tr.xy(0, grid_img.size[0], offset='ul'))
        a4_draw_text_rotate((wgs_border[2] + 5, grid_border[1]), 0, 0, txt_lat(wgs_ne[0]), -90, grid_font)
        map_draw.text((grid_border[2], wgs_border[1] - 5), txt_lon(wgs_ne[1]), fill='black', align='center', anchor='rb', font=grid_font)

        # Show SE corner
        wgs_se = wgs_tr.transform(*grid_to_world_tr.xy(grid_img.size[1], grid_img.size[0], offset='ul'))
        a4_draw_text_rotate((wgs_border[2] + 5, grid_border[3] + 1), 0, -1, txt_lat(wgs_se[0]), -90, grid_font)
        map_draw.text((grid_border[2], wgs_border[3] + 5), txt_lon(wgs_se[1]), fill='black', align='center', anchor='rt', font=grid_font)

        # Show SW corner
        wgs_sw = wgs_tr.transform(*grid_to_world_tr.xy(grid_img.size[1], 0, offset='ul'))
        a4_draw_text_rotate((wgs_border[0] - 5, grid_border[3] + 1), -1, -1, txt_lat(wgs_sw[0]), 90, grid_font)
        map_draw.text((grid_border[0], wgs_border[3] + 5), txt_lon(wgs_sw[1]), fill='black', align='center', anchor='lt', font=grid_font)

        pt.step(0.9)
        # 2 px wide, centred on each meridian/parallel's exact intersection with the map frame edge
        w, s, e, n = bounds
        half = [round(m * 0.5) for m in border_margins]

        def solve_edge(lo, hi, f, target):
            for _ in range(30):
                mid = (lo + hi) / 2
                if f(mid) < target:
                    lo = mid
                else:
                    hi = mid
            return (lo + hi) / 2

        # Show NW - NE minute markers
        for sec in range(math.ceil(wgs_nw[1] * 60), math.floor(wgs_ne[1] * 60) + 1):
            wx = solve_edge(w, e, lambda x: wgs_tr.transform(x, n)[1], sec / 60)
            x = gx + round((wx - w) / (e - w) * gw)
            bar(x - 1, wgs_border[1], x, wgs_border[1] + half[1])

        # Show SE - NE minute markers
        for sec in range(math.ceil(wgs_se[0] * 60), math.floor(wgs_ne[0] * 60) + 1):
            wy = solve_edge(s, n, lambda y: wgs_tr.transform(e, y)[0], sec / 60)
            y = gy + round((n - wy) / (n - s) * gh)
            bar(wgs_border[2] - half[0], y - 1, wgs_border[2], y)

        # Show SW - SE minute markers
        for sec in range(math.ceil(wgs_sw[1] * 60), math.floor(wgs_se[1] * 60) + 1):
            wx = solve_edge(w, e, lambda x: wgs_tr.transform(x, s)[1], sec / 60)
            x = gx + round((wx - w) / (e - w) * gw)
            bar(x - 1, wgs_border[3] - half[1], x, wgs_border[3])

        # Show SW - NW minute markers
        for sec in range(math.ceil(wgs_sw[0] * 60), math.floor(wgs_nw[0] * 60) + 1):
            wy = solve_edge(s, n, lambda y: wgs_tr.transform(w, y)[0], sec / 60)
            y = gy + round((n - wy) / (n - s) * gh)
            bar(wgs_border[0], y - 1, wgs_border[0] + half[0], y)

        bottom = wgs_border[3]
        lon_bbox = grid_font.getbbox(txt_lon(wgs_sw[1]), anchor='lt')
        lon_label = (grid_border[0] + lon_bbox[2], wgs_border[3] + 5 + lon_bbox[3])
    else:
        logger.info('Skipping WGS84 edge drawing.')
        bottom = grid_border[3] + border_bottom_px
        lon_label = (0, bottom)

    for xy, txt, anchor, font in labels:
        map_draw.text(xy, txt, fill='black', anchor=anchor, font=font, stroke_width=2, stroke_fill='white')
    # The outline never cuts into the map frame or the WGS84 border
    map_draw.rectangle(grid_border, outline='black', width=2)
    if edge_wgs84:
        map_draw.rectangle(wgs_border, outline='black', width=2)
    pt.step(1)
    return bottom, lon_label

def markings_text(epsg, edge_wgs84, target_scale, raster_source, pas_mix, dodatno):
    """The map info (coordinate system, scale, contour interval) and source lines, top to bottom"""
    if epsg == 'Brez':
        cs = 'WGS84' if edge_wgs84 else 'Brez'
    else:
        crs = pyproj.CRS.from_epsg(int(epsg.split(':')[1]))
        names = {3794: 'D96/TM', 3912: 'D48/GK', 8687: 'D96/UTM33N', 32633: 'WGS84/UTM33N'}
        cs = names.get(crs.to_epsg(), f'{crs.name}:{crs.to_epsg()}') + (', WGS84' if edge_wgs84 else '')

    ekvidistanca = {
        'dtk50': '20m',
        'dtk25': '10m',
        'dtk10': '10m',
        'dtk5': '5m',
        'otm': '10m',
    }.get(raster_source, 'Brez')

    vir = {
        'dtk50': 'Državna topografska karta 1:50.000',
        'dtk25': 'Državna topografska karta 1:25.000',
        'dtk10': 'Državna topografska karta 1:10.000',
        'dtk5': 'Državna topografska karta 1:5.000',
        'otm': 'OpenTopoMap',
        'osm': 'OpenStreetMap',
        'pas': 'Lidar senčenje (PAS)',
        'pof': 'Ortofoto (POF)',
        '': 'Topograf'
    }[raster_source]
    vir_attr = {
        'dtk50': 'Geodetska uprava RS, 2025',
        'dtk25': 'Geodetska uprava RS, 1996',
        'dtk10': 'Geodetska uprava RS, 1994',
        'dtk5': 'Geodetska uprava RS, 1994',
        'otm': 'OpenTopoMap (CC BY-SA)',
        'osm': 'OpenStreetMap (CC BY-SA)',
        'pas': 'Geodetska uprava RS (CC BY 4.0)',
        'pof': 'Geodetska uprava RS (CC BY 4.0)',
        '': 'Rod Jezerska ščuka'
    }[raster_source]
    if pas_mix > 0 and raster_source != 'pas':
        if raster_source == '':
            vir, vir_attr = 'Lidar senčenje (PAS)', 'Geodetska uprava RS (CC BY 4.0)'
        else:
            vir = f'{vir} in lidar senčenje (PAS)'
            if 'Geodetska uprava' not in vir_attr:
                vir_attr = f'{vir_attr}; Geodetska uprava RS (CC BY 4.0)'

    info = [f'Koord. sistem: {cs}', f'Merilo: 1:{int(target_scale)}', f'Ekvidistanca: {ekvidistanca}']
    credit = f'Ustvarjeno s {SITE_HOST}'
    if ';' in vir_attr: # Two holders fill the copyright line, the credit goes on the source line
        source = [f'Vir: {vir}; {credit}', f'© {vir_attr}', dodatno]
    else:
        source = [f'Vir: {vir}', f'© {vir_attr}; {credit}', dodatno]
    return info, source

def draw_scale(map_draw, x0, y0, length_px, scale_size, font):
    """Scale bar with its line from (x0, y0) to the right, the ticks and labels above it. Returns the labels' baseline."""
    height = font.getbbox('0')[3]
    map_draw.line((x0, y0, x0 + length_px, y0), fill='black', width=2)
    for i in range(21):
        tick = height if i in (0, 20) else height / 2 * (1.2 if i % 2 == 0 else 1) * (1.5 if i % 5 == 0 else 1)
        x = x0 + i * length_px / 20
        map_draw.line((x, y0, x, y0 - tick), fill='black', width=2)
    label = lambda s: f'{s}m' if s < 1000 else f'{s//1000}km'
    map_draw.text((x0, y0 - height - 5), label(0), fill='black', anchor='lb', font=font)
    map_draw.text((x0 + length_px, y0 - height - 5), label(scale_size), fill='black', anchor='rb', font=font)
    return y0 - height - 5

def load_logos(slikal, slikad, size):
    """The left and right logo (or None) fitted into a size x size square"""
    logos = []
    for fn, side in ((slikal, 'Leva'), (slikad, 'Desna')):
        if not fn:
            logos.append(None)
            continue
        try:
            logo = Image.open(fn, formats=UPLOAD_IMAGE_FORMATS)
        except Image.UnidentifiedImageError as e:
            raise ProgressError(f'{side} slika ni v podprtem formatu (PNG, JPEG, WEBP).') from e
        except Image.DecompressionBombError as e:
            raise ProgressError(f'{side} slika je prevelika.') from e
        logo.thumbnail((size, size))
        logos.append(logo)
    return logos

def title_row_width(title_w, logos, margin):
    """Width of the [logo_l | title | logo_d] group, a margin between its parts"""
    present = [logo for logo in logos if logo]
    return title_w + sum(logo.size[0] for logo in present) + margin * max(0, len(present) - (0 if title_w else 1))

# Text shrinks to fit down to this share of its size: the form accepts twice its typical lengths, wide capitals need less
MIN_FIT = 0.35

def title_font_fitting(title_lines, max_w, max_h):
    """times.ttf 60 px, shrunk down to MIN_FIT for title lines wider than max_w or taller than max_h"""
    font = ImageFont.truetype('times.ttf', 60)
    w = max((font.getlength(t) for t in title_lines), default=0)
    h = len(title_lines) * sum(font.getmetrics())
    fit = min(1, max_w / w if w else 1, max_h / h if h else 1)
    return font if fit >= 1 else font.font_variant(size=int(60 * max(MIN_FIT, fit)))

def line_font_fitting(font, text, max_w):
    """font, shrunk down to MIN_FIT for text wider than max_w"""
    w = font.getlength(text)
    return font if w <= max_w else font.font_variant(size=int(font.size * max(MIN_FIT, max_w / w)))

def draw_title_row(map_img, map_draw, cx, cy, title_lines, title_font, logos, margin):
    """Centres the [logo_l | title | logo_d] group around (cx, cy)"""
    title_w = max((title_font.getlength(t) for t in title_lines), default=0)
    x = cx - title_row_width(title_w, logos, margin) / 2
    paste = lambda logo, x: map_img.paste(logo, (int(x), int(cy - logo.size[1] / 2)), logo if logo.mode == 'RGBA' else None)
    logo_l, logo_d = logos
    if logo_l:
        paste(logo_l, x)
        x += logo_l.size[0] + margin
    if title_lines:
        line_h = sum(title_font.getmetrics())
        ty = cy - len(title_lines) * line_h / 2
        for txt in title_lines:
            map_draw.text((x + title_w / 2, ty), txt, fill='black', anchor='ma', font=title_font)
            ty += line_h
        x += title_w + margin
    if logo_d:
        paste(logo_d, x)

def draw_footer(map_img, grid_rect, grid_bottom, lon_label, naslov1, naslov2, slikal, slikad, info, source, target_scale, two_rows, sheet_label, pt: ProgressTracker = NoProgress):
    """Markings in the footer below the map: scale and map info left, sources right, title and logos between them
    (or on their own row above on narrow paper). grid_bottom and lon_label as draw_grid returns them."""
    map_draw = ImageDraw.Draw(map_img)
    scale_font = ImageFont.truetype('timesi.ttf', 24)
    map_info_font = ImageFont.truetype('timesi.ttf', 28)
    ascent, descent = map_info_font.getmetrics()
    line_h = ascent + descent
    pt.step(0)

    x0, _, x1, _ = grid_rect
    y0 = grid_bottom
    y1 = map_img.size[1] - round_px(0.005)
    source = [t for t in source if t]

    scale_share = 0.15 # Leave room for the text on narrow paper
    info_w = max(map_info_font.getlength(t) for t in info)
    if two_rows: # Up to a fifth of the width while the sources clear the info column beside them
        room = x1 - x0 - 10 - info_w - 30 - max((map_info_font.getlength(t) for t in source), default=0)
        scale_share = min(0.2, max(0.15, room / (x1 - x0)))
    scale_max_size = min(0.05 if map_img.size[0] >= map_img.size[1] else 0.03, (x1 - x0) / PX_PER_M * scale_share)
    scale_size = scale_bar_size(scale_max_size, target_scale)
    scale_len = round_px(scale_size / target_scale)
    logger.info(f'Drawing scale. ({scale_size}m)')
    scale_label_y = draw_scale(map_draw, x0, y1 - descent, scale_len, scale_size, scale_font)
    if sheet_label: # One info line above the scale labels
        map_draw.text((x0, scale_label_y - line_h), sheet_label, anchor='ls', fill='black', font=map_info_font)
    pt.step(0.5)

    logger.info('Drawing map info.')
    lon_x1, lon_y1 = lon_label
    info_x = x0 + scale_len + 10
    if not two_rows and y1 - len(info) * line_h < lon_y1:
        # Four info lines (mag_north) rise into the bottom WGS84 λ label band; clear the SW λ label when the scale bar is narrow
        info_x = max(info_x, lon_x1 + 15)
    left_w = info_x - x0 + info_w
    # Source lines wider than their room are drawn smaller, and closer: beside the info column, or in a column as wide as
    # markings_char_limits assumed
    room = x1 - x0 - left_w - 30 if two_rows else max(left_w, SOURCE_W_PX, (x1 - x0) * 0.3)
    source_lines = [(t, line_font_fitting(map_info_font, t, room)) for t in source[::-1]] # Bottom up
    right_w = max((font.getlength(t) for t, font in source_lines), default=0)
    for i, txt in enumerate(info[::-1]):
        map_draw.text((info_x, y1 - i * line_h), txt, anchor='ld', fill='black', font=map_info_font)
    y = y1
    for txt, font in source_lines:
        map_draw.text((x1, y), txt, anchor='rd', fill='black', font=font)
        y -= sum(font.getmetrics())
    source_h = y1 - y
    pt.step(0.9)

    logger.info(f'Drawing title. {naslov1} {naslov2}')
    if two_rows:
        # Start below the bottom WGS84 corner longitude labels, end above the info/source rows
        title_y0 = lon_y1 + 4
        title_y1 = y1 - max(len(info) * line_h, source_h) - 4
    else:
        title_y0 = y0 + 2
        title_y1 = y1

    title_slot_h = max(1, title_y1 - title_y0)
    logo_margin = 30
    logos = load_logos(slikal, slikad, title_slot_h * 0.8)
    title_lines = [t for t in (naslov1, naslov2) if t]
    title_slot_w = x1 - x0
    if not two_rows:
        # Between the map info and the sources, as wide on both sides so the title stays centred
        title_slot_w -= 2 * (max(left_w, right_w) + logo_margin)
    title_font = title_font_fitting(title_lines, title_slot_w - sum(logo.size[0] + logo_margin for logo in logos if logo), title_slot_h)

    draw_title_row(map_img, map_draw, (x0 + x1) / 2, (title_y0 + title_y1) / 2, title_lines, title_font, logos, logo_margin)
    pt.step(1)

def draw_markings_box(map_img, grid_rect, corner, naslov1, naslov2, slikal, slikad, info, source, target_scale, sheet_label):
    """Markings in a white box in a corner of the map (grid_rect in pixels), sized to its content: the title row,
    below it the scale and map info left and the sources right, or the sources under the map info on narrow maps"""
    map_draw = ImageDraw.Draw(map_img)
    scale_font = ImageFont.truetype('timesi.ttf', 24)
    info_font = ImageFont.truetype('timesi.ttf', 28)
    pad, gap, inset = round_px(0.0015), round_px(0.004), round_px(0.003)
    ascent, descent = info_font.getmetrics()
    line_h = ascent + descent
    max_w = grid_rect[2] - grid_rect[0] - 2 * inset - 2 * pad # Content width that fits the map

    source = [t for t in source if t]
    scale_size = scale_bar_size(0.02, target_scale)
    scale_len = round_px(scale_size / target_scale)
    left_w = scale_len + 10 + max(info_font.getlength(t) for t in info)
    source_lines = [(t, line_font_fitting(info_font, t, max_w)) for t in source[::-1]] # Bottom up, smaller if wider than the map
    right_w = max((font.getlength(t) for t, font in source_lines), default=0)
    source_h = sum(sum(font.getmetrics()) for _, font in source_lines)
    stacked = left_w + gap + right_w > max_w
    if stacked:
        text_w, text_h = max(left_w, right_w), len(info) * line_h + source_h + pad
    else:
        text_w, text_h = left_w + gap + right_w, max(len(info) * line_h, source_h)

    # The title row: [logo_l | title | logo_d] centred as a unit
    title_lines = [t for t in (naslov1, naslov2) if t]
    logos = load_logos(slikal, slikad, round_px(0.008))
    title_font = title_font_fitting(title_lines, max_w - sum(logo.size[0] + gap for logo in logos if logo), math.inf)
    title_h = len(title_lines) * sum(title_font.getmetrics())
    row_w = title_row_width(max((title_font.getlength(t) for t in title_lines), default=0), logos, gap)
    row_h = max([title_h] + [logo.size[1] for logo in logos if logo])

    w = round(max(text_w, row_w) + 2 * pad)
    h = round(pad + row_h + (round_px(0.001) if row_h else 0) + text_h + pad)
    x = grid_rect[0] + inset if corner[1] == 'w' else grid_rect[2] - inset - w
    y = grid_rect[1] + inset if corner[0] == 'n' else grid_rect[3] - inset - h
    logger.info(f'Drawing markings box. ({corner}, {w}x{h}px, stacked {stacked})')
    map_draw.rectangle((x, y, x + w - 1, y + h - 1), fill='white', outline='black', width=3)

    draw_title_row(map_img, map_draw, x + w / 2, y + pad + row_h / 2, title_lines, title_font, logos, gap)

    bottom = y + h - pad
    sy = bottom
    for txt, font in source_lines:
        map_draw.text((x + pad, sy) if stacked else (x + w - pad, sy), txt, fill='black', anchor='ld' if stacked else 'rd', font=font)
        sy -= sum(font.getmetrics())
    if stacked:
        bottom = sy - pad
    for i, txt in enumerate(info[::-1]):
        map_draw.text((x + pad + scale_len + 10, bottom - i * line_h), txt, fill='black', anchor='ld', font=info_font)
    scale_label_y = draw_scale(map_draw, x + pad, bottom - descent, scale_len, scale_size, scale_font)
    if sheet_label: # One info line above the scale labels
        map_draw.text((x + pad, scale_label_y - line_h), sheet_label, fill='black', anchor='ls', font=info_font)

def draw_preview_grid(img, bounds, epsg, grid_step, raster_km_lines, pt: ProgressTracker = NoProgress):
    """The map's grid over a preview raster, or over a transparent reambulation layer, with the labels inside the
    image beside their lines. Returns the image."""
    pt.step(0)
    logger.info(f'Drawing coordinate system. - ({epsg})')
    w, h = img.size
    _, eastings, northings = grid_lines(bounds, img.size, epsg, grid_step)
    on_line = grid_line_pixels(img.size, eastings, northings, raster_km_lines)
    if img.mode == 'RGBA':
        img.paste((0, 0, 0, 255), (0, 0, w, h), Image.fromarray(on_line))
    else:
        img = draw_grid_lines(img, on_line)
    pt.step(0.5)

    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype('timesi.ttf', 48)
    east, north, north_font = grid_labels(eastings, northings, w / (bounds[2] - bounds[0]), font, font.getlength('⁸88'))
    text = lambda xy, txt, anchor, f: draw.text(xy, txt, fill='black', anchor=anchor, font=f, stroke_width=2, stroke_fill='white')
    # Right of an easting and above a northing, on the other side where the image edge leaves no room
    for txt, (cs, _), (cn, _) in east:
        for c, y, v in ((round(cs), h - 4, 'b'), (round(cn), 4, 't')):
            right = c + 4 + font.getlength(txt) <= w
            text((c + 4 if right else c - 4, y), txt, ('l' if right else 'r') + v, font)
    for txt, (_, rw), (_, r_e) in north:
        for r, x, hz in ((round(rw), 4, 'l'), (round(r_e), w - 4, 'r')):
            above = r - 4 - north_font.size >= 0
            text((x, r - 4 if above else r + 4), txt, hz + ('b' if above else 't'), north_font)
    pt.step(1)
    return img

def get_preview_image(bounds, epsg, grid_step, raster_type, raster_source, zoom_adjust, pas_mix, target_size, pt: ProgressTracker = NoProgress):
    pt.msg('Pridobivanje podatkov')
    if raster_source != '':
        grid_raster = get_raster_map(raster_type, raster_source, zoom_adjust, bounds, pt.sub(0, 0.7))
        grid_img = Image.fromarray(rasterio.plot.reshape_as_image(grid_raster), 'RGB')
        grid_img = grid_img.resize(target_size, Image.Resampling.LANCZOS)
    else:
        grid_img = Image.new('RGB', target_size, 0xFFFFFF)
        logger.info(f'Created blank raster map. ({target_size})')
        pt.step(0.7)

    if pas_mix > 0 and raster_type != dto.RasterType.PAS:
        pt.msg('Mešanje lidar senčenja')
        grid_img = mix_pas(grid_img, bounds, pas_mix, pt.sub(0.7, 0.75))

    # Draw coordinate system
    if epsg != 'Brez':
        pt.msg('Risanje mreže')
        grid_img = draw_preview_grid(grid_img, bounds, epsg, grid_step, raster_type == dto.RasterType.DTK25, pt.sub(0.75, 1))
    else:
        logger.info('Skipping coordinate system drawing.')
        pt.step(1)

    return grid_img

def mag_declination(e, n, when: datetime.date):
    """WMM declination (from true north) and magnetic north from D96/TM grid north (the map frame), both in degrees
    clockwise, at a point. pyproj's convergence is the negative of true north from grid north."""
    lon, lat = pyproj.Transformer.from_crs('EPSG:3794', 'EPSG:4326', always_xy=True).transform(e, n)
    declination = GeoMag().calculate(lat, lon, 0, when.year + (when.timetuple().tm_yday - 1) / 365).d
    return declination, declination - pyproj.Proj('EPSG:3794').get_factors(lon, lat).meridian_convergence

def draw_mag_north(grid_img, grid_angle):
    """ISOM 601 magnetic north lines in blue on the map raster at grid_angle degrees from the frame, 30 mm apart and
    2 px wide. Anti-aliased by each row's coverage of the pixels the line crosses, exact enough for nearly vertical lines."""
    angle = math.radians(grid_angle)
    w, h = grid_img.size
    spacing = 0.03 * PX_PER_M / math.cos(angle) # Along a row
    half = 1 / math.cos(angle) # Half the width along a row
    rows = np.arange(h)
    shift = (h / 2 - rows - 0.5) * math.tan(angle) # Image y points down, the lines lean right going up
    mask = np.zeros((h, w), np.uint8)
    reach = w / 2 + abs(h / 2 * math.tan(angle)) + half
    for k in range(-int(reach / spacing), int(reach / spacing) + 1):
        lo = w / 2 + k * spacing + shift - half
        for off in range(int(2 * half) + 2):
            col = np.floor(lo).astype(int) + off
            cover = np.clip(np.minimum(lo + 2 * half, col + 1) - np.maximum(lo, col), 0, 1)
            inside = (col >= 0) & (col < w)
            mask[rows[inside], col[inside]] = np.round(cover[inside] * 255)
    grid_img.paste((0, 160, 227), (0, 0, w, h), Image.fromarray(mask))

def georeference_pdf(pdf_bytes, pages):
    """ISO 32000 geospatial viewport over each page's map frame, so QGIS and GPS apps place the printed map.
    pages: (map size in px, grid rect in map pixels, bounds in D96/TM) per page"""
    pdf = pikepdf.open(io.BytesIO(pdf_bytes))
    crs = pyproj.CRS.from_epsg(3794)
    to_geo = pyproj.Transformer.from_crs(crs, crs.geodetic_crs, always_xy=True)
    for page, georef in zip(pdf.pages, pages):
        set_viewport(page, *georef, crs, to_geo)
    out = io.BytesIO()
    pdf.save(out)
    return out.getvalue()

def set_viewport(page, map_px, grid_rect, bounds, crs, to_geo):
    page_w, page_h = float(page.mediabox[2]), float(page.mediabox[3])
    scale_x, scale_y = page_w / map_px[0], page_h / map_px[1]
    x0, y0, x1, y1 = grid_rect
    w, s, e, n = bounds
    # Unit square corners of the viewport (bottom-left, top-left, top-right, bottom-right) and their lat, lon
    corners = [(w, s), (w, n), (e, n), (e, s)]
    # Decimal preserves 10 decimal places (~0.01 mm) instead of pikepdf's 6-decimal float default
    gpts = [Decimal(f'{v:.10f}') for x, y in corners for v in to_geo.transform(x, y)[::-1]]
    unit = [0, 0, 0, 1, 1, 1, 1, 0]
    page.VP = pikepdf.Array([pikepdf.Dictionary(
        Type=pikepdf.Name.Viewport,
        Name=pikepdf.String('Karta'),
        BBox=[float(v) for v in (x0 * scale_x, page_h - y1 * scale_y, x1 * scale_x, page_h - y0 * scale_y)],
        Measure=pikepdf.Dictionary(
            Type=pikepdf.Name.Measure,
            Subtype=pikepdf.Name.GEO,
            Bounds=unit,
            GCS=pikepdf.Dictionary(Type=pikepdf.Name.PROJCS, EPSG=3794, WKT=pikepdf.String(crs.to_wkt(pyproj.enums.WktVersion.WKT1_GDAL))),
            GPTS=gpts,
            LPTS=unit,
            PDU=[pikepdf.Name.M, pikepdf.Name.SQM, pikepdf.Name.DEG],
        ),
    )])

def render_sheet(r: dto.MapCreateRequest, k, n, inputs_dir, pt: ProgressTracker = NoProgress):
    """One sheet's page: raster, grid, its control points and markings. Returns the image, the map frame in its
    pixels and the reambulation layers kept in inputs_dir"""
    pt.msg('Pridobivanje podatkov')
    grid_margin = grid_margin_m(r.edge_wgs84, r.grid_epsg, r.map_size_w_m, r.layout)
    map_img, grid_img, map_to_world_tr, grid_to_world_tr, real_to_map_tr, grid_xy, kept_layers = get_grid_and_map((r.map_size_w_m, r.map_size_h_m), (r.map_w, r.map_s, r.map_e, r.map_n), grid_margin, r.raster_type, r.raster_source, r.reambulation_layers, r.zoom_adjust, r.pas_mix, inputs_dir, pt.sub(0, 0.3))

    gx, gy = grid_xy
    grid_rect = (gx, gy, gx + grid_img.size[0], gy + grid_img.size[1])

    if r.mag_north:
        declination, grid_angle = mag_declination((r.map_w + r.map_e) / 2, (r.map_s + r.map_n) / 2, datetime.date.today())
        draw_mag_north(grid_img, grid_angle)

    pt.msg('Risanje mreže')
    grid_bottom, lon_label = draw_grid(map_img, grid_img, grid_xy, (r.map_w, r.map_s, r.map_e, r.map_n), map_to_world_tr, grid_to_world_tr, real_to_map_tr, r.grid_epsg, r.grid_step_m, r.edge_wgs84, r.raster_type == dto.RasterType.DTK25, pt.sub(0.3, 0.5))

    if len(r.control_points.cps) > 0:
        pt.msg('Risanje KT')
        draw_control_points(map_img, map_to_world_tr, grid_rect, r.control_points, pt.sub(0.5, 0.7), r.cp_range)

    # After the control points, the markings box covers the course under it
    pt.msg('Risanje oznak')
    info, source = markings_text(r.grid_epsg, r.edge_wgs84, r.target_scale, r.raster_type, r.pas_mix, r.dodatno)
    if r.mag_north:
        degrees = f'{abs(declination):.1f}'.replace('.', ',')
        info.append(f'Mag. deklinacija: {degrees}° {"V" if declination >= 0 else "Z"}')
    sheet_label = f'List {k + 1}/{n}' if n > 1 and r.sheet_label else ''
    if r.layout == 'footer':
        draw_footer(map_img, grid_rect, grid_bottom, lon_label, r.naslov1, r.naslov2, r.slikal, r.slikad, info, source, r.target_scale, r.map_size_w_m < TWO_ROW_FOOTER_MAX_W_M, sheet_label, pt.sub(0.7, 0.8))
    else:
        draw_markings_box(map_img, grid_rect, r.box_corner, r.naslov1, r.naslov2, r.slikal, r.slikad, info, source, r.target_scale, sheet_label)

    pt.step(1)
    return map_img, grid_rect, kept_layers

def sheets_thumbnail(sheets):
    """Sheet 1's page thumbnail, the further sheets' pages over its bottom half, side by side and numbered"""
    base = sheets[0]
    if len(sheets) == 1:
        return base
    W, H = base.size
    margin = round(W * 0.025)
    slot_w = (W - margin * len(sheets)) / (len(sheets) - 1)
    slot_h = H / 2 - margin
    font = ImageFont.load_default(max(14, round(W * 0.022)))
    out = base.convert('RGBA')
    for i, sheet in enumerate(sheets[1:]):
        inset = sheet.copy()
        inset.thumbnail((int(slot_w), int(slot_h)), Image.Resampling.LANCZOS)
        x = round(margin + i * (slot_w + margin) + (slot_w - inset.width) / 2)
        y = H - margin - inset.height
        shadow = Image.new('RGBA', out.size, (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rectangle((x + 3, y + 4, x + inset.width + 3, y + inset.height + 4), fill=(0, 0, 0, 140))
        out.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(5)))
        out.paste(inset, (x, y))
        draw = ImageDraw.Draw(out)
        draw.rectangle((x - 1, y - 1, x + inset.width, y + inset.height), outline='black', width=2)
        l, t, r, b = draw.textbbox((x + 8, y + 6), str(i + 2), font=font)
        draw.rectangle((l - 5, t - 3, r + 5, b + 3), fill='black')
        draw.text((x + 8, y + 6), str(i + 2), fill='white', font=font)
    return out.convert('RGB')

def create_map(r: dto.MapCreateRequest, pt: ProgressTracker = NoProgress):
    # Temp folder
    output_file = os.path.join(get_cache_dir(f'maps/{r.id}'), 'map.pdf')
    output_conf = os.path.join(get_cache_dir(f'maps/{r.id}'), 'conf.json')
    output_cp_report = os.path.join(get_cache_dir(f'maps/{r.id}'), 'cp_report.pdf')
    output_thumbnail = os.path.join(get_cache_dir(f'maps/{r.id}'), 'thumbnail.webp')
    inputs_dir = os.path.join(get_cache_dir(f'maps/{r.id}'), 'inputs')

    logger.info(f'Creating map: {r.id} - {r.naslov1} {r.naslov2}')

    # conf.json is written last and kept when the map expires, map.pdf is the part that expires
    if os.path.exists(output_conf) and os.path.exists(output_file) and USE_CACHE:
        # The map page can add the control point report to an existing map, its overview uses the stored thumbnail
        if len(r.control_points.cps) > 0 and r.control_points.cp_report and not os.path.exists(output_cp_report):
            pt.msg('Izdelava poročila KT')
            create_control_point_report(r, Image.open(output_thumbnail), output_cp_report, pt.sub(0, 0.95))
            with open(output_conf) as f:
                conf = json.load(f)
            conf['control_points']['cp_report'] = True # A regenerated map keeps the report
            write_atomic(output_conf, lambda f: f.write(json.dumps(conf).encode()))
        pt.step(1)
        logger.info(f'Map exists (nothing to do). - ({output_file})')
        return
    
    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    sheets = r.sheets()
    n = len(sheets)
    pages = []  # (png file, map size in px, grid rect, bounds) per sheet
    kept_layers = []  # per sheet
    thumbnails = []  # per sheet, 1024 px
    for k, sheet in enumerate(sheets):
        sheet_pt = pt.sub(0.85 * k / n, 0.85 * (k + 1) / n, f'List {k + 1}/{n}: ' if n > 1 else '')
        map_img, grid_rect, layers = render_sheet(sheet, k, n, inputs_dir, sheet_pt.sub(0, 0.9))
        kept_layers.append(layers)
        sheet_pt.msg('Izdelava predogleda karte')
        thumbnails.append(map_img.copy())
        thumbnails[-1].thumbnail((1024, 1024))
        sheet_pt.msg('Optimizacija karte')
        tf = tempfile.TemporaryFile()
        map_img.save(tf, format='png', dpi=(TARGET_DPI, TARGET_DPI), compress_level=3) # Level 6 and optimize=True took longer for 1-2 % smaller
        tf.seek(0)
        pages.append((tf, map_img.size, grid_rect, (sheet.map_w, sheet.map_s, sheet.map_e, sheet.map_n)))
        del map_img
        sheet_pt.step(1)

    logger.info(f'Saving map to: {output_file}')
    thumbnail = sheets_thumbnail(thumbnails)
    write_atomic(output_thumbnail, lambda f: thumbnail.save(f, format='webp'))

    if len(r.control_points.cps) > 0 and r.control_points.cp_report:
        pt.msg('Izdelava poročila KT')
        create_control_point_report(r, thumbnail, output_cp_report, pt.sub(0.85, 0.95)) # Overview matches the map page preview

    # Save the map using img2pdf (PIL uses JPEG compression for PDFs), one page per sheet
    pt.msg('Shranjevanje karte')
    pdf_bytes = img2pdf.convert(
        [tf for tf, *_ in pages],
        layout_fun=img2pdf.get_fixed_dpi_layout_fun((TARGET_DPI, TARGET_DPI)), # img2pdf rounds the image DPI to an integer
        title=r.naslov1,
        subject=r.naslov2,
        author=PDF_AUTHOR,
        producer=f'Topograf {r.id}'
    )
    for tf, *_ in pages:
        tf.close()
    pdf_bytes = georeference_pdf(pdf_bytes, [page[1:] for page in pages])
    write_atomic(output_file, lambda f: f.write(pdf_bytes))
    pt.step(0.99)

    # Keep the logos with the map, so it can be regenerated after it expires (the reambulation layers were kept
    # while drawing). The footer draws logos at most ~300 px, 512 px keeps regenerated maps the same. Lossless WebP.
    # A logo several sheets share has the same content hash, so it is stored once.
    def keep_logo(path):
        os.makedirs(inputs_dir, exist_ok=True)
        name = os.path.splitext(os.path.basename(path))[0] + '.webp'
        logo = Image.open(path, formats=UPLOAD_IMAGE_FORMATS)
        logo.thumbnail((512, 512), Image.Resampling.LANCZOS)
        logo.save(os.path.join(inputs_dir, name), lossless=True)
        return name

    # Save the configuration (remove full paths)
    r.output_folder = os.path.basename(r.output_folder)
    r.raster_source = os.path.basename(r.raster_source)
    r.slikal = keep_logo(r.slikal) if r.slikal else ''
    r.slikad = keep_logo(r.slikad) if r.slikad else ''
    r.reambulation_layers = kept_layers[0] # Names in inputs/
    for o, sheet, layers in zip(r.extra_sheets, sheets[1:], kept_layers[1:]):
        for key in ('slikal', 'slikad'):
            if key in o.model_fields_set:
                setattr(o, key, keep_logo(getattr(o, key)) if getattr(o, key) else '')
        if 'reambulation_layers' in o.model_fields_set:
            o.reambulation_layers = layers
        if o.raster_source is not None:
            o.raster_source = os.path.basename(o.raster_source)
    # A regenerated map gets new names (content hashes), drop what this run did not keep
    keep = {r.slikal, r.slikad, *kept_layers[0]}
    for o, layers in zip(r.extra_sheets, kept_layers[1:]):
        keep |= {o.slikal, o.slikad, *layers}
    if os.path.isdir(inputs_dir):
        for f in set(os.listdir(inputs_dir)) - keep:
            os.remove(os.path.join(inputs_dir, f))
    r.dmv125_folder = ''
    conf = json.loads(r.model_dump_json(exclude={'extra_sheets', 'cp_range'}))
    if r.cp_range:
        conf['cp_range'] = list(r.cp_range)
    if r.extra_sheets:
        conf['extra_sheets'] = [json.loads(o.model_dump_json(exclude_unset=True)) for o in r.extra_sheets]
    write_atomic(output_conf, lambda f: f.write(json.dumps(conf).encode()))
    pt.step(1)
    pt.msg('Končano')

def map_preview(r: dto.MapPreviewRequest, pt: ProgressTracker = NoProgress):
    logger.info(f'Creating map preview. ({r.map_w}, {r.map_s}, {r.map_e}, {r.map_n}, {r.grid_epsg}, {r.raster_source})')
    bounds = (r.map_w, r.map_s, r.map_e, r.map_n)
    
    grid_margin = grid_margin_m(r.edge_wgs84, r.grid_epsg, r.map_size_w_m, r.layout)
    _, _, target_size = grid_pixels(r.map_size_w_m, r.map_size_h_m, grid_margin)

    grid_img = get_preview_image(bounds, r.grid_epsg, r.grid_step_m, r.raster_type, r.raster_source, r.zoom_adjust, r.pas_mix, tuple(target_size), pt.sub(0, 0.9))

    output_file = os.path.join(get_cache_dir('map_previews'), f'{r.id}.jpg')

    pt.msg('Shranjevanje predogleda')
    # JPEG: ~5x smaller than PNG and encodes in milliseconds, plenty for an on-screen preview
    write_atomic(output_file, lambda f: grid_img.convert('RGB').save(f, format='jpeg', quality=88, dpi=(TARGET_DPI, TARGET_DPI)))
    pt.step(1)
    pt.msg('Končano')

def map_reambulation(r: dto.MapReambulationRequest, pt: ProgressTracker = NoProgress):
    pt.step(0)
    logger.info(f'Creating map reambulation. ({r.map_w}, {r.map_s}, {r.map_e}, {r.map_n}, {r.grid_epsg}, {r.raster_source})')
    bounds = (r.map_w, r.map_s, r.map_e, r.map_n)

    pt.msg('Pridobivanje rasterskih podatkov')
    raster_layer = get_raster_map(r.raster_type, r.raster_source, r.zoom_adjust, bounds, pt.sub(0.1, 0.2))
    raster_img = Image.fromarray(rasterio.plot.reshape_as_image(raster_layer), 'RGB')

    # GURS lidar hillshade and orthophoto as extra drawing references, at their own resolution
    pt.msg('Pridobivanje slojev PAS in POF')
    extra_layers = {}
    for name, raster_type, sub in [('pas', dto.RasterType.PAS, (0.2, 0.3)), ('pof', dto.RasterType.POF, (0.3, 0.4))]:
        layer = get_raster_map(raster_type, GURS_WMTS_URL, 0, bounds, pt.sub(*sub))
        extra_layers[name] = Image.fromarray(rasterio.plot.reshape_as_image(layer), 'RGB')

    pt.msg('Ustvarjanje reambulacijskega sloja')
    reambulation_img = Image.new('RGBA', raster_img.size, (0, 0, 0, 0))
    pt.step(0.4)

    grid_img = None
    if r.grid_epsg != 'Brez':
        pt.msg('Risanje mreže')
        grid_img = Image.new('RGBA', raster_img.size, (0, 0, 0, 0))
        grid_img = draw_preview_grid(grid_img, bounds, r.grid_epsg, r.grid_step_m, r.raster_type == dto.RasterType.DTK25, pt.sub(0.4, 0.5))

    file_bounds = '_'.join(f'{v:.10g}' for v in bounds) # 447136.0 -> 447136, keeps decimals when there are any

    pt.msg('Shranjevanje slojev')
    images = {'reambulacija': reambulation_img, 'osnova': raster_img, **extra_layers}
    if grid_img:
        images['koordinate'] = grid_img
    dst_dir = get_cache_dir('reambulations')
    archive = os.path.join(dst_dir, f'{r.id}.{os.getpid()}.part') # Identical requests may run at the same time
    with zipfile.ZipFile(archive, 'w') as z: # Stored, PNGs are compressed already
        for name, img in pt.over_range(0.5, 0.95, images.items()):
            png = io.BytesIO()
            img.save(png, format='png')
            z.writestr(f'{name}-{file_bounds}.png', png.getvalue())
            # World file C, F is the top-left pixel center
            transform = rasterio.transform.from_bounds(r.map_w, r.map_s, r.map_e, r.map_n, *img.size) * rasterio.transform.Affine.translation(0.5, 0.5)
            z.writestr(f'{name}-{file_bounds}.pgw', ''.join(f'{v}\n' for v in (transform.a, transform.d, transform.b, transform.e, transform.c, transform.f)))
    os.replace(archive, os.path.join(dst_dir, f'{r.id}.zip'))
    pt.step(1)
    pt.msg('Končano')

def store_error(request_json: str, request_id: str, e: Exception):
    error_dir = get_cache_dir('errors')
    with open(os.path.join(error_dir, f'{request_id}.json'), 'w') as f:
        f.write(request_json)
    with open(os.path.join(error_dir, f'{request_id}.log'), 'w') as f:
        f.write(f'{datetime.datetime.now().isoformat()} {type(e).__name__}: {e}\n\n{traceback.format_exc()}')

def main():
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)

    parser = argparse.ArgumentParser(description='Create a map, map preview or reambulation layers')
    parser.add_argument('request', nargs='?', help='Request JSON file (default: stdin)')
    parser.add_argument('--emit-progress', action='store_true', help='Emit progress events on stderr')
    parser.add_argument('--prune', metavar='OUTPUT_FOLDER', help='Only expire old cache files and map PDFs in OUTPUT_FOLDER, then exit')
    args = parser.parse_args()

    if args.prune:
        common.OUTPUT_DIR = args.prune
        prune_caches()
        return

    if args.request:
        with open(args.request) as f:
            request_json = f.read()
    else:
        request_json = sys.stdin.read()
    logger.info(f'Request: {request_json}')

    if args.emit_progress:
        logger.info('Progress tracking enabled.')
        def on_progress(progress: float):
            print(f'PROGRESS: {progress:02.2f}', file=sys.stderr)
        def on_message(message: str):
            print(f'MESSAGE: {message}', file=sys.stderr)
        pt = ProgressTracker(0, 100, on_progress, on_message)
    else:
        pt = NoProgress

    # Read before validation so invalid requests are stored with the rest of the errors
    raw = json.loads(request_json)
    request_id = raw.get('id', 'unknown')
    common.OUTPUT_DIR = raw.get('output_folder', common.OUTPUT_DIR)
    print(f'Output dir: {common.OUTPUT_DIR}')
    try:
        request = dto.Request.validate_json(request_json)

        if isinstance(request, dto.MapCreateRequest):
            create_map(request, pt)
        elif isinstance(request, dto.MapPreviewRequest):
            map_preview(request, pt)
        else:
            map_reambulation(request, pt)
    except Exception as e:
        logger.error(e)
        logger.error(traceback.format_exc())
        if args.emit_progress:
            msg = str(e) if isinstance(e, ProgressError) else f'Interna napaka ({pt.last_msg()})' if pt.last_msg() else 'Interna napaka'
            print(f'ERROR: {msg}', file=sys.stderr)
        store_error(request_json, request_id, e)
        exit(1)

if __name__ == '__main__':
    main()
    exit(0)
