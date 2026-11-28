import hashlib
import json
import logging
import os
import tempfile
from PIL import Image

### STATIC CONFIGURATION ###

# General settings
USE_CACHE = True
# Uploaded logos and reambulation layers: only these formats (no Ghostscript for EPS posing as .png) and a pixel cap
# against decompression bombs (Pillow refuses above 2x this)
UPLOAD_IMAGE_FORMATS = ['PNG', 'JPEG', 'WEBP']
Image.MAX_IMAGE_PIXELS = 50_000_000

TARGET_DPI = 317.5 # Native print resolution of DTK50 (4 m per pixel at 1:50 000)
SITE_HOST = 'topograf.scuke.si'
SITE_URL = f'https://{SITE_HOST}'
PDF_AUTHOR = f'Topograf - {SITE_HOST}'

# Paper the frame outside the map takes by (WGS84 edge, grid): (top, sides, the labels band below the map). Top and sides
# hold the grid labels and the WGS84 edge with its labels, or only a paper edge without them.
FRAME_M = {
    (True, True): (0.011, 0.0142, 0.0038),
    (True, False): (0.0092, 0.0108, 0.002), # The WGS84 band shrinks to 2 mm without grid labels in it
    (False, True): (0.0071, 0.009, 0.0039),
    (False, False): (0.0045, 0.005, 0),
}
# The footer below the labels band: a two line title (9.7 mm) and the paper edge (5 mm, see draw_footer), narrower
# paper gets a row above it for the title
FOOTER_M = 0.0157
TWO_ROW_FOOTER_MAX_W_M = 0.2
TWO_ROW_FOOTER_TITLE_M = 0.011

def grid_margin_m(edge_wgs84: bool, epsg: str, map_size_w_m: float, layout: str) -> list[float]:
    """Paper margin around the map [top, right, bottom, left]. Keep in sync with grid_margin_m in src/lib/map_settings.ts"""
    top, side, band = FRAME_M[edge_wgs84, epsg != 'Brez']
    if layout == 'full_page':
        return [top, side, top, side]
    bottom = band + FOOTER_M + (TWO_ROW_FOOTER_TITLE_M if map_size_w_m < TWO_ROW_FOOTER_MAX_W_M else 0)
    return [top, side, bottom, side]

# Control point reporting settings
CP_REPORT_PAGE_SIZE_M = (0.21, 0.297) # A4
CP_REPORT_PAGE_MARGIN_M = (0.012, 0.017, 0.012, 0.017) # Margin around the A4 paper in meters [top, right, bottom, left]
CP_REPORT_GRID_SIZE = (2, 6) # 2x6 grid
CP_REPORT_PREVIEW_SIZE_RADIUS_M = 300 # Radius of the preview image in meters

### /STATIC CONFIGURATION ###

# Setup logging
logger = logging.getLogger('create_map')
logger.setLevel(logging.DEBUG)

OUTPUT_DIR = os.path.join(tempfile.gettempdir(), '.create_map_cache')

def get_cache_dir(folder: str = ''):
    cache_dir = OUTPUT_DIR
    if not os.path.exists(cache_dir):
        os.makedirs(cache_dir)

    if folder:
        cache_dir = os.path.join(cache_dir, folder)
        if not os.path.exists(cache_dir):
            os.makedirs(cache_dir)

    return cache_dir

def get_cache_index(o: dict):
    return hashlib.md5(json.dumps(o, sort_keys=True).encode('utf-8')).hexdigest()

# Convert decimal degrees to DD°MM'SS" format
def deg_to_deg_min_sec(deg, precision=0):
    # Round the total seconds first, so 46°02'00" does not come out as 46°01'59" or 46°01'60"
    total_s = round(abs(deg) * 3600, precision)
    d, rest = divmod(total_s, 3600)
    m, s = divmod(rest, 60)
    sign = '-' if deg < 0 else ''
    s_txt = f'{int(s):02}' if precision == 0 else f'{s:0{3 + precision}.{precision}f}'
    return f'{sign}{int(d)}°{int(m):02}\'{s_txt}"'

def write_atomic(path, write):
    """Write through a temporary file, so a killed process never leaves a partial file that is later reused as a cache hit"""
    tmp = f'{path}.{os.getpid()}.part'
    with open(tmp, 'wb') as f:
        write(f)
    os.replace(tmp, path)
