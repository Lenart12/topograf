import itertools
import json
import math
import os
from typing import Optional
import contextily
import numpy as np
import pyproj
import rasterio
import rasterio.enums
import rasterio.merge
import rasterio.plot
import rasterio.transform
import requests
import shapely
import xyzservices
from PIL import Image
import dto
from common import logger, USE_CACHE, get_cache_dir, get_cache_index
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

    with open(bounds_cache_fn, 'w') as f:
        json.dump(bounds, f)

    pt.step(1)
    logger.info(f'Discovered raster bounds. - ({folder_hash})')
    return bounds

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
        mosaic_web, extent_web = contextily.bounds2img(*bounds_3857, source=source, zoom_adjust=zoom_adjust)
        # Warp the tiles to EPSG:3794
        pt.step(0.6)
        mosaic_d96, extent_d96 = contextily.warp_tiles(mosaic_web, extent_web, 'EPSG:3794', rasterio.enums.Resampling.lanczos)
        pt.step(0.7)

        # Crop the tiles to the bounds
        bands = mosaic_d96.shape[2]
        # Remove the alpha channel if it exists
        if bands == 4:
            mosaic_d96 = mosaic_d96[:,:,:3]
            bands = 3

        transform = rasterio.transform.from_bounds(
            extent_d96[0], extent_d96[2],
            extent_d96[1], extent_d96[3],
            mosaic_d96.shape[1], mosaic_d96.shape[0]
        )
        with rasterio.io.MemoryFile() as memfile:
            with memfile.open(
                driver='GTiff',
                width=mosaic_d96.shape[1],
                height=mosaic_d96.shape[0],
                count=bands,
                dtype=mosaic_d96.dtype,
                crs='EPSG:3794',
                transform=transform
            ) as dst:
                pt.step(0.8)
                dst.write(rasterio.plot.reshape_as_raster(mosaic_d96))
            with memfile.open() as src:
                pt.step(0.9)
                mosaic = rasterio.merge.merge([src], bounds)[0]
                pt.step(1)
                return mosaic
    except requests.HTTPError as e:
        if '404' in str(e):
            raise ProgressError(f'Rasterski strežnik ne more pokriti željenega območja') from e
        
        raise ProgressError(f'Napaka pri pridobivanju podatkov iz strežnika: {e}') from e
    except Exception as e:
        raise ProgressError(f'Napaka pri pridobivanju podatkov iz strežnika') from e

def get_raster_map(raster_type: dto.RasterType, raster_folder: str, zoom_adjust: int, bounds: tuple[float], pt: ProgressTracker = NoProgress):
    """
    Merges all the raster files in the folder that intersect with the given bounds.

    Parameters
    ----------
    raster_folder : str
        The folder containing the raster files.
    bounds : tuple (west, south, east, north)
        The bounds of the area to be merged. EPSG:3794
    """

    pt.step(0)
    bounds_hash = get_cache_index({'raster_folder': os.path.abspath(raster_folder), 'bounds': bounds, 'zoom_adjust': zoom_adjust})
    raster_cache_fn = os.path.join(get_cache_dir('raster'), f'{bounds_hash}.npy')

    if os.path.exists(raster_cache_fn) and USE_CACHE:
        pt.step(0.9)
        mosaic = np.load(raster_cache_fn)
        logger.info(f'Using cached raster mosaic. - ({bounds_hash} - {mosaic.shape})')
        pt.step(1)
        return mosaic

    if raster_folder.startswith('https://'):
        max_zoom = {
            'osm': 19,
            'otm': 15,
        }.get(raster_type, 19)

        mosaic = get_raster_map_tiles(raster_folder, zoom_adjust, max_zoom, bounds, pt.sub(0.1, 0.9))
        np.save(raster_cache_fn, mosaic)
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
    west, south = transformer.transform(bounds[0], bounds[1])
    east, north = transformer.transform(bounds[2], bounds[3])
    bounds = (west, south, east, north)

    raster_bounds = get_raster_map_bounds(raster_folder, pt.sub(0.01, 0.1))
    selected_files = []
    bbox = shapely.geometry.box(*bounds)
    for filename, file_bounds in raster_bounds.items():
        file_bbox = shapely.geometry.box(*file_bounds)
        if bbox.intersects(file_bbox):
            selected_files.append(os.path.join(raster_folder, filename))

    if len(selected_files) == 0:
        raise ProgressError('Izbrano območje ne vsebuje nobenih podatkov za ta rasterski sloj')
    
    if len(selected_files) > max_files:
        raise ProgressError('Izbrano območje je preveliko')

    src_files_to_mosaic = []
    for fp in pt.over_range(0.2, 0.8, selected_files):
        src = rasterio.open(fp)
        src_files_to_mosaic.append(src)
    
    mosaic, _ = rasterio.merge.merge(src_files_to_mosaic, bounds=bounds, nodata=255)
    pt.step(0.9)
    np.save(raster_cache_fn, mosaic)
    pt.step(1)

    logger.info(f'Created raster mosaic. - ({bounds_hash} - {mosaic.shape})')
    return mosaic

def get_transform_for_image(filename: str, world_file: Optional[str], width: int, height: int) -> rasterio.transform.Affine:
    layer_name = os.path.basename(filename)[32 + 1:].removesuffix('.png')

    filename = filename.removesuffix('.png')
    bounds = filename.split('-')[-1]
    bound_parts = bounds.split('_')
    if len(bound_parts) == 4:
        try:
            west = float(bound_parts[0].strip())
            south = float(bound_parts[1].strip())
            east = float(bound_parts[2].strip())
            north = float(bound_parts[3].strip())
        except ValueError:
            raise ProgressError(f'Neveljavne meje sloja "{layer_name}"')

        return rasterio.transform.from_bounds(west, south, east, north, width, height)
    elif world_file is not None:
        try:
            with open(world_file, 'r') as f:
                paramters = []
                for _ in range(6):
                    p = f.readline()
                    if p == '':
                        break
                    paramters.append(float(p.strip()))

                if len(paramters) != 6:
                    raise ProgressError(f'Neveljavna oblika stranske datoteke za sloj "{layer_name}"')
                
                A, D, B, E, C, F = paramters
                # World file C, F is the top-left pixel center, rasterio expects its corner
                return rasterio.transform.Affine(A, B, C, D, E, F) * rasterio.transform.Affine.translation(-0.5, -0.5)
        except ProgressError as e:
            raise e           
        except Exception as e:
            raise ProgressError(f'Napaka pri branju stranske datotek za sloj "{layer_name}"') from e
    else:
        raise ProgressError(f'Sloj "{layer_name}" brez podanih mej')

def reambulate_raster(raster: Image.Image, bounds: tuple[float], layer_files: list[str], pt: ProgressTracker = NoProgress):
    pt.step(0)
    raster = raster.convert('RGBA')

    # Strip ">MD5[32]-<Filename" from the filename
    layer_files = [(l, os.path.basename(l)[32 + 1:]) for l in layer_files]
    layer_files = sorted(layer_files, key=lambda x: x[1])

    layers = [] # List of tuples (png_file, world_file or None)

    # Group the files by base name (without extension) to extract the PNG and world file
    for base_name, group in itertools.groupby(layer_files, key=lambda x: os.path.splitext(x[1])[0]):
        group = list(group)
        png_file = [l for l, n in group if n.endswith('.png')]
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

    for png_file, world_file in pt.over_range(0.1, 1, layers):
        # Premultiplied alpha so transparent pixels don't bleed dark fringes when resampling
        oimg = Image.open(png_file).convert('RGBa')
        otransform = get_transform_for_image(png_file, world_file, *oimg.size)
        # Base pixel -> overlay pixel, covers scale, rotation and skew
        m = ~otransform * base_transform

        # The affine warp only samples bicubic, so shrink with LANCZOS first to avoid aliasing thin lines
        scale = math.sqrt(abs(m.determinant))
        if scale > 1:
            w, h = oimg.size
            oimg = oimg.resize((max(1, round(w / scale)), max(1, round(h / scale))), resample=Image.Resampling.LANCZOS)
            m = rasterio.transform.Affine.scale(oimg.width / w, oimg.height / h) * m

        oimg = oimg.transform(raster.size, Image.Transform.AFFINE, m[:6], resample=Image.Resampling.BICUBIC)
        raster.alpha_composite(oimg.convert('RGBA'))

    return raster.convert('RGB')
