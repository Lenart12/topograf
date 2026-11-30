import numpy as np
import rasterio.transform
import dto
from create_map import draw_grid, get_grid_and_map, grid_label, grid_lines, labelled_lines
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

# The mosaic lands on the exact bounds: a 1 px line at x 50..51 on bounds starting at x 10.5 splits over columns 39, 40
src = np.full((3, 100, 100), 255, np.uint8)
src[:, :, 50] = 0
mosaic = warp_to_bounds([(src, rasterio.transform.from_origin(0, 100, 1, 1), 'EPSG:3794')], (10.5, 10, 60.5, 90), 1)
dark = 255 - mosaic[0, 40].astype(int)
assert dark[39] > 50 and abs(dark[39] - dark[40]) < 10 and dark[38] < 50 and dark[41] < 50, dark[37:43]
print('ok')
