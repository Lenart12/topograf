import argparse
import datetime
import json
import logging
import math
import os
import shutil
import sys
import tempfile
import traceback
import img2pdf
import pyproj
import rasterio.plot
import rasterio.transform
from PIL import Image, ImageDraw, ImageFont
import common
import dto
from common import logger, TARGET_DPI, PDF_AUTHOR, SITE_HOST, USE_CACHE, TWO_ROW_FOOTER_MAX_W_M, TWO_ROW_FOOTER_EXTRA_M, grid_margin_m, get_cache_dir, deg_to_deg_min_sec, write_atomic, UPLOAD_IMAGE_FORMATS
from control_points import draw_control_points
from cp_report import create_control_point_report
from progress import ProgressTracker, NoProgress, ProgressError
from raster import GURS_WMTS_URL, get_raster_map, mix_pas, reambulate_raster, prune_caches

def get_grid_and_map(map_size_m: tuple[float], map_bounds: tuple[float], grid_margin: list[float], raster_type: dto.RasterType, raster_folder: str, reambulation_layers: list[str], zoom_adjust: int, pas_mix: int, inputs_dir: str, pt: ProgressTracker = NoProgress):
    """
    Returns the map image, the grid image, and the transformers for converting between the map and the world.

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
    target_pxpm = TARGET_DPI / 0.0254
    real_to_map_tr = rasterio.transform.AffineTransformer(
        rasterio.transform.from_bounds(
            0, map_size_m[1],
            map_size_m[0], 0,
            map_size_m[0] * target_pxpm,
            map_size_m[1] * target_pxpm)
            )

    # Calculate the size of the map in pixels and create a blank image
    map_size_px = [round(m * target_pxpm) for m in map_size_m]
    map_img = Image.new('RGB', map_size_px, 0xFFFFFF)

    # Calculate the size of the grid in pixels
    grid_margin_px = [int(m * target_pxpm) for m in grid_margin]
    grid_size_px = [map_size_px[0] - grid_margin_px[1] - grid_margin_px[3], map_size_px[1] - grid_margin_px[0] - grid_margin_px[2]]

    # Get the raster map
    kept_layers = [] # Reambulation layers as drawn, saved in inputs_dir
    if raster_folder != '':
        grid_raster = get_raster_map(raster_type, raster_folder, zoom_adjust, map_bounds, pt.sub(0.1, 0.8))
        grid_img = Image.fromarray(rasterio.plot.reshape_as_image(grid_raster), 'RGB')
        if len(reambulation_layers) > 0:
            pt.msg('Reambulacija karte')
            grid_img, kept_layers = reambulate_raster(grid_img, map_bounds, reambulation_layers, inputs_dir, pt.sub(0.5, 0.85))

        grid_img = grid_img.resize(grid_size_px, resample=Image.Resampling.LANCZOS)
        pt.step(0.9)
    else:
        logger.info('Skipping raster map.')
        grid_img = Image.new('RGB', grid_size_px, 0xFFFFFF)
        pt.step(0.9)

    if pas_mix > 0 and raster_type != dto.RasterType.PAS:
        pt.msg('Mešanje lidar senčenja')
        grid_img = mix_pas(grid_img, map_bounds, pas_mix, pt.sub(0.9, 0.95))

    # Create a transformer for converting between the grid and the world
    grid_to_world_tr = rasterio.transform.AffineTransformer(rasterio.transform.from_bounds(*map_bounds, *grid_img.size))

    # Create a transformer for converting between the map and the world
    map_sw = grid_to_world_tr.xy(grid_size_px[1] + grid_margin_px[2], -grid_margin_px[3])
    map_ne = grid_to_world_tr.xy(-grid_margin_px[0], grid_size_px[0] + grid_margin_px[1])
    map_to_world_tr = rasterio.transform.AffineTransformer(rasterio.transform.from_bounds(*map_sw, *map_ne, *map_img.size))

    # Add a helper function that swaps returned columns and rows
    def add_colrow_to_transformer(tr):
        tr.colrow = lambda x, y: tr.rowcol(x, y)[::-1]
        return tr
    
    map_to_grid_offset = map_to_world_tr.rowcol(*grid_to_world_tr.xy(0,0))[::-1]
    def map_to_grid(x, y):
        return (x - map_to_grid_offset[0], y - map_to_grid_offset[1])
    
    logger.info(f'Created map and grid images. ({map_size_px} - {map_bounds})')
    
    pt.step(1)
    return map_img, grid_img, add_colrow_to_transformer(map_to_world_tr), add_colrow_to_transformer(grid_to_world_tr), add_colrow_to_transformer(real_to_map_tr), map_to_grid, kept_layers


def draw_grid(map_img, grid_img, grid_margin, map_to_world_tr, grid_to_world_tr, real_to_map_tr, raster_type, epsg, edge_wgs84, map_to_grid, skip_grid_lines, pt: ProgressTracker = NoProgress):
    map_draw = ImageDraw.Draw(map_img)
    pt.step(0)
    # Draw grid on the map
    logger.info('Drawing grid.')
    map_img.paste(grid_img, real_to_map_tr.colrow(grid_margin[3], grid_margin[0]))
    pt.step(0.3)

    # Draw grid border
    logger.info('Drawing grid border.')
    border0 = map_to_world_tr.colrow(*grid_to_world_tr.xy(-1, -1))
    grid_border = (border0[0], border0[1], border0[0] + grid_img.size[0] + 1, border0[1] + grid_img.size[1] + 1)
    map_draw.rectangle(grid_border, outline='black', width=2)
    pt.step(0.4)

    grid_font = ImageFont.truetype('timesi.ttf', 48)
    border_bottom_px = 0

    # Draw coordinate system
    if epsg != 'Brez':
        cs_from = pyproj.CRS.from_epsg(3794)
        cs_to = pyproj.CRS.from_epsg(int(epsg.split(':')[1]))
        cs_from_to_tr = pyproj.Transformer.from_crs(cs_from, cs_to)
        cs_to_from_tr = pyproj.Transformer.from_crs(cs_to, cs_from)

        logger.info(f'Drawing coordinate system. - ({cs_to.name})')

        if not cs_to.is_projected:
            raise ProgressError('Želeni koordinatni sistem mora biti projeciran.')

        # Do not draw grid lines near black pixels in the map
        def should_draw_grid_line(x0, y0, line_dir):
            (x0, y0) = map_to_grid(x0, y0)
            
            # check 3 wide area += 10 dir around the point for dark pixels (black or near black)
            if line_dir == 'x':
                for x in range(x0 - 2, x0 + 3):
                    if x < 0 or x >= grid_img.size[0]:
                        continue
                    for y in range(y0 - 10, y0 + 10):
                        if y < 0 or y >= grid_img.size[1]:
                            continue
                        col = grid_img.getpixel((x, y))
                        if col[0] < 20 and col[1] < 20 and col[2] < 20:
                            return False
            else:
                for x in range(x0 - 10, x0 + 10):
                    if x < 0 or x >= grid_img.size[0]:
                        continue
                    for y in range(y0 - 2, y0 + 3):
                        if y < 0 or y >= grid_img.size[1]:
                            continue
                        col = grid_img.getpixel((x, y))
                        if col[0] < 20 and col[1] < 20 and col[2] < 20:
                            return False

            return True

        auto_darken = True
        # DTK25 has baked in grid lines, so we just repaint them
        if raster_type == dto.RasterType.DTK25:
            auto_darken = False

        # Draw grid lines on the map
        def draw_grid_line(x0, y0, x1, y1, line_dir):
            x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
            gx0, gy0 = map_to_grid(x0, y0)
            gx1, gy1 = map_to_grid(x1, y1)
            if line_dir == 'x':
                assert(abs(gx0 - gx1) <= 1)
                if max(gx0, gx1) >= grid_img.size[0] or min(gx0, gx1) < 0:
                    return # skip line if it is outside the grid
                for y in range(int(y0), int(y1)):
                    if not auto_darken or should_draw_grid_line(x0, y, line_dir):
                        map_draw.line((x0, y, x0 + 1, y), fill='black')
                    else:
                        # Darken the pixel
                        col = grid_img.getpixel(map_to_grid(x0, y))
                        col = (max(0, col[0] - 90), max(0, col[1] - 90), max(0, col[2] - 90))              
                        map_draw.line((x0, y, x0 + 1, y), fill=col)

            elif line_dir == 'y':
                assert(abs(gy0 - gy1) <= 1)
                if max(gy0, gy1) >= grid_img.size[1] or min(gy0, gy1) < 0:
                    return # skip line if it is outside the grid
                for x in range(int(x0), int(x1)):
                    if not auto_darken or should_draw_grid_line(x, y0, line_dir):
                        map_draw.line((x, y0, x, y0 + 1), fill='black')
                    else:
                        # Darken the pixel
                        col = grid_img.getpixel(map_to_grid(x, y0))
                        col = (max(0, col[0] - 90), max(0, col[1] - 90), max(0, col[2] - 90))
                        map_draw.line((x, y0, x, y0 + 1), fill=col)

        superscript_map = {
            "0": "", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹"}

        grid_edge_ws = grid_to_world_tr.xy(grid_img.size[1], 0)
        grid_edge_en = grid_to_world_tr.xy(0, grid_img.size[0])

        # Convert to target coordinate system
        grid_edge_ws = cs_from_to_tr.transform(grid_edge_ws[0], grid_edge_ws[1])
        grid_edge_en = cs_from_to_tr.transform(grid_edge_en[0], grid_edge_en[1])

        grid_edge_ws_grid = (math.ceil(grid_edge_ws[0] / 1000) * 1000, math.ceil(grid_edge_ws[1] / 1000) * 1000)
        grid_edge_en_grid = (math.floor(grid_edge_en[0] / 1000 + 1) * 1000, math.floor(grid_edge_en[1] / 1000 + 1) * 1000)

        pt.step(0.5)
        for x in range(int(grid_edge_ws_grid[0]), int(grid_edge_en_grid[0]), 1000):
            xline_s = map_to_world_tr.colrow(*cs_to_from_tr.transform(x, grid_edge_ws[1]))
            xline_n = map_to_world_tr.colrow(*cs_to_from_tr.transform(x, grid_edge_en[1]))
            if not skip_grid_lines:
                draw_grid_line(xline_n[0], xline_n[1], xline_s[0], xline_s[1] - 1, 'x')
            cord = f'{int(x):06}'
            if x == grid_edge_ws_grid[0] or x == grid_edge_en_grid[0] - 1000:
                txt = f'{superscript_map[cord[-6]]}{cord[-5:-3]}'
            else:
                txt = f'{cord[-5:-3]}'
            map_draw.text((xline_s[0], xline_s[1] + 5), txt, fill='black', align='center', anchor='mt', font=grid_font)
            map_draw.text((xline_n[0], xline_n[1] - 5), txt, fill='black', align='center', anchor='ms', font=grid_font)

        pt.step(0.6)
        for y in range(int(grid_edge_ws_grid[1]), int(grid_edge_en_grid[1]), 1000):
            yline_w = map_to_world_tr.colrow(*cs_to_from_tr.transform(grid_edge_ws[0], y))
            yline_e = map_to_world_tr.colrow(*cs_to_from_tr.transform(grid_edge_en[0], y))
            if not skip_grid_lines:
                draw_grid_line(yline_w[0], yline_w[1], yline_e[0] - 1, yline_e[1], 'y')
            cord = f'{int(y):06}'
            if y == grid_edge_ws_grid[1] or y == grid_edge_en_grid[1] - 1000:
                txt = f'{superscript_map[cord[-6]]}{cord[-5:-3]}'
            else:
                txt = f'{cord[-5:-3]}'
            map_draw.text((yline_w[0] - 5, yline_w[1]), txt, fill='black', align='center', anchor='rm', font=grid_font)
            map_draw.text((yline_e[0] + 5, yline_e[1]), txt, fill='black', align='center', anchor='lm', font=grid_font)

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
            border_margins = [0.002 * TARGET_DPI / 0.0254] * 2
        wgs_border = (grid_border[0] - border_margins[0], grid_border[1] - border_margins[1], grid_border[2] + border_margins[0], grid_border[3] + border_margins[1])
        map_draw.rectangle(wgs_border, outline='black', width=2)

        # Extend inner edge to the border
        map_draw.line((grid_border[0], wgs_border[1], grid_border[0], wgs_border[3]), fill='black', width=2)
        map_draw.line((grid_border[2], wgs_border[1], grid_border[2], wgs_border[3]), fill='black', width=2)
        map_draw.line((wgs_border[0], grid_border[1], wgs_border[2], grid_border[1]), fill='black', width=2)
        map_draw.line((wgs_border[0], grid_border[3], wgs_border[2], grid_border[3]), fill='black', width=2)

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
        d96_tr = pyproj.Transformer.from_crs(crs_to, crs_from)

        txt_lat = lambda lat: f'φ = {deg_to_deg_min_sec(lat)}'
        txt_lon = lambda lon: f'λ = {deg_to_deg_min_sec(lon)}'

        # Show NW corner
        wgs_nw = wgs_tr.transform(*grid_to_world_tr.xy(0, 0))
        a4_draw_text_rotate((wgs_border[0] - 5, grid_border[1]), -1, 0, txt_lat(wgs_nw[0]), 90, grid_font)
        map_draw.text((grid_border[0], wgs_border[1] - 5), txt_lon(wgs_nw[1]), fill='black', align='center', anchor='lb', font=grid_font)

        # Show NE corner
        wgs_ne = wgs_tr.transform(*grid_to_world_tr.xy(0, grid_img.size[0]))
        a4_draw_text_rotate((wgs_border[2] + 5, grid_border[1]), 0, 0, txt_lat(wgs_ne[0]), -90, grid_font)
        map_draw.text((grid_border[2], wgs_border[1] - 5), txt_lon(wgs_ne[1]), fill='black', align='center', anchor='rb', font=grid_font)

        # Show SE corner
        wgs_se = wgs_tr.transform(*grid_to_world_tr.xy(grid_img.size[1], grid_img.size[0]))
        a4_draw_text_rotate((wgs_border[2] + 5, grid_border[3]), 0, -1, txt_lat(wgs_se[0]), -90, grid_font)
        map_draw.text((grid_border[2], wgs_border[3] + 5), txt_lon(wgs_se[1]), fill='black', align='center', anchor='rt', font=grid_font)

        # Show SW corner
        wgs_sw = wgs_tr.transform(*grid_to_world_tr.xy(grid_img.size[1], 0))
        a4_draw_text_rotate((wgs_border[0] - 5, grid_border[3]), -1, -1, txt_lat(wgs_sw[0]), 90, grid_font)
        map_draw.text((grid_border[0], wgs_border[3] + 5), txt_lon(wgs_sw[1]), fill='black', align='center', anchor='lt', font=grid_font)

        pt.step(0.9)
        # Show NW - NE minute markers
        avg_lat_n = (wgs_nw[0] + wgs_ne[0]) / 2
        sec_we_n = (math.ceil(wgs_nw[1] * 60), math.floor(wgs_ne[1] * 60))
        for sec in range(sec_we_n[0], sec_we_n[1] + 1):
            xy = map_to_world_tr.colrow(*d96_tr.transform(avg_lat_n, sec / 60))
            map_draw.line((xy[0], wgs_border[1], xy[0], wgs_border[1] + border_margins[1] * 0.5), fill='black', width=2)

        # Show SE - NE minute markers
        avg_lon_e = (wgs_ne[1] + wgs_se[1]) / 2
        sec_sn_e = (math.ceil(wgs_se[0] * 60), math.floor(wgs_ne[0] * 60))
        for sec in range(sec_sn_e[0], sec_sn_e[1] + 1):
            xy = map_to_world_tr.colrow(*d96_tr.transform(sec / 60, avg_lon_e))
            map_draw.line((wgs_border[2], xy[1], wgs_border[2] - border_margins[0] * 0.5, xy[1]), fill='black', width=2)

        # Show SW - SE minute markers
        avg_lat_s = (wgs_sw[0] + wgs_se[0]) / 2
        sec_we_s = (math.ceil(wgs_sw[1] * 60), math.floor(wgs_se[1] * 60))
        for sec in range(sec_we_s[0], sec_we_s[1] + 1):
            xy = map_to_world_tr.colrow(*d96_tr.transform(avg_lat_s, sec / 60))
            map_draw.line((xy[0], wgs_border[3], xy[0], wgs_border[3] - border_margins[1] * 0.5), fill='black', width=2)

        # Show SW - NW minute markers
        avg_lon_w = (wgs_sw[1] + wgs_nw[1]) / 2
        sec_sn_w = (math.ceil(wgs_sw[0] * 60), math.floor(wgs_nw[0] * 60))
        for sec in range(sec_sn_w[0], sec_sn_w[1] + 1):
            xy = map_to_world_tr.colrow(*d96_tr.transform(sec / 60, avg_lon_w))
            map_draw.line((wgs_border[0], xy[1], wgs_border[0] + border_margins[0] * 0.5, xy[1]), fill='black', width=2)

        pt.step(1)
        return real_to_map_tr.xy(0, wgs_border[3])[0]
    else:
        logger.info('Skipping WGS84 edge drawing.')
        pt.step(1)
        return real_to_map_tr.xy(0, grid_border[3] + border_bottom_px)[0]

def draw_markings(map_img, bbox, naslov1, naslov2, dodatno, slikal, slikad, epsg, edge_wgs84, target_scale, raster_source, pas_mix, two_rows, real_to_map_tr, pt: ProgressTracker = NoProgress):
    map_draw = ImageDraw.Draw(map_img)
    
    scale_font = ImageFont.truetype('timesi.ttf', 24)
    map_info_font = ImageFont.truetype('timesi.ttf', 28)

    pt.step(0)

    # Draw the scale
    scale_max_size = 0.05 # 5 cm
    if map_img.size[0] < map_img.size[1]:
        scale_max_size = 0.03 # 3 cm
    scale_max_size = min(scale_max_size, (bbox[2] - bbox[0]) * 0.15) # Leave room for the text on narrow paper
    # Find the largest scale that fits the map:
    # 5m, 10m, 20m, 50m, 100m, 200m, 500m, 1km, 2km, 5km, 10km, 20km, 50km, 100km, 200km, 500km, 1000km
    scale_sizes = [5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000, 200000, 500000, 1000000][::-1]
    scale_size = next((s for s in scale_sizes if s / target_scale <= scale_max_size), None)

    if scale_size is None:
        scale_size = scale_max_size * target_scale

    logger.info(f'Drawing scale. ({scale_size}m)')

    # Scale position
    scale_height = scale_font.getbbox('0')[3]
    scale_length = scale_size / target_scale
    scale_line_p0 = real_to_map_tr.colrow(bbox[0], bbox[3])
    scale_line_p1 = real_to_map_tr.colrow(bbox[0] + scale_length, bbox[3])

    # Main scale line
    map_draw.line((*scale_line_p0, *scale_line_p1), fill='black', width=2)
    map_draw.line((*scale_line_p0, scale_line_p0[0], scale_line_p0[1] - scale_height), fill='black', width=2)
    map_draw.line((*scale_line_p1, scale_line_p1[0], scale_line_p1[1] - scale_height), fill='black', width=2)
    
    # Scale text
    scale_txt = lambda s: f'{s}m' if s < 1000 else f'{s//1000}km'
    map_draw.text((scale_line_p0[0], scale_line_p0[1] - scale_height - 5), scale_txt(0), fill='black', align='center', anchor='lb', font=scale_font)
    map_draw.text((scale_line_p1[0], scale_line_p1[1] - scale_height - 5), scale_txt(scale_size), fill='black', align='center', anchor='rb', font=scale_font)

    # Scale markings
    for i in range(1, 20):
        scale_line_p = real_to_map_tr.colrow(bbox[0] + i * scale_length / 20, bbox[3])
        i_scale_height = scale_height / 2
        if i % 2 == 0:
            i_scale_height *= 1.2
        if i % 5 == 0:
            i_scale_height *= 1.5
        map_draw.line((*scale_line_p, scale_line_p[0], scale_line_p[1] - i_scale_height), fill='black', width=2)

    pt.step(0.5)
    # Map info
    logger.info('Drawing map info.')
    def get_coord_system_name():
        if epsg == 'Brez':
            if edge_wgs84:
                return 'WGS84'
            return 'Brez'
        extra = ''
        if edge_wgs84:
            extra = ', WGS84'

        crs = pyproj.CRS.from_epsg(int(epsg.split(':')[1]))

        crs_epsg = crs.to_epsg()
        if crs_epsg == 3794:
            return f'D96/TM{extra}'
        elif crs_epsg == 3912:
            return f'D48/GK{extra}'
        elif crs_epsg == 8687:
            return f'D96/UTM33N{extra}'
        elif crs_epsg == 32633:
            return f'WGS84/UTM33N{extra}'
        else:
            return f'{crs.name}:{crs.to_epsg()}{extra}'

    ekvidistanca = {
        'dtk50': '20m',
        'dtk25': '10m',
        'dtk10': '10m',
        'dtk5': '5m',
        'otm': '10m',
        'osm': 'Brez',
        'pas': 'Brez',
        'pof': 'Brez',
        '': 'Brez'
    }[raster_source]

    map_info_txt = [
        f'Koord. sistem: {get_coord_system_name()}',
        f'Merilo: 1:{int(target_scale)}',
        f'Ekvidistanca: {ekvidistanca}',
    ][::-1]
    
    map_info_p0 = [scale_line_p1[0] + 10, scale_line_p1[1]]
    for txt in map_info_txt:
        map_draw.text(map_info_p0, txt, anchor='lb', fill='black', align='left', font=map_info_font)
        map_info_p0[1] -= map_info_font.getbbox(txt)[3]

    pt.step(0.8)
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
        'otm': 'OpenTopoMap (CC-BY-SA)',
        'osm': 'OpenStreetMap (CC-BY-SA)',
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

    map_source_txt = [
        f'Vir: {vir}',
        f'© {vir_attr}; Ustvarjeno s {SITE_HOST}',
        f'{dodatno}'
    ][::-1]
    map_source_p0 = list(real_to_map_tr.colrow(bbox[2], bbox[3]))
    # map_source_p0[1] = scale_line_p1[1]
    for txt in map_source_txt:
        map_draw.text(map_source_p0, txt, anchor='rb', fill='black', align='right', font=map_info_font)
        map_source_p0[1] -= map_info_font.getbbox(txt)[3]

    pt.step(0.9)
    # Title and logos go between the scale/info and source blocks, or on their own row above them on narrow paper
    logger.info(f'Drawing title. {naslov1} {naslov2}')
    x0, y0 = real_to_map_tr.colrow(bbox[0], bbox[1])
    x1, y1 = real_to_map_tr.colrow(bbox[2], bbox[3])
    gap = 30
    if two_rows:
        y1 = y0 + TWO_ROW_FOOTER_EXTRA_M * TARGET_DPI / 0.0254
        title_max_w = x1 - x0
    else:
        left_w = scale_line_p1[0] - scale_line_p0[0] + 10 + max(map_info_font.getlength(t) for t in map_info_txt)
        right_w = max(map_info_font.getlength(t) for t in map_source_txt)
        title_max_w = x1 - x0 - 2 * (max(left_w, right_w) + gap)

    logo_margin = 30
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
        logo.thumbnail(((y1 - y0) * 0.8, (y1 - y0) * 0.8))
        logos.append(logo)

    # Shrink the title and logos together to fit, down to half size
    title_lines = [naslov1, naslov2] if naslov1 and naslov2 else [f'{naslov1}{naslov2}']
    full_w = max(ImageFont.truetype('times.ttf', 60).getlength(t) for t in title_lines)
    full_w += sum(logo.size[0] + logo_margin for logo in logos if logo)
    fit = min(1, max(0.5, title_max_w / full_w)) if full_w else 1
    for logo in logos:
        if logo and fit < 1:
            logo.thumbnail((logo.size[0] * fit, logo.size[1] * fit))
    title_font = ImageFont.truetype('times.ttf', int(60 * fit))
    title_w = max(title_font.getlength(t) for t in title_lines)

    cx = (x0 + x1) / 2
    if len(title_lines) == 2:
        title_y = y1
        for txt in title_lines[::-1]:
            map_draw.text((cx, title_y), txt, fill='black', align='center', anchor='mb', font=title_font)
            title_y -= title_font.getbbox(txt)[3]
    else:
        map_draw.text((cx, (y0 + y1) / 2), title_lines[0], fill='black', align='center', anchor='mm', font=title_font)

    logo_l, logo_d = logos
    if logo_l:
        p0 = (int(cx - title_w / 2 - logo_l.size[0] - logo_margin), int((y0 + y1 - logo_l.size[1]) / 2))
        map_img.paste(logo_l, p0, logo_l if logo_l.mode == 'RGBA' else None)
    if logo_d:
        p0 = (int(cx + title_w / 2 + logo_margin), int((y0 + y1 - logo_d.size[1]) / 2))
        map_img.paste(logo_d, p0, logo_d if logo_d.mode == 'RGBA' else None)

    pt.step(1)

def draw_preview_grid(grid_img, bounds, epsg, pt: ProgressTracker = NoProgress):
    pt.step(0)
    grid_draw = ImageDraw.Draw(grid_img)
    grid_font = ImageFont.truetype('timesbi.ttf', 48)
    grid_to_world_tr = rasterio.transform.AffineTransformer(rasterio.transform.from_bounds(*bounds, *grid_img.size))
    grid_to_world_tr.colrow = lambda x, y: grid_to_world_tr.rowcol(x, y)[::-1]
    cs_from = pyproj.CRS.from_epsg(3794)
    cs_to = pyproj.CRS.from_epsg(int(epsg.split(':')[1]))
    cs_from_to_tr = pyproj.Transformer.from_crs(cs_from, cs_to)
    cs_to_from_tr = pyproj.Transformer.from_crs(cs_to, cs_from)

    logger.info(f'Drawing coordinate system. - ({cs_to.name})')

    if not cs_to.is_projected:
        raise ValueError('The target coordinate system must be projected.')

    superscript_map = {
        "0": "", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹"}

    grid_edge_ws = grid_to_world_tr.xy(grid_img.size[1], 0)
    grid_edge_en = grid_to_world_tr.xy(0, grid_img.size[0])

    # Convert to target coordinate system
    grid_edge_ws = cs_from_to_tr.transform(grid_edge_ws[0], grid_edge_ws[1])
    grid_edge_en = cs_from_to_tr.transform(grid_edge_en[0], grid_edge_en[1])

    grid_edge_ws_grid = (math.ceil(grid_edge_ws[0] / 1000) * 1000, math.ceil(grid_edge_ws[1] / 1000) * 1000)
    grid_edge_en_grid = (math.floor(grid_edge_en[0] / 1000 + 1) * 1000, math.floor(grid_edge_en[1] / 1000 + 1) * 1000)

    for x in range(int(grid_edge_ws_grid[0]), int(grid_edge_en_grid[0]), 1000):
        xline_s = grid_to_world_tr.colrow(*cs_to_from_tr.transform(x, grid_edge_ws[1]))
        xline_n = grid_to_world_tr.colrow(*cs_to_from_tr.transform(x, grid_edge_en[1]))
        grid_draw.line([xline_n, xline_s], fill='black')
        cord = f'{int(x):06}'
        txt = f'{superscript_map[cord[-6]]}{cord[-5:-3]}'
        grid_draw.text(xline_s, txt, fill='red', align='center', anchor='lb', font=grid_font)
        grid_draw.text(xline_n, txt, fill='red', align='center', anchor='lt', font=grid_font)

    pt.step(0.5)

    for y in range(int(grid_edge_ws_grid[1]), int(grid_edge_en_grid[1]), 1000):
        yline_w = grid_to_world_tr.colrow(*cs_to_from_tr.transform(grid_edge_ws[0], y))
        yline_e = grid_to_world_tr.colrow(*cs_to_from_tr.transform(grid_edge_en[0], y))
        cord = f'{int(y):06}'
        txt = f'{superscript_map[cord[-6]]}{cord[-5:-3]}'
        grid_draw.text(yline_w, txt, fill='red', align='center', anchor='lb', font=grid_font)
        grid_draw.text(yline_e, txt, fill='red', align='center', anchor='rb', font=grid_font)
        grid_draw.line([yline_w, yline_e], fill='black')

    pt.step(1)

def get_preview_image(bounds, epsg, raster_type, raster_source, zoom_adjust, pas_mix, preview_width_m, preview_height_m, pt: ProgressTracker = NoProgress):
    target_size = (
        int(preview_width_m * TARGET_DPI / 0.0254),
        int(preview_height_m * TARGET_DPI / 0.0254)
    )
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
        draw_preview_grid(grid_img, bounds, epsg, pt.sub(0.7, 1))
    else:
        logger.info('Skipping coordinate system drawing.')
        pt.step(1)

    return grid_img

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

    pt.msg('Pridobivanje podatkov')
    grid_margin = grid_margin_m(r.edge_wgs84, r.epsg, r.map_size_w_m)
    map_img, grid_img, map_to_world_tr, grid_to_world_tr, real_to_map_tr, map_to_grid, kept_layers = get_grid_and_map((r.map_size_w_m, r.map_size_h_m), (r.map_w, r.map_s, r.map_e, r.map_n), grid_margin, r.raster_type, r.raster_source, r.reambulation_layers, r.zoom_adjust, r.pas_mix, inputs_dir, pt.sub(0, 0.3))

    pt.msg('Risanje mreže')
    skip_grid_lines = r.raster_type == dto.RasterType.DTK25
    border_bottom = draw_grid(map_img, grid_img, grid_margin, map_to_world_tr, grid_to_world_tr, real_to_map_tr, r.raster_type, r.epsg, r.edge_wgs84, map_to_grid, skip_grid_lines, pt.sub(0.3, 0.5))

    if len(r.control_points.cps) > 0:
        pt.msg('Risanje KT')
        draw_control_points(map_img, map_to_world_tr, (r.map_w, r.map_s, r.map_e, r.map_n), r.control_points, pt.sub(0.5, 0.7))

    markings_bbox = (
        grid_margin[3],
        float(border_bottom),
        r.map_size_w_m - grid_margin[1],
        r.map_size_h_m - 0.005
    )

    pt.msg('Risanje oznak')
    draw_markings(map_img, markings_bbox, r.naslov1, r.naslov2, r.dodatno, r.slikal, r.slikad, r.epsg, r.edge_wgs84, r.target_scale, r.raster_type, r.pas_mix, r.map_size_w_m < TWO_ROW_FOOTER_MAX_W_M, real_to_map_tr, pt.sub(0.7, 0.8))

    logger.info(f'Saving map to: {output_file}')
    pt.msg('Izdelava predogleda karte')
    thumbnail = map_img.copy()
    thumbnail.thumbnail((1024, 1024))
    write_atomic(output_thumbnail, lambda f: thumbnail.save(f, format='webp'))

    if len(r.control_points.cps) > 0 and r.control_points.cp_report:
        pt.msg('Izdelava poročila KT')
        create_control_point_report(r, thumbnail, output_cp_report, pt.sub(0.8, 0.9)) # Overview matches the map page preview
    
    # Save the map using img2pdf (PIL uses JPEG compression for PDFs)
    with tempfile.TemporaryFile() as tf:
        pt.msg('Optimizacija karte')
        map_img.save(tf, format='png', dpi=(TARGET_DPI, TARGET_DPI)) # optimize=True took 4x longer for 1-2 % smaller
        pt.step(0.95)
        tf.seek(0)
        pt.msg('Shranjevanje karte')
        write_atomic(output_file, lambda f: f.write(img2pdf.convert(
                tf,
                layout_fun=img2pdf.get_fixed_dpi_layout_fun((TARGET_DPI, TARGET_DPI)), # img2pdf rounds the image DPI to an integer
                title=r.naslov1,
                subject=r.naslov2,
                author=PDF_AUTHOR,
                producer=f'Topograf {r.id}'
            )))
    
    # Keep the logos with the map, so it can be regenerated after it expires (the reambulation layers were kept
    # while drawing). The footer draws logos at most ~300 px, 512 px keeps regenerated maps the same. Lossless WebP.
    for key in ('slikal', 'slikad'):
        if not getattr(r, key):
            continue
        os.makedirs(inputs_dir, exist_ok=True)
        logo = Image.open(getattr(r, key), formats=UPLOAD_IMAGE_FORMATS)
        logo.thumbnail((512, 512), Image.Resampling.LANCZOS)
        name = os.path.splitext(os.path.basename(getattr(r, key)))[0] + '.webp'
        logo.save(os.path.join(inputs_dir, name), lossless=True)
        setattr(r, key, name)

    # Save the configuration (remove full paths)
    r.output_folder = os.path.basename(r.output_folder)
    r.raster_source = os.path.basename(r.raster_source)
    if not r.raster_source.startswith('https://'):
        r.raster_source = os.path.basename(r.raster_source)
    r.slikal = os.path.basename(r.slikal)
    r.slikad = os.path.basename(r.slikad)
    r.reambulation_layers = kept_layers # Names in inputs/, empty when there was no raster to draw them on
    # A regenerated map gets new names (content hashes), drop what this run did not keep
    if os.path.isdir(inputs_dir):
        for f in set(os.listdir(inputs_dir)) - {r.slikal, r.slikad, *kept_layers}:
            os.remove(os.path.join(inputs_dir, f))
    r.dmv125_folder = ''
    write_atomic(output_conf, lambda f: f.write(r.model_dump_json().encode()))
    pt.step(1)
    pt.msg('Končano')

def map_preview(r: dto.MapPreviewRequest, pt: ProgressTracker = NoProgress):
    logger.info(f'Creating map preview. ({r.map_w}, {r.map_s}, {r.map_e}, {r.map_n}, {r.epsg}, {r.raster_source})')
    bounds = (r.map_w, r.map_s, r.map_e, r.map_n)
    
    grid_margin = grid_margin_m(r.edge_wgs84, r.epsg, r.map_size_w_m)
    preview_size_m = (
        r.map_size_w_m - grid_margin[1] - grid_margin[3],
        r.map_size_h_m - grid_margin[0] - grid_margin[2]
    )

    grid_img = get_preview_image(bounds, r.epsg, r.raster_type, r.raster_source, r.zoom_adjust, r.pas_mix, *preview_size_m, pt.sub(0, 0.9))

    output_file = os.path.join(get_cache_dir('map_previews'), f'{r.id}.jpg')

    pt.msg('Shranjevanje predogleda')
    # JPEG: ~5x smaller than PNG and encodes in milliseconds, plenty for an on-screen preview
    write_atomic(output_file, lambda f: grid_img.convert('RGB').save(f, format='jpeg', quality=88, dpi=(TARGET_DPI, TARGET_DPI)))
    pt.step(1)
    pt.msg('Končano')

def map_reambulation(r: dto.MapReambulationRequest, pt: ProgressTracker = NoProgress):
    pt.step(0)
    logger.info(f'Creating map reambulation. ({r.map_w}, {r.map_s}, {r.map_e}, {r.map_n}, {r.epsg}, {r.raster_source})')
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

    pt.msg('Risanje mreže')
    grid_img = Image.new('RGBA', raster_img.size, (0, 0, 0, 0))
    draw_preview_grid(grid_img, bounds, r.epsg, pt.sub(0.4, 0.5))

    file_bounds = '_'.join(f'{v:.10g}' for v in bounds) # 447136.0 -> 447136, keeps decimals when there are any

    work_dir = get_cache_dir('create_reambulation')
    this_work_dir = os.path.join(work_dir, r.id)
    os.makedirs(this_work_dir, exist_ok=True)

    pt.msg('Shranjevanje slojev')
    reambulation_img.save(os.path.join(this_work_dir, f'reambulacija-{file_bounds}.png'))
    pt.step(0.6)
    grid_img.save(os.path.join(this_work_dir, f'koordinate-{file_bounds}.png'))
    pt.step(0.7)
    raster_img.save(os.path.join(this_work_dir, f'osnova-{file_bounds}.png'))
    for name, img in extra_layers.items():
        img.save(os.path.join(this_work_dir, f'{name}-{file_bounds}.png'))
    pt.step(0.8)

    images = {'osnova': raster_img, 'koordinate': grid_img, 'reambulacija': reambulation_img, **extra_layers}
    for name, img in images.items():
        # World file C, F is the top-left pixel center
        transform = rasterio.transform.from_bounds(r.map_w, r.map_s, r.map_e, r.map_n, *img.size) * rasterio.transform.Affine.translation(0.5, 0.5)
        with open(os.path.join(this_work_dir, f'{name}-{file_bounds}.pgw'), 'w') as f:
            f.writelines(f'{v}\n' for v in (transform.a, transform.d, transform.b, transform.e, transform.c, transform.f))

    pt.msg('Arhiviranje slojev')
    dst_dir = get_cache_dir('reambulations')
    archive = shutil.make_archive(os.path.join(dst_dir, f'{r.id}.{os.getpid()}.part'), 'zip', this_work_dir)
    os.replace(archive, os.path.join(dst_dir, f'{r.id}.zip'))

    shutil.rmtree(this_work_dir, ignore_errors=True)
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
    args = parser.parse_args()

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

        prune_caches()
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
