import io
import math
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import pyproj
import rasterio.plot
import shapely
from PIL import Image, ImageChops, ImageDraw, ImageFont
import dto
from common import logger, TARGET_DPI, PDF_AUTHOR, CP_REPORT_PAGE_SIZE_M, CP_REPORT_PAGE_MARGIN_M, CP_REPORT_GRID_SIZE, CP_REPORT_PREVIEW_SIZE_RADIUS_M, deg_to_deg_min_sec, write_atomic
from dmv import get_world_height
from progress import ProgressTracker, NoProgress, ProgressError
from raster import get_raster_map

def cp_name(i, cp: dto.ControlPointOptions, cp_count):
  if cp.name:
      return cp.name
  if i == 0:
      return 'START'
  if cp.kind == dto.ControlPointKind.FINISH or (i == cp_count - 1 and cp.connect_next == False):
      return 'FINISH'
          
  return f'KT{i}'

OVERPRINT_SHOW_THROUGH = 0.2 # Share of the multiply overprint, the rest is the plain purple

def draw_control_points(map_img, map_to_world_tr, frame_bounds, control_point_settings: dto.ControlPointsConfig, pt: ProgressTracker = NoProgress):
    cp_size_real = control_point_settings.cp_size
    control_points = control_point_settings.cps

    if len(control_points) == 0:
        logger.info('No control points to draw.')
        return

    logger.info(f'Drawing control points. ({len(control_points)} points)')

    # 2x supersampling smooths the symbols but costs 4x memory, so only up to about A3
    map_supersample = 2 if map_img.size[0] * map_img.size[1] <= 20_000_000 else 1
    cp_img = Image.new('RGBA', [int(p * map_supersample) for p in map_img.size], (0, 0, 0, 0))
    cp_draw = ImageDraw.Draw(cp_img)
    # Names at 1x, text is antialiased already
    name_img = Image.new('RGBA', map_img.size, (0, 0, 0, 0))
    name_draw = ImageDraw.Draw(name_img)

    font_px = 70 # 4 mm digit height in Arial (IOF)
    if control_point_settings.cp_font == dto.ControlPointFont.SERIF:
      font_file = 'times.ttf'
    elif control_point_settings.cp_font == dto.ControlPointFont.SANS:
      font_file = 'arial.ttf'
    else:
      raise ProgressError('Neveljavna pisava kontrolne točke')
    cp_font = ImageFont.truetype(font_file, font_px * map_supersample) # For label placement, in supersampled px
    name_font = ImageFont.truetype(font_file, font_px)

    m_to_px = lambda m: m * TARGET_DPI / 0.0254 * map_supersample

    # ISOM 2017-2 course symbols, sizes to the centre of the line: 0.35 mm lines, 5 mm control circle,
    # 6 mm start triangle side and 4 / 6 mm finish circles, scaled with the chosen control circle radius
    cp_lines_width_px = round(m_to_px(0.00035))
    cp_r_px = m_to_px(cp_size_real) # Control circle radius to the centre of the line
    cp_size_px = cp_r_px + cp_lines_width_px / 2 # Outer edge of the control circle
    TRIANGLE_R = 6.0 / math.sqrt(3) / 2.5 # Start triangle circumradius relative to the control circle radius
    FINISH_INNER, FINISH_OUTER = 4.0 / 5.0, 6.0 / 5.0
    cp_dot_size_px = m_to_px(0.0003) # 0.3mm size 
    cp_line_start_offset = m_to_px(control_point_settings.cp_line_start_offset)

    cp_count = len(control_points)
    
    # Recalculate the names and positions of the control points
    for i, cp in enumerate(control_points):
        cp.name = cp_name(i, cp, cp_count)
        x, y = map_to_world_tr.colrow(cp.e, cp.n)
        x, y = x * map_supersample, y * map_supersample
        cp.x = x
        cp.y = y


    cp_index = {id(cp): i for i, cp in enumerate(control_points)}

    def next_cp(i):
        return control_points[(i + 1) % cp_count]
    
    def prev_cp(i):
        return control_points[(i - 1) % cp_count]
    
    triangle_kinds = (dto.ControlPointKind.TRIANGLE, dto.ControlPointKind.DIRECTED_TRIANGLE)

    def triangle_heading(cp):
        """Direction of the triangle tip, up unless directed to the next control point."""
        i = cp_index[id(cp)]
        nxt = next_cp(i)
        if cp.kind == dto.ControlPointKind.DIRECTED_TRIANGLE and cp_count > 1 and (i < cp_count - 1 or cp.connect_next) and (nxt.x, nxt.y) != (cp.x, cp.y):
            return math.atan2(nxt.y - cp.y, nxt.x - cp.x)
        return -math.pi / 2

    def cp_radius(cp, theta):
        if cp.kind in triangle_kinds:
            theta -= triangle_heading(cp) + math.pi / 2 # Formula is for a triangle pointing up
            return triangle_outer_r() / (2 * math.cos(math.acos(math.sin(3*(theta + math.pi)))/3)) # Distance to the outer edge of the triangle
        elif cp.kind == dto.ControlPointKind.DOT:
            return cp_dot_size_px * 2 # Add some margin to the dot
        elif cp.kind == dto.ControlPointKind.POINT:
            return 0
        elif cp.kind == dto.ControlPointKind.FINISH:
            return cp_r_px * FINISH_OUTER + cp_lines_width_px / 2
        return cp_size_px
    
    def triangle_outer_r():
        # PIL draws the outline inside the polygon, moving each edge out by half the line width moves the corners by a full one
        return cp_r_px * TRIANGLE_R + cp_lines_width_px

    def triangle_points(cp):
        heading = triangle_heading(cp)
        r = triangle_outer_r()
        return [(cp.x + r * math.cos(heading + k * 2 * math.pi / 3), cp.y + r * math.sin(heading + k * 2 * math.pi / 3)) for k in range(3)]

    def draw_triangle_cp(cp):
        cp_draw.polygon(triangle_points(cp), outline=cp.color, width=cp_lines_width_px)

    
    def draw_circle_cp(x, y, col, r=cp_r_px):
        r += cp_lines_width_px / 2 # PIL draws the outline inside the box
        cp_draw.ellipse(
            (x - r, y - r,
             x + r, y + r),
             outline=col, width=cp_lines_width_px)
        
    def is_connected(i):
        cp, nxt = control_points[i], next_cp(i)
        return cp_count > 1 and cp.connect_next and cp.kind != dto.ControlPointKind.SKIP and nxt.kind != dto.ControlPointKind.SKIP

    def line_segment(from_cp: dto.ControlPointOptions, to_cp: dto.ControlPointOptions):
        theta = math.atan2(to_cp.y - from_cp.y, to_cp.x - from_cp.x)
        theta_rev = theta - math.pi

        from_radius = cp_radius(from_cp, theta) + cp_line_start_offset
        to_radius = cp_radius(to_cp, theta_rev) + cp_line_start_offset
        cp_distance = math.sqrt((from_cp.x - to_cp.x) ** 2 + (from_cp.y - to_cp.y) ** 2)
        
        if from_radius + to_radius > cp_distance:
            # If the distance is too small, do not draw the line
            return None

        from_x = from_cp.x + from_radius * math.cos(theta)
        from_y = from_cp.y + from_radius * math.sin(theta)
        to_x = to_cp.x - to_radius * math.cos(theta)
        to_y = to_cp.y - to_radius * math.sin(theta)
        return from_x, from_y, to_x, to_y

    def cp_shape(cp):
        if cp.kind in triangle_kinds:
            return shapely.Polygon(triangle_points(cp)).buffer(cp_lines_width_px / 2)
        return shapely.Point(cp.x, cp.y).buffer(max(cp_radius(cp, 0), cp_dot_size_px))

    visible = [i for i, cp in enumerate(control_points) if cp.kind != dto.ControlPointKind.SKIP]
    segments = {i: line_segment(control_points[i], next_cp(i)) for i in visible if is_connected(i)}
    segments = {i: seg for i, seg in segments.items() if seg is not None}
    segment_shapes = [shapely.LineString([seg[:2], seg[2:]]).buffer(cp_lines_width_px / 2) for seg in segments.values()]
    symbol_shapes = [cp_shape(control_points[i]) for i in visible]
    frame = shapely.box(*[c * map_supersample for c in (*map_to_world_tr.colrow(frame_bounds[0], frame_bounds[3]), *map_to_world_tr.colrow(frame_bounds[2], frame_bounds[1]))])

    def preferred_direction(i):
        """Away from the lines connected to the control point, down when there are none."""
        cp = control_points[i]
        neighbours = [next_cp(i)] if is_connected(i) else []
        if is_connected((i - 1) % cp_count):
            neighbours.append(prev_cp(i))
        vx = vy = 0
        for n in neighbours:
            length = math.hypot(n.x - cp.x, n.y - cp.y)
            if length > 0:
                vx -= (n.x - cp.x) / length
                vy -= (n.y - cp.y) / length
        if math.hypot(vx, vy) < 1e-6:
            if len(neighbours) == 2:  # Straight line through the control point, go perpendicular
                n = neighbours[0]
                return math.atan2(n.x - cp.x, -(n.y - cp.y))
            return math.pi / 2
        return math.atan2(vy, vx)

    label_gap = 0.3 * cp_size_px
    label_pad = 0.1 * cp_font.size
    label_steps = 24

    def label_candidates(i):
        """Yields (penalty, text anchor point, label box) around the control point, starting in the preferred direction."""
        cp = control_points[i]
        l, t, r, b = cp_font.getbbox(cp.name, anchor='mm')
        w, h = r - l, b - t
        preferred = preferred_direction(i)
        for ring, extra in enumerate((0, 0.6 * cp_size_px, 1.5 * cp_size_px)):
            for k in range(label_steps):
                theta = preferred + 2 * math.pi * k / label_steps
                dx, dy = math.cos(theta), math.sin(theta)
                d = cp_radius(cp, theta) + label_gap + extra
                # Slide the box along its edge so its nearest side/corner touches the point at distance d
                sq = max(abs(dx), abs(dy))
                cx = cp.x + dx * d + dx / sq * w / 2
                cy = cp.y + dy * d + dy / sq * h / 2
                box = shapely.box(cx - w / 2 - label_pad, cy - h / 2 - label_pad, cx + w / 2 + label_pad, cy + h / 2 + label_pad)
                penalty = min(k, label_steps - k) / (label_steps / 2) + ring
                yield penalty, (cx - (l + r) / 2, cy - (t + b) / 2), box

    def place_label(i, other_labels):
        # Collisions dominate, direction and distance only break ties between free spots
        def cost(candidate):
            penalty, _, box = candidate
            return (100 * shapely.intersects(box, other_labels).sum()
                    + 50 * shapely.intersects(box, symbol_shapes).sum()
                    + 20 * shapely.intersects(box, segment_shapes).sum()
                    + (0 if frame.contains(box) else 1000)
                    + penalty)
        return min(label_candidates(i), key=cost)

    labels = {}
    for _ in range(3):
        for i in visible:
            labels[i] = place_label(i, [box for j, (_, _, box) in labels.items() if j != i])

    def draw_name(x, y, anchor, name, color):
        # Optional thin white outline keeps the name readable on dark map detail
        outline_px = round(m_to_px(0.00025) / map_supersample) if control_point_settings.cp_name_shadow else 0
        name_draw.text((x / map_supersample, y / map_supersample), name, fill=color, align='center', anchor=anchor, font=name_font, stroke_width=outline_px, stroke_fill='white')

    for i in pt.over_range(0, 0.5, visible):
        cp = control_points[i]
        x, y = cp.x, cp.y

        # middle dot, optional for symbols that have one
        if cp.kind == dto.ControlPointKind.DOT or (control_point_settings.cp_center_dot and cp.kind != dto.ControlPointKind.POINT):
          cp_draw.ellipse(
              (x - cp_dot_size_px, y - cp_dot_size_px, x + cp_dot_size_px, y + cp_dot_size_px),
              fill=cp.color)

        if i in segments:
            cp_draw.line(segments[i], fill=cp.color_line, width=cp_lines_width_px)

        if cp.kind in triangle_kinds:
            draw_triangle_cp(cp)
        elif cp.kind == dto.ControlPointKind.CIRCLE:
            draw_circle_cp(x, y, cp.color)
        elif cp.kind == dto.ControlPointKind.FINISH:
            draw_circle_cp(x, y, cp.color, cp_r_px * FINISH_INNER)
            draw_circle_cp(x, y, cp.color, cp_r_px * FINISH_OUTER)
        elif cp.kind in (dto.ControlPointKind.DOT, dto.ControlPointKind.POINT):
            pass
        else:
            logger.warning(f'Unknown control point kind: {cp.kind}')

    # Names on top of all lines and symbols
    for i in visible:
        _, (label_x, label_y), _ = labels[i]
        draw_name(label_x, label_y, 'mm', control_points[i].name, control_points[i].color)

    pt.step(0.75)

    def overprint(layer):
        """Mostly opaque, with OVERPRINT_SHOW_THROUGH of a multiply, so the darkest map detail still shows a little
        through the purple (ISOM overprints fully, but then busy maps change the colour of lines and names)."""
        over = map_img.copy()
        over.paste(layer, (0, 0), layer)
        multiplied = ImageChops.multiply(map_img, Image.alpha_composite(Image.new('RGBA', layer.size, 'white'), layer).convert('RGB'))
        map_img.paste(Image.blend(over, multiplied, OVERPRINT_SHOW_THROUGH))

    if map_supersample > 1:
        # Premultiplied while resampling, so transparent pixels don't darken the edges
        cp_img = cp_img.convert('RGBa').resize(map_img.size, Image.Resampling.LANCZOS).convert('RGBA')
    overprint(cp_img)
    del cp_img
    if control_point_settings.cp_name_shadow:
        # The white outline only works when the names cover the map
        map_img.paste(name_img, (0, 0), name_img)
    else:
        overprint(name_img)

    pt.step(1)

def create_control_point_report(control_point_settings: dto.ControlPointsConfig, raster_type, raster_folder, title, dmv125_folder, output_file, pt: ProgressTracker = NoProgress):
    cps = control_point_settings.cps
    cp_count = len(cps)
    pt.step(0)
    if cp_count == 0:
        logger.info('No control points to draw.')
        pt.step(1)
        return

    # Compute the grid size
    cp_grid_size_m = (
      CP_REPORT_PAGE_SIZE_M[0] - CP_REPORT_PAGE_MARGIN_M[0] - CP_REPORT_PAGE_MARGIN_M[2],
      CP_REPORT_PAGE_SIZE_M[1] - CP_REPORT_PAGE_MARGIN_M[1] - CP_REPORT_PAGE_MARGIN_M[3]
    )
    cp_report_page_size_px = (
        int(CP_REPORT_PAGE_SIZE_M[0] * TARGET_DPI / 0.0254),
        int(CP_REPORT_PAGE_SIZE_M[1] * TARGET_DPI / 0.0254)
    )
    cp_grid_cell_size_m = (
        cp_grid_size_m[0] / CP_REPORT_GRID_SIZE[0],
        cp_grid_size_m[1] / CP_REPORT_GRID_SIZE[1]
    )
    cp_grid_cell_size_px = (
        int(cp_grid_cell_size_m[0] * TARGET_DPI / 0.0254),
        int(cp_grid_cell_size_m[1] * TARGET_DPI / 0.0254)
    )
    cp_grid_cells_per_page = CP_REPORT_GRID_SIZE[0] * CP_REPORT_GRID_SIZE[1]
    cp_preview_size_px = (
        min(cp_grid_cell_size_px) - 10,
        min(cp_grid_cell_size_px) - 10
    )

    def cp_index_to_page(i):
        return i // cp_grid_cells_per_page

    def cp_index_to_pos(i):
        i = i % cp_grid_cells_per_page
        return (
            (CP_REPORT_PAGE_MARGIN_M[0] + (i % CP_REPORT_GRID_SIZE[0]) * cp_grid_cell_size_m[0]) * TARGET_DPI / 0.0254,
            (CP_REPORT_PAGE_MARGIN_M[1] + (i // CP_REPORT_GRID_SIZE[0]) * cp_grid_cell_size_m[1]) * TARGET_DPI / 0.0254
        )
    
    pages: list[Image.Image] = []
    draws: list[ImageDraw.ImageDraw] = []
    for _ in range(math.ceil(len(cps) / cp_grid_cells_per_page)):
        pages.append(Image.new('RGB', cp_report_page_size_px, 'white'))
        draws.append(ImageDraw.Draw(pages[-1]))

    cp_font = ImageFont.truetype('times.ttf', 60)
    cs_from = pyproj.CRS.from_epsg(3794)
    cs_to = pyproj.CRS.from_epsg(4326)
    cs_from_to_tr = pyproj.Transformer.from_crs(cs_from, cs_to)
    txt_line_h_px = cp_font.getbbox('0')[3] + 5

    def draw_cp_report(i, cp, draw: ImageDraw.ImageDraw, pos):
      # Create square for cp report
      draw.rectangle(
          (pos[0], pos[1], pos[0] + cp_grid_cell_size_px[0], pos[1] + cp_grid_cell_size_px[1]),
          outline='black', width=2
      )

      # Convert to WGS84
      cp_wgs = cs_from_to_tr.transform(cp.e, cp.n)
      cp_wgs_formated = [ deg_to_deg_min_sec(c, 2) for c in cp_wgs ]

      cp_text = [
          f'KT: {cp_name(i, cp, cp_count)}',
          f'N: {cp.n:.3f}',
          f'E: {cp.e:.3f}',
          f'φ: {cp_wgs_formated[0]}',
          f'λ: {cp_wgs_formated[1]}',
          f'φ: {cp_wgs[0]:.6f}',
          f'λ: {cp_wgs[1]:.6f}'
      ]

      # Draw text
      for txti, txt in enumerate(cp_text):
          draw.text((pos[0] + 5, pos[1] + 5 + txti * txt_line_h_px), txt, fill='black', font=cp_font)

      # Get the preview image
      if raster_folder != '':
        cp_preview_bounds = (
            cp.e - CP_REPORT_PREVIEW_SIZE_RADIUS_M,
            cp.n - CP_REPORT_PREVIEW_SIZE_RADIUS_M,
            cp.e + CP_REPORT_PREVIEW_SIZE_RADIUS_M,
            cp.n + CP_REPORT_PREVIEW_SIZE_RADIUS_M
        )
        cp_preview_raster = get_raster_map(raster_type, raster_folder, 1, cp_preview_bounds, gurs_target_px=cp_preview_size_px[0]) # PAS/POF at preview size, not ~300 tiles
        cp_preview_img = Image.fromarray(rasterio.plot.reshape_as_image(cp_preview_raster), 'RGB')
        cp_preview_img = cp_preview_img.resize(cp_preview_size_px)

        # Draw centering cross
        cp_draw = ImageDraw.Draw(cp_preview_img, 'RGBA')
        cp_draw.line((cp_preview_size_px[0] // 2, 0, cp_preview_size_px[0] // 2, cp_preview_size_px[1]), fill='#f00b', width=3)
        cp_draw.line((0, cp_preview_size_px[1] // 2, cp_preview_size_px[0], cp_preview_size_px[1] // 2), fill='#f00b', width=3)

        # Paste the preview image
        pages[cp_index_to_page(i)].paste(cp_preview_img, (int(pos[0] + cp_grid_cell_size_px[0] - cp_preview_size_px[0] - 5), int(pos[1] + 5)))
    
    for i, cp in pt.over_range(0.1, 0.9, enumerate(cps)):
        page = cp_index_to_page(i)
        pos = cp_index_to_pos(i)
        draw_cp_report(i, cp, draws[page], pos)

    title_pos = cp_index_to_pos(1)
    title_pos = (title_pos[0], title_pos[1] - 10)
    draws[0].text(title_pos, f'Kontrolne točke - {title}' if title.strip() else 'Kontrolne točke', fill='black', font=cp_font, anchor='mb')

    # Create timeline page if we have multiple points
    if cp_count > 1:
        pt.msg('Ustvarjanje časovnice')
        timeline_page = create_timeline_page(cps, title, dmv125_folder, cp_report_page_size_px)
        pages.insert(0, timeline_page)

    write_atomic(output_file, lambda f: pages[0].save(f, format='pdf', save_all=True, append_images=pages[1:], dpi=(TARGET_DPI, TARGET_DPI), author=PDF_AUTHOR))
    pt.step(1)

def calculate_distance(cp1, cp2):
    """Calculate the direct distance between two control points in meters."""
    return math.sqrt((cp2.e - cp1.e) ** 2 + (cp2.n - cp1.n) ** 2)

def create_timeline_page(cps, title, dmv125_folder, page_size_px):
    logger.info('Creating timeline report page')
    cps = list(cps) # A looped course appends the start again below, keep the request untouched
    timeline_page = Image.new('RGB', page_size_px, 'white')
    draw = ImageDraw.Draw(timeline_page)
    
    # Fonts for the timeline page
    title_font = ImageFont.truetype('times.ttf', 80)
    header_font = ImageFont.truetype('timesbd.ttf', 60)
    text_font = ImageFont.truetype('times.ttf', 50)
    small_font = ImageFont.truetype('times.ttf', 40)
    
    # Draw title
    title_text = f"Časovnica poti - {title}" if title.strip() else "Časovnica poti"
    draw.text((page_size_px[0]/2, 100), title_text, fill='black', font=title_font, anchor='mt')
    
    # Calculate distances and heights
    cp_count = len(cps)
    distances = []
    heights = []
    height_gains = [0 for _ in range(cp_count)]
    height_losses = [0 for _ in range(cp_count)]

    # Distances
    for i, cp in enumerate(cps):
        heights.append(get_world_height(dmv125_folder, cp.e, cp.n))
        nxt = cps[(i + 1) % cp_count]
        # Same rule as the printed lines: no leg after an unconnected point or to/from a skipped one
        if not cp.connect_next or cp.kind == dto.ControlPointKind.SKIP or nxt.kind == dto.ControlPointKind.SKIP:
            distances.append(0)
        else:
            distances.append(calculate_distance(cp, nxt))

    total_distance = sum(distances)

    height_samples = 1000
    height_sample_step = max(total_distance / height_samples, 20) # Minimum step size of 20m

    profile_height = []
    profile_distance = []
    curr_dist = 0
    last_height = heights[0]
    stat_idx = 0

    # Height profile
    for i, cp in enumerate(cps):
        if i == cp_count - 1 and distances[i] == 0:
            break

        next_cp = cps[(i + 1) % cp_count]
        dist = distances[i]
        current_leg_dist = 0
        if i > 0 and distances[i - 1] == 0:
            last_height = heights[i] # The previous leg is not walked, don't count its height jump as climb
        for _ in range(int(dist / height_sample_step) + 1):
            if dist == 0:
                break
            ratio = current_leg_dist / dist
            sample_e = cp.e + ratio * (next_cp.e - cp.e)
            sample_n = cp.n + ratio * (next_cp.n - cp.n)

            sample_height = get_world_height(dmv125_folder, sample_e, sample_n)
            profile_height.append(sample_height)
            profile_distance.append(curr_dist + current_leg_dist)

            # Calculate height gain/loss
            height_diff = sample_height - last_height
            if height_diff > 0:
                height_gains[stat_idx] += height_diff
            else:
                height_losses[stat_idx] += -height_diff
            last_height = sample_height
            stat_idx = i # Index must always lag for one step
            current_leg_dist += height_sample_step
        curr_dist += dist

    # Create the height profile graph
    plt.figure(figsize=(8, 4), dpi=TARGET_DPI)
    plt.subplots_adjust(left=0.08, right=0.95, top=0.9, bottom=0.2)
    
    # Plot the continuous height profile
    plt.plot(profile_distance, profile_height, 'b-', linewidth=2)
    
    energy = max(profile_height) - min(profile_height) if profile_height else 0 # Empty when all legs are 0 m
    label_height = energy * 0.03

    # Add points for each checkpoint
    current_dist = 0
    for i, cp in enumerate(cps):
        plt.scatter(current_dist, heights[i], c='red', s=50, zorder=5)
        plt.text(current_dist, heights[i] + label_height, cp_name(i, cp, cp_count), 
                 fontsize=8, ha='center', va='bottom', rotation=45)
        current_dist += distances[i]
    
    if cps[-1].connect_next:
        plt.scatter(current_dist, heights[0], c='red', s=50, zorder=5)
        plt.text(current_dist, heights[0] + label_height, cp_name(0, cps[0], cp_count), 
                 fontsize=8, ha='center', va='bottom', rotation=45)

    # Set labels and grid
    plt.xlabel('Razdalja [km]')
    plt.ylabel('Nadmorska višina [m]')
    plt.title('Višinski profil poti')
    plt.grid(True, linestyle='--', alpha=0.7)
    
    # Format x-axis as km
    plt.gca().xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f'{x/1000:.1f}'))
    
    # Force integer y-axis ticks
    plt.gca().yaxis.set_major_locator(MaxNLocator(integer=True))
    
    # Save the plot to a bytes buffer
    buf = io.BytesIO()
    plt.savefig(buf, format='png')
    buf.seek(0)
    plt.close()
    
    # Create an image from the buffer
    height_profile = Image.open(buf)
    
    # Paste the height profile onto the page
    timeline_page.paste(height_profile, (int((page_size_px[0] - height_profile.width) / 2), 220))
    
    # Create statistics table
    table_top = 220 + height_profile.height + 50
    table_left = 100
    table_right = page_size_px[0] - 100
    table_row_height = 60
    
    # Draw table header
    headers = ["Točka", "Razdalja", "Vzpon", "Spust", "V. razlika", "Čas hoje"]
    col_widths = [0.20, 0.15, 0.15, 0.15, 0.15, 0.20]  # Width percentages
    table_width = table_right - table_left
    
    row_count = cp_count + (1 if cps[-1].connect_next else 0) # A looped course repeats the start as the last row

    # Draw table headers
    draw.rectangle((table_left, table_top, table_right, table_top + table_row_height), 
                   outline='black', width=2, fill='#EEEEEE')
    
    x_pos = table_left
    for i, header in enumerate(headers):
        col_width = col_widths[i] * table_width
        draw.text((x_pos + col_width/2, table_top + table_row_height/2), 
                  header, fill='black', font=header_font, anchor='mm')
        draw.line((x_pos + col_width, table_top, x_pos + col_width, 
                   table_top + table_row_height * (row_count + 2)), fill='black', width=1)
        x_pos += col_width
    
    if cps[-1].connect_next:
        cps.append(cps[0]) # Add the first checkpoint again for the last row
        heights.append(heights[0])
        cp_count += 1
        total_height_diff = 0
    else:
        total_height_diff = int(heights[-1] - heights[0])

    # Draw data rows
    for i, cp in enumerate(cps):
        row_top = table_top + table_row_height * (i + 1)
        
        # Draw row background
        draw.rectangle((table_left, row_top, table_right, row_top + table_row_height), 
                       outline='black', width=1)
        
        # Calculate values for this checkpoint
        name = cp_name(i, cp, cp_count)
        
        segment_distance = distances[i - 1] if i > 0 else 0
        height_gain = height_gains[i - 1] if i > 0 else 0
        height_loss = height_losses[i - 1] if i > 0 else 0
            
        # Calculate walking time (in minutes)
        # Formula: 4 km = 60 min; 400 m gain = 60 min; 800 m loss = 60 min
        time_distance = (segment_distance / 4000) * 60  # minutes for distance
        time_gain = (height_gain / 400) * 60  # minutes for ascent
        time_loss = (height_loss / 800) * 60  # minutes for descent
        walking_time = time_distance + time_gain + time_loss
        
        # Format time as hours:minutes
        hours = int(walking_time // 60)
        minutes = int(walking_time % 60)
        time_str = f"{hours} h {minutes:02d} min" if hours > 0 else f"{minutes} min"
            
        # Format heights
        height_diff_str = f"{int(heights[i] - heights[i-1])}" if i > 0 else "0"
        
        # Values to display in each column
        values = [
            name,
            f"{int(segment_distance)} m",
            f"{int(height_gain)} m",
            f"{int(height_loss)} m",
            f"{height_diff_str} m",
            time_str
        ]
        
        # Draw values
        x_pos = table_left
        for j, value in enumerate(values):
            col_width = col_widths[j] * table_width
            draw.text((x_pos + col_width/2, row_top + table_row_height/2), 
                      value, fill='black', font=text_font, anchor='mm')
            x_pos += col_width
    
    # Draw total row
    total_row_top = table_top + table_row_height * (cp_count + 1)
    draw.rectangle((table_left, total_row_top, table_right, total_row_top + table_row_height), 
                   outline='black', width=2, fill='#EEEEEE')
    
    # Calculate total walking time
    total_gain = sum(height_gains)
    total_loss = sum(height_losses)
    total_time = (total_distance / 4000) * 60 + (total_gain / 400) * 60 + (total_loss / 800) * 60
    total_hours = int(total_time // 60)
    total_minutes = int(total_time % 60)
    total_time_str = f"{total_hours}:{total_minutes:02d} h" if total_hours > 0 else f"{total_minutes} min"

    # Format total distance
    if total_distance >= 1000:
        total_distance_str = f"{total_distance/1000:.1f} km"
    else:
        total_distance_str = f"{int(total_distance)} m"
    
    # Values for the total row
    total_values = [
        "SKUPAJ",
        total_distance_str,
        f"{int(total_gain)} m",
        f"{int(total_loss)} m",
        f"{int(total_height_diff)} m",
        total_time_str
    ]
    
    # Draw total values
    x_pos = table_left
    for j, value in enumerate(total_values):
        col_width = col_widths[j] * table_width
        draw.text((x_pos + col_width/2, total_row_top + table_row_height/2), 
                  value, fill='black', font=header_font, anchor='mm')
        x_pos += col_width
    
    # Add a footer note about the calculation method
    footer_text = "Časi hoje so izračunani po pravilniku za ROT: 4 km = 1h; 400 m vzpona = 1h; 800 m spusta = 1h" \
                "\nOpozorilo: Časovnica uporablja višinsko razliko glede na ravno linijo, ne optimalno pot! " \
                "\nVišinski podatki: © Geodetska uprava RS, Digitalni model višin 12,5m, 2017"
    draw.text((page_size_px[0]/2, page_size_px[1] - 75), 
              footer_text, fill='black', font=small_font, anchor='mm', align='center')
    
    return timeline_page
