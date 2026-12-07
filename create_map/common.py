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
PX_PER_M = TARGET_DPI / 0.0254 # Pixels per metre of paper
SITE_HOST = 'topograf.scuke.si'
SITE_URL = f'https://{SITE_HOST}'
PDF_AUTHOR = f'Topograf - {SITE_HOST}'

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
    cache_dir = os.path.join(OUTPUT_DIR, folder)
    os.makedirs(cache_dir, exist_ok=True) # Other map processes create the same folders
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
