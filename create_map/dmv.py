import json
import os
from common import logger, USE_CACHE, get_cache_dir, get_cache_index, write_atomic

class DMV:
    xyz_e0 = 364629 # Easting of the origin point in the DMV system
    xyz_n0 = 25485 # Northing of the origin point in the DMV system
    tile_e = 2250 # Size of the (minor) tile in the DMV system
    tile_n = 3000 # Size of the (minor) tile in the DMV system
    tiles_e = 10 # Number of minor tiles a major tile has in the easting direction
    tiles_n = 5 # Number of minor tiles a major tile has in the northing direction
    step_size = 12.5 # Resolution of the grid
    tile_max_e = int(tile_e / step_size) # Number of steps in the major tile
    tile_max_n = int(tile_n / step_size) # Number of steps in the minor tile

    # Caching
    loaded_bounds = None # Loaded bounds for the DMV tiles [folder, bounds]
    loaded_file = None # Loaded DMV125 file [bounds, readlines]

def dmv_tile_bounds(filename):
    with open(filename, 'r') as f:
        lines = f.readlines()
        first_line = lines[0].strip()
        last_line = lines[-1].strip()
        parts = first_line.split(' ')
        e_min = float(parts[0])
        n_min = float(parts[1])
        parts = last_line.split(' ')
        e_max = float(parts[0])
        n_max = float(parts[1])
        return e_min, n_min, e_max, n_max

def dmv_get_bounds(dmv125_folder):
    if DMV.loaded_bounds is not None:
        if DMV.loaded_bounds[0] == dmv125_folder:
            return DMV.loaded_bounds[1]

    cache_index = get_cache_index({'dmv125_folder': dmv125_folder})
    cache_file = os.path.join(get_cache_dir('tile_bounds'), f'{cache_index}-bounds-cache.json')
    if os.path.exists(cache_file) and USE_CACHE:
        with open(cache_file, 'r') as f:
            return json.load(f)

    logger.info('Calculating DMV tile bounds.')
    bounds = {}
    xyz_tiles = [fn for fn in os.listdir(dmv125_folder) if fn.endswith('.XYZ')]
    for fn in xyz_tiles:
        bounds[fn] = dmv_tile_bounds(os.path.join(dmv125_folder, fn))

    # Save the bounds to the cache
    if USE_CACHE:
        write_atomic(cache_file, lambda f: f.write(json.dumps(bounds).encode()))

    DMV.loaded_bounds = (dmv125_folder, bounds)

    logger.info('DMV tile bounds calculated.')
    return bounds

def dmv_coord_to_tile(e, n):
    """
    Convert easting and northing coordinates to DMV tile coordinates.
    This can be wrong on the edges of the tiles (+-5m).
    """
    e -= DMV.xyz_e0
    n -= DMV.xyz_n0
    global_e = int(e / DMV.tile_e)
    global_n = int(n / DMV.tile_n)
    major_e, minor_e = divmod(global_e, DMV.tiles_e)
    major_n, minor_n = divmod(global_n, DMV.tiles_n)
    major_e = chr(ord("A") + major_e)
    major_n = major_n + 19
    tile_i = (DMV.tiles_n -1 - minor_n) * DMV.tiles_e + minor_e + 1
    return major_e, major_n, tile_i

def dmv_tile_to_fn(major_e, major_n, tile_i):
    return f'VT{major_e}{major_n:02d}{tile_i:02d}.XYZ'

def dmv_is_inside_tile(e, n, tile_bounds):
    """
    Check if the easting and northing coordinates are inside the tile bounds.
    """
    return tile_bounds[0] <= e <= tile_bounds[2] and tile_bounds[1] <= n <= tile_bounds[3]


def dmv_coord_to_tile_checked(e, n, dmv125_folder):
    """
    Convert easting and northing coordinates to DMV tile coordinates.
    This checks if the tile exists in the dmv125 folder and makes sure .
    """
    major_e, major_n, tile_i = dmv_coord_to_tile(e, n)
    bounds = dmv_get_bounds(dmv125_folder)
    tile_fn = dmv_tile_to_fn(major_e, major_n, tile_i)
    if tile_fn in bounds:
        tile_bounds = bounds[tile_fn]
        if dmv_is_inside_tile(e, n, tile_bounds):
            return tile_fn, tile_bounds

    # Tile does not exist or we have experienced an edge case (see dmv_coord_to_tile)
    # We need to check all tiles in the folder to find the one that contains the point
    for fn, tile_bounds in bounds.items():
        if dmv_is_inside_tile(e, n, tile_bounds):
            major_e = fn[2]
            major_n = int(fn[3:5])
            tile_i = int(fn[5:7])
            return fn, tile_bounds
        
    return None, None

def dmv_get_height(tile_lines, bounds, e, n):
    """
    Get the height from the DMV125 file.
    """
    min_e, min_n = bounds[0], bounds[1]
    e -= min_e
    n -= min_n
    e_idx = round(e / DMV.step_size)
    n_idx = round(n / DMV.step_size)
    e_idx = int(max(min(e_idx, DMV.tile_max_e), 0))
    n_idx = int(max(min(n_idx, DMV.tile_max_n), 0))
    line_idx = n_idx * (DMV.tile_max_e + 1) + e_idx
    line = tile_lines[line_idx].strip()
    parts = line.split(' ')
    e_actual = float(parts[0])
    n_actual = float(parts[1])
    h = float(parts[-1])
    if abs(e + min_e - e_actual) > 7 or abs(n + min_n - n_actual) > 7:
        raise ValueError(f"Coordinates {e}, {n} are not inside the tile bounds {bounds}.")
    return h
    
def get_world_height(dmv125_folder, e, n):
    """
    Get the world height from the DMV125 file.
    """
    if DMV.loaded_file is not None:
        if dmv_is_inside_tile(e, n, DMV.loaded_file[0]):
            return dmv_get_height(DMV.loaded_file[1], DMV.loaded_file[0], e, n)
        
    tile_fn, tile_bounds = dmv_coord_to_tile_checked(e, n, dmv125_folder)
    if tile_fn is None:
        return 0
    
    with open(os.path.join(dmv125_folder, tile_fn), 'r') as f:
        lines = f.readlines()
        DMV.loaded_file = (tile_bounds, lines)

        return dmv_get_height(lines, tile_bounds, e, n)
