import contextlib
import itertools
import json
import math
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional
import contextily
import numpy as np
import pyproj
import rasterio
import rasterio.enums
import rasterio.warp
import rasterio.plot
import rasterio.transform
import requests
import shapely
import urllib3
import xyzservices
from PIL import Image, ImageChops
import dto
from common import logger, SITE_URL, USE_CACHE, get_cache_dir, get_cache_index, write_atomic, UPLOAD_IMAGE_FORMATS
from progress import ProgressTracker, NoProgress, ProgressError

def get_raster_map_bounds(raster_folder: str, pt: ProgressTracker = NoProgress):
    """
    Returns the bounds of the rasters inside the folder as a dictionary with the filename as the key.

    Parameters
    ----------
    raster_folder : str
        The folder containing the raster files.
    """
    pt.step(0)
    folder_hash = get_cache_index({'raster_folder': os.path.abspath(raster_folder)})
    bounds_cache_fn = os.path.join(get_cache_dir('tile_bounds'), f'{folder_hash}-bounds-cache.json')

    if os.path.exists(bounds_cache_fn) and USE_CACHE:
        with open(bounds_cache_fn, 'r') as f:
            pt.step(0.9)
            bounds = json.load(f)
            pt.step(1)
            logger.info(f'Using cached raster bounds. - ({folder_hash})')
            return bounds

    raster_files = [f for f in os.listdir(raster_folder) if f.endswith(".tif")]
    bounds = {}
    for filename in pt.over_range(0.1, 0.9, raster_files):
        fp = os.path.join(raster_folder, filename)
        with rasterio.open(fp) as src:
            bounds[filename] = [*src.bounds]

    write_atomic(bounds_cache_fn, lambda f: f.write(json.dumps(bounds).encode()))

    pt.step(1)
    logger.info(f'Discovered raster bounds. - ({folder_hash})')
    return bounds

def warp_to_bounds(sources, bounds: tuple[float], res: float):
    """Mosaic of sources (band array or rasterio.band, transform, crs) resampled onto exactly bounds (D96/TM) at res m
    per pixel. Each pixel takes the darkest source value, so a tile's white collar gives way to its neighbour."""
    width, height = round((bounds[2] - bounds[0]) / res), round((bounds[3] - bounds[1]) / res)
    dst_transform = rasterio.transform.from_bounds(*bounds, width, height)
    mosaic = np.full((3, height, width), 255, np.uint8)
    for source, transform, crs in sources:
        warped = np.full_like(mosaic, 255) # Left white outside the source
        rasterio.warp.reproject(source, warped, src_transform=transform, src_crs=crs, dst_transform=dst_transform,
                                dst_crs='EPSG:3794', init_dest_nodata=False, resampling=rasterio.enums.Resampling.lanczos)
        np.minimum(mosaic, warped, out=mosaic)
    return mosaic

def get_raster_map_tiles(tiles_url: str, zoom_adjust: int, max_zoom: int, bounds: tuple[float], pt: ProgressTracker = NoProgress):
    """
    Gets the raster map from a tile server.
    
    Parameters
    ----------
    tiles_url : str
        The URL of the tile server.
    bounds : tuple (west, south, east, north)
        The bounds of the area to be merged. EPSG:3794
    """
    pt.step(0)

    crs_from = pyproj.CRS.from_epsg(3794)
    crs_to = pyproj.CRS.from_epsg(3857)
    transformer = pyproj.Transformer.from_crs(crs_from, crs_to)

    # Convert bounds to EPSG:3857
    corners = [
        transformer.transform(bounds[0], bounds[1]), # SW
        transformer.transform(bounds[2], bounds[1]), # SE
        transformer.transform(bounds[2], bounds[3]), # NE
        transformer.transform(bounds[0], bounds[3])  # NW
    ]
    bounds_3857 = [
        min(c[0] for c in corners),
        min(c[1] for c in corners),
        max(c[0] for c in corners),
        max(c[1] for c in corners)
    ]

    # Get the tiles
    logger.info(f'Getting raster map tiles. - ({bounds_3857})')
    try:
        # Download the tiles
        pt.step(0.1)
        source = xyzservices.TileProvider(url=tiles_url, attribution="", name="url", max_zoom=max_zoom)
        contextily.set_cache_dir(get_cache_dir('tiles'))
        logger.info(f'Using zoom adjustment of {zoom_adjust}')
        mosaic_web, extent_web = contextily.bounds2img(*bounds_3857, source=source, zoom_adjust=zoom_adjust, n_connections=2) # The OSM tile policy allows 2
        # Warp the tiles to EPSG:3794 at about their own resolution, without the alpha channel
        pt.step(0.6)
        h, w = mosaic_web.shape[:2]
        left, right, bottom, top = extent_web
        res = rasterio.warp.calculate_default_transform('EPSG:3857', 'EPSG:3794', w, h, left, bottom, right, top)[0].a
        transform = rasterio.transform.from_bounds(left, bottom, right, top, w, h)
        mosaic = warp_to_bounds([(rasterio.plot.reshape_as_raster(mosaic_web[:, :, :3]), transform, 'EPSG:3857')], bounds, res)
        pt.step(1)
        return mosaic
    except requests.HTTPError as e:
        if '404' in str(e):
            raise ProgressError('Rasterski strežnik ne more pokriti željenega območja') from e
        
        logger.error(f'Raster tile request failed. - ({e})')
        raise ProgressError('Napaka pri pridobivanju podatkov iz strežnika') from e
    except Exception as e:
        raise ProgressError('Napaka pri pridobivanju podatkov iz strežnika') from e

# GURS WMTS layers, all on the EPSG:3794_BDOF5 tile matrix set (from the service's GetCapabilities)
GURS_LAYERS = {
    dto.RasterType.PAS: 'SI.GURS.ZPDZ:LIDAR',  # Lidar hillshade (Podobe analitičnega senčenja)
    dto.RasterType.POF: 'SI.GURS.ZPDZ:DOF025',  # Orthophoto
}
GURS_MATRIX_SET = 'EPSG:3794_BDOF5'
GURS_TOP_LEFT = (370000.0, 196500.0)
GURS_LEVEL_RES = {11: 2.8, 12: 1.4, 13: 0.7, 14: 0.28, 15: 0.14, 16: 0.07}  # m per pixel
GURS_TILE_PX = 256
GURS_MAX_TILES = 3000
GURS_WMTS_URL = 'https://ipi.eprostor.gov.si/gwc-si-gurs-dts/service/wmts'
# The server answers 407 to the default python-requests User-Agent
GURS_USER_AGENT = f'Topograf/1.0 (+{SITE_URL})'

TILE_CACHE_MAX_AGE_S = 7 * 24 * 3600

def prune_old_files(folder: str, max_age_s: float):
    """Deletes files older than max_age_s, and folders that are empty and untouched for as long."""
    now = time.time()
    for root, _, files in os.walk(folder, topdown=False):
        # Another map process may be pruning or writing at the same time
        with contextlib.suppress(FileNotFoundError):
            for name in files:
                fp = os.path.join(root, name)
                if now - os.path.getmtime(fp) > max_age_s:
                    os.remove(fp)
        with contextlib.suppress(OSError):
            # A fresh (or just emptied) folder has a new mtime, so it waits for the next week
            if root != folder and not os.listdir(root) and now - os.path.getmtime(root) > max_age_s:
                os.rmdir(root)

CACHE_MAX_AGE_S = {
    'tiles': TILE_CACHE_MAX_AGE_S,
    'raster': 90 * 24 * 3600, # Mosaics, local ones are touched on every use
    'map_previews': 30 * 24 * 3600,
    'uploads': 24 * 3600, # Per-request folders the server failed to remove
    'reambulations': TILE_CACHE_MAX_AGE_S, # Zips hold web layers (PAS, POF)
    'create_reambulation': 24 * 3600, # Work folders older versions left behind
}

def prune_caches():
    """Expire old cache files, run nightly by the server (create_map.py --prune): walking the tile cache is slow on a HDD."""
    for folder, max_age_s in CACHE_MAX_AGE_S.items():
        prune_old_files(get_cache_dir(folder), max_age_s)
    expire_maps(get_cache_dir('maps'), MAP_MAX_AGE_S)
    logger.info('Pruned old cache files.')

MAP_MAX_AGE_S = 183 * 24 * 3600 # ~6 months

def expire_maps(maps_dir: str, max_age_s: float):
    """Delete the PDFs of maps older than max_age_s. conf.json, the thumbnail and inputs/ stay, so the map page
    still shows what the map was and can regenerate it. Folders of failed runs (no conf.json) are removed."""
    now = time.time()
    for map_id in os.listdir(maps_dir):
        d = os.path.join(maps_dir, map_id)
        with contextlib.suppress(FileNotFoundError, NotADirectoryError):
            pdf = os.path.join(d, 'map.pdf')
            if not os.path.exists(os.path.join(d, 'conf.json')):
                if now - os.path.getmtime(d) > 24 * 3600: # Older than any run in progress
                    shutil.rmtree(d, ignore_errors=True)
            elif os.path.exists(pdf) and now - os.path.getmtime(pdf) > max_age_s:
                for name in ('map.pdf', 'cp_report.pdf'):
                    try:
                        os.remove(os.path.join(d, name))
                    except FileNotFoundError:
                        pass
                    except PermissionError as e: # One badly owned folder must not stop the rest
                        logger.error(f'Could not expire a map file. - ({e})')

def get_raster_map_gurs(url: str, raster_type: dto.RasterType, bounds: tuple[float], target_px: int, pt: ProgressTracker = NoProgress):
    """
    Gets the raster map from the GURS WMTS, which is already in EPSG:3794.

    Parameters
    ----------
    url : str
        The WMTS endpoint.
    bounds : tuple (west, south, east, north)
        The bounds of the area. EPSG:3794
    """
    pt.step(0)
    layer = GURS_LAYERS[raster_type]
    west, south, east, north = bounds
    x0, y0 = GURS_TOP_LEFT

    # Coarsest level that still gives target_px across the area (an A4 map at 317.5 DPI is ~3700 px wide), and at most
    # 2 × target_px² pixels in all, so a long narrow area does not fetch thousands of tiles
    wanted_res = max(east - west, math.sqrt((east - west) * (north - south) / 2)) / target_px
    fine_enough = [l for l, res in GURS_LEVEL_RES.items() if res <= wanted_res]
    level = min(fine_enough) if fine_enough else max(GURS_LEVEL_RES)
    res = GURS_LEVEL_RES[level]
    tile_m = res * GURS_TILE_PX

    col0, col1 = int((west - x0) // tile_m), int((east - x0) // tile_m)
    row0, row1 = int((y0 - north) // tile_m), int((y0 - south) // tile_m)
    tiles = [(row, col) for row in range(row0, row1 + 1) for col in range(col0, col1 + 1)]
    if len(tiles) > GURS_MAX_TILES:
        raise ProgressError('Izbrano območje je preveliko')
    logger.info(f'Getting {len(tiles)} GURS tiles. - ({layer}, level {level}, {res} m/px)')

    cache_dir = get_cache_dir(os.path.join('tiles', layer.replace(':', '_'), str(level)))
    session = requests.Session()
    session.headers['User-Agent'] = GURS_USER_AGENT
    # The server sometimes drops connections; retry those and 5xx answers
    retry = urllib3.util.Retry(total=4, backoff_factor=0.5, status_forcelist=[500, 502, 503, 504])
    session.mount('https://', requests.adapters.HTTPAdapter(max_retries=retry, pool_maxsize=8))

    def fetch(tile):
        row, col = tile
        fn = os.path.join(cache_dir, f'{row}_{col}.jpg')
        if not (os.path.exists(fn) and USE_CACHE):
            response = session.get(url, timeout=60, params={
                'SERVICE': 'WMTS', 'REQUEST': 'GetTile', 'VERSION': '1.0.0',
                'LAYER': layer, 'STYLE': '', 'FORMAT': 'image/jpeg',
                'TILEMATRIXSET': GURS_MATRIX_SET, 'TILEMATRIX': f'{GURS_MATRIX_SET}:{level}',
                'TILEROW': row, 'TILECOL': col,
            })
            if response.status_code == 400: # Tile outside the GURS grid, left white
                return None
            response.raise_for_status()
            if not response.headers.get('Content-Type', '').startswith('image/'):
                raise ProgressError('Strežnik GURS ni vrnil slike')
            write_atomic(fn, lambda f: f.write(response.content))
        return Image.open(fn).convert('RGB')

    mosaic = Image.new('RGB', ((col1 - col0 + 1) * GURS_TILE_PX, (row1 - row0 + 1) * GURS_TILE_PX), 'white')
    try:
        with ThreadPoolExecutor(8) as ex:
            for i, ((row, col), img) in enumerate(zip(tiles, ex.map(fetch, tiles))):
                if img:
                    mosaic.paste(img, ((col - col0) * GURS_TILE_PX, (row - row0) * GURS_TILE_PX))
                pt.step(0.9 * (i + 1) / len(tiles))
    except requests.RequestException as e:
        logger.error(f'GURS tile request failed. - ({e})')
        raise ProgressError('Napaka pri pridobivanju podatkov iz strežnika GURS') from e

    # Resampled onto exactly the bounds
    left = (west - (x0 + col0 * tile_m)) / res
    top = ((y0 - row0 * tile_m) - north) / res
    box = (left, top, left + (east - west) / res, top + (north - south) / res)
    mosaic = mosaic.resize((round((east - west) / res), round((north - south) / res)), Image.Resampling.LANCZOS, box=box)
    pt.step(1)
    return rasterio.plot.reshape_as_raster(np.asarray(mosaic))

RASTER_CACHE_MAX_BYTES = 20 * 1024**3

def save_mosaic(fn: str, mosaic: np.ndarray):
    """Caches a mosaic, then drops the least recently used ones over RASTER_CACHE_MAX_BYTES: every new area adds one."""
    write_atomic(fn, lambda f: np.save(f, mosaic))
    files = []
    for e in os.scandir(os.path.dirname(fn)):
        with contextlib.suppress(FileNotFoundError): # Another map process may be trimming at the same time
            if e.name.endswith('.npy'):
                st = e.stat()
                files.append((st.st_mtime, st.st_size, e.path))
    total = sum(size for _, size, _ in files)
    for _, size, path in sorted(files):
        if total <= RASTER_CACHE_MAX_BYTES:
            break
        with contextlib.suppress(FileNotFoundError):
            os.remove(path)
        total -= size

def get_raster_map(raster_type: dto.RasterType, raster_folder: str, zoom_adjust: int, bounds: tuple[float], pt: ProgressTracker = NoProgress, gurs_target_px: int = 3600):
    """
    Merges all the raster files in the folder that intersect with the given bounds.

    Parameters
    ----------
    raster_folder : str
        The folder containing the raster files.
    bounds : tuple (west, south, east, north)
        The bounds of the area to be merged. EPSG:3794
    """

    # PAS and POF are put together from their cached tiles every time, a mosaic per area would only fill the disk
    if raster_type in GURS_LAYERS:
        return get_raster_map_gurs(raster_folder, raster_type, bounds, gurs_target_px, pt)

    pt.step(0)
    # 'warp' changes when the same tiles give a different mosaic, so the cached ones are not used
    cache_key = {'raster_folder': os.path.abspath(raster_folder), 'bounds': bounds, 'zoom_adjust': zoom_adjust, 'warp': 3}
    bounds_hash = get_cache_index(cache_key)
    raster_cache_fn = os.path.join(get_cache_dir('raster'), f'{bounds_hash}.npy')

    # Tiles from web servers (and mosaics made from them) are kept for a week
    is_web = raster_folder.startswith('https://')
    expired = is_web and os.path.exists(raster_cache_fn) and \
        time.time() - os.path.getmtime(raster_cache_fn) > TILE_CACHE_MAX_AGE_S
    if os.path.exists(raster_cache_fn) and USE_CACHE and not expired:
        pt.step(0.9)
        mosaic = np.load(raster_cache_fn)
        if not is_web:
            os.utime(raster_cache_fn) # Local mosaics expire when unused, web ones a week after download
        logger.info(f'Using cached raster mosaic. - ({bounds_hash} - {mosaic.shape})')
        pt.step(1)
        return mosaic

    if raster_folder.startswith('https://'):
        max_zoom = {
            'osm': 19,
            'otm': 15,
        }.get(raster_type, 19)

        mosaic = get_raster_map_tiles(raster_folder, zoom_adjust, max_zoom, bounds, pt.sub(0.1, 0.9))
        save_mosaic(raster_cache_fn, mosaic)
        pt.step(1)
        logger.info(f'Created raster mosaic. - ({bounds_hash} - {mosaic.shape})')
        return mosaic
    
    pt.step(0)
    crs_from = pyproj.CRS.from_epsg(3794)

    if raster_type == dto.RasterType.DTK25 or \
       raster_type == dto.RasterType.DTK10 or \
       raster_type == dto.RasterType.DTK5:
        crs_to = pyproj.CRS.from_epsg(3912)
        max_files = 6
    elif raster_type == dto.RasterType.DTK50:
        crs_to = pyproj.CRS.from_epsg(3794)
        max_files = 4
    else:
        raise ProgressError('Neveljaven tip osnove za karto')
    
    transformer = pyproj.Transformer.from_crs(crs_from, crs_to)
    corners = [transformer.transform(x, y) for x in (bounds[0], bounds[2]) for y in (bounds[1], bounds[3])]
    west, south = min(c[0] for c in corners), min(c[1] for c in corners)
    east, north = max(c[0] for c in corners), max(c[1] for c in corners)

    raster_bounds = get_raster_map_bounds(raster_folder, pt.sub(0.01, 0.1))
    selected_files = []
    bbox = shapely.geometry.box(west, south, east, north)
    for filename, file_bounds in raster_bounds.items():
        file_bbox = shapely.geometry.box(*file_bounds)
        if bbox.intersects(file_bbox):
            selected_files.append(os.path.join(raster_folder, filename))

    if len(selected_files) == 0:
        raise ProgressError('Izbrano območje ne vsebuje nobenih podatkov za ta rasterski sloj')
    
    if len(selected_files) > max_files:
        raise ProgressError('Izbrano območje je preveliko')

    with contextlib.ExitStack() as stack:
        srcs = [stack.enter_context(rasterio.open(fp)) for fp in selected_files]
        # Most tiles carry no CRS of their own
        mosaic = warp_to_bounds([(rasterio.band(src, [1, 2, 3]), src.transform, crs_to) for src in srcs], bounds, srcs[0].res[0])
    pt.step(0.9)
    save_mosaic(raster_cache_fn, mosaic)
    pt.step(1)

    logger.info(f'Created raster mosaic. - ({bounds_hash} - {mosaic.shape})')
    return mosaic

def mix_pas(img: Image.Image, bounds: tuple[float], strength: int, pt: ProgressTracker = NoProgress) -> Image.Image:
    """
    Shades the image with the GURS lidar hillshade (PAS), multiplied in at strength %.

    Parameters
    ----------
    bounds : tuple (west, south, east, north)
        The bounds of the image. EPSG:3794
    """
    shade = get_raster_map(dto.RasterType.PAS, GURS_WMTS_URL, 0, bounds, pt)
    shade = Image.fromarray(rasterio.plot.reshape_as_image(shade), 'RGB').convert('L')
    shade = shade.resize(img.size, Image.Resampling.LANCZOS)
    a = strength / 100
    shade = shade.point(lambda v: round(255 - a * (255 - v)))
    return ImageChops.multiply(img.convert('RGB'), Image.merge('RGB', [shade] * 3))

def bounds_in_name(stem: str) -> Optional[list[float]]:
    """Bounds from a layer name "name-W_S_E_N", or None for a name that just has underscores."""
    parts = stem.split('-')[-1].split('_')
    if len(parts) != 4:
        return None
    try:
        return [float(p.strip()) for p in parts]
    except ValueError:
        return None

def get_transform_for_image(filename: str, world_file: Optional[str], width: int, height: int) -> rasterio.transform.Affine:
    layer_name = os.path.splitext(os.path.basename(filename)[32 + 1:])[0]

    name_bounds = bounds_in_name(os.path.splitext(filename)[0])
    if name_bounds is not None:
        return rasterio.transform.from_bounds(*name_bounds, width, height)
    elif world_file is not None:
        try:
            with open(world_file, 'r') as f:
                parameters = []
                for _ in range(6):
                    p = f.readline()
                    if p == '':
                        break
                    parameters.append(float(p.strip()))

                if len(parameters) != 6:
                    raise ProgressError(f'Neveljavna oblika stranske datoteke za sloj "{layer_name}"')
                
                A, D, B, E, C, F = parameters
                # World file C, F is the top-left pixel center, rasterio expects its corner
                return rasterio.transform.Affine(A, B, C, D, E, F) * rasterio.transform.Affine.translation(-0.5, -0.5)
        except ProgressError:
            raise
        except Exception as e:
            raise ProgressError(f'Napaka pri branju stranske datotek za sloj "{layer_name}"') from e
    else:
        raise ProgressError(f'Sloj "{layer_name}" brez podanih mej')

WEBP_MAX_PX = 16383
LAYER_IMAGE_EXTS = ('.png', '.webp')

def keep_layer(keep_dir: str, png_file: str, layer_name: str, img: Image.Image, transform: rasterio.transform.Affine) -> list[str]:
    """Saves a layer for regenerating the map: whole, in its own georeference with a world file, shrunk to the map's
    raster resolution, as lossless WebP (2.5-4x smaller than PNG). So it still lands right if the map's bounds or
    layout ever change."""
    if max(img.size) > WEBP_MAX_PX: # WebP's size limit, only very long layers far beyond the map hit it
        w, h = img.size
        img = img.resize((max(1, w * WEBP_MAX_PX // max(w, h)), max(1, h * WEBP_MAX_PX // max(w, h))), Image.Resampling.LANCZOS)
        transform = transform * rasterio.transform.Affine.scale(w / img.width, h / img.height)
    stem = os.path.splitext(layer_name)[0]
    if bounds_in_name(stem) is not None:
        stem = stem.rsplit('-', 1)[0] # Bounds in the name would override the world file
    base = f'{os.path.basename(png_file)[:32]}-{stem}'
    img.convert('RGBA').save(os.path.join(keep_dir, base + '.webp'), lossless=True) # Un-premultiplied alpha
    t = transform * rasterio.transform.Affine.translation(0.5, 0.5) # World file C, F is the top-left pixel center
    with open(os.path.join(keep_dir, base + '.pgw'), 'w') as f:
        f.writelines(f'{v}\n' for v in (t.a, t.d, t.b, t.e, t.c, t.f))
    return [base + '.webp', base + '.pgw']

def reambulate_raster(raster: Image.Image, bounds: tuple[float], layer_files: list[str], keep_dir: Optional[str] = None, pt: ProgressTracker = NoProgress):
    """Overlays the layers on the raster. With keep_dir, each layer is also saved there for regenerating the map
    (see keep_layer); returns the saved file names."""
    pt.step(0)
    raster = raster.convert('RGBA')

    # Strip ">MD5[32]-<Filename" from the filename
    layer_files = [(l, os.path.basename(l)[32 + 1:]) for l in layer_files]
    layer_files = sorted(layer_files, key=lambda x: x[1])

    layers = [] # List of tuples (png_file, world_file or None)

    # Group the files by base name (without extension) to extract the PNG and world file
    for base_name, group in itertools.groupby(layer_files, key=lambda x: os.path.splitext(x[1])[0]):
        group = list(group)
        png_file = [l for l, n in group if n.lower().endswith(LAYER_IMAGE_EXTS)] # .webp: layers kept with a map
        if len(png_file) == 0:
            raise ProgressError(f'Sloju {base_name} manjka rasterska datoteka')
        elif len(png_file) > 1:
            raise ProgressError(f'Več datotek sloja {base_name}')
        world_file = [l for l, n in group if n.endswith('.pgw')]
        if len(world_file) == 0:
            world_file = [None]
        elif len(world_file) > 1:
            raise ProgressError(f'Več stranskih datotek za sloj {base_name}')
        
        layers.append((png_file[0], world_file[0]))


    base_transform = rasterio.transform.from_bounds(*bounds, *raster.size)
    logger.info(f'Overlaying {len(layers)} layers. - ({bounds})')
    kept = []
    if keep_dir is not None:
        os.makedirs(keep_dir, exist_ok=True)

    for png_file, world_file in pt.over_range(0.1, 1, layers):
        # Premultiplied alpha so transparent pixels don't bleed dark fringes when resampling
        layer_name = os.path.basename(png_file)[32 + 1:]
        try:
            oimg = Image.open(png_file, formats=UPLOAD_IMAGE_FORMATS).convert('RGBa')
        except (Image.UnidentifiedImageError, Image.DecompressionBombError) as e:
            raise ProgressError(f'Sloj "{layer_name}" ni v podprtem formatu ali je prevelik') from e
        otransform = get_transform_for_image(png_file, world_file, *oimg.size)
        # Base pixel -> overlay pixel, covers scale, rotation and skew
        m = ~otransform * base_transform

        # The affine warp only samples bicubic, so shrink with LANCZOS first to avoid aliasing thin lines
        scale = math.sqrt(abs(m.determinant))
        if scale > 1:
            w, h = oimg.size
            oimg = oimg.resize((max(1, round(w / scale)), max(1, round(h / scale))), resample=Image.Resampling.LANCZOS)
            m = rasterio.transform.Affine.scale(oimg.width / w, oimg.height / h) * m
            otransform = otransform * rasterio.transform.Affine.scale(w / oimg.width, h / oimg.height)

        if keep_dir is not None:
            kept += keep_layer(keep_dir, png_file, layer_name, oimg, otransform)

        oimg = oimg.transform(raster.size, Image.Transform.AFFINE, m[:6], resample=Image.Resampling.BICUBIC)
        raster.alpha_composite(oimg.convert('RGBA'))

    return raster.convert('RGB'), kept
