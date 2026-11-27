import hashlib
import json
import logging
import os
import tempfile

### STATIC CONFIGURATION ###

# General settings
USE_CACHE = True
TARGET_DPI = 317.5 # Native print resolution of DTK50 (4 m per pixel at 1:50 000)
PDF_AUTHOR = 'Topograf - topograf.scuke.si'

# Map settings
GRID_MARGIN_M = [0.011, 0.0141, 0.0195, 0.0143] # Margin around the A4 paper in meters [top, right, bottom, left]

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
    d = int(deg)
    m = int((deg - d) * 60)
    if precision > 0:
        s = (deg - d - m / 60) * 3600
        s = round(s, precision)
    else:
      s = int((deg - d - m / 60) * 3600)
    return f'{d}°{m:02}\'{s:02}"'
