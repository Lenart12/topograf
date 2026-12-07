import math
import shapely
from PIL import Image, ImageChops, ImageDraw, ImageFont
import dto
from common import logger, PX_PER_M
from progress import ProgressTracker, NoProgress, ProgressError

def cp_name(i, cp: dto.ControlPointOptions, cp_count):
  if cp.name:
      return cp.name
  if i == 0:
      return 'START'
  if cp.kind == dto.ControlPointKind.FINISH or (i == cp_count - 1 and not cp.connect_next):
      return 'FINISH'
          
  return f'KT{i}'

def leg_to_next(cps, i):
    """The course goes on from point i to the next one, back to the first from the last: none back on 2-point courses"""
    return cps[i].connect_next and (i < len(cps) - 1 or len(cps) > 2)

OVERPRINT_SHOW_THROUGH = 0.2 # Share of the multiply overprint, the rest is the plain purple

def draw_control_points(map_img, map_to_world_tr, grid_rect, control_point_settings: dto.ControlPointsConfig, pt: ProgressTracker = NoProgress, cp_range=None):
    """Draws the points in cp_range (first, last index), all of them when None. Names count over the whole course.
    A range ending on the last point closes the loop to the first one when the last point connects to the next."""
    cp_size_real = control_point_settings.cp_size
    # Copies: the names and positions set while drawing must not reach conf.json
    control_points = [cp.model_copy() for cp in control_point_settings.cps]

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

    m_to_px = lambda m: m * PX_PER_M * map_supersample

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
    
    # Recalculate the names and positions of the control points (pixel-edge -> Pillow pixel-center at supersample)
    for i, cp in enumerate(control_points):
        cp.name = cp_name(i, cp, cp_count)
        y, x = map_to_world_tr.rowcol(cp.e, cp.n, op=float)
        cp.x = x * map_supersample - 0.5
        cp.y = y * map_supersample - 0.5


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
        if cp.kind == dto.ControlPointKind.DIRECTED_TRIANGLE and (i < cp_count - 1 or leg_to_next(control_points, i)) and (nxt.x, nxt.y) != (cp.x, cp.y):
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
        cp_draw.polygon([(round(x), round(y)) for x, y in triangle_points(cp)], outline=cp.color, width=cp_lines_width_px)

    
    def draw_circle_cp(x, y, col, r=cp_r_px):
        r += cp_lines_width_px / 2 # PIL draws the outline inside the box
        cp_draw.ellipse(
            (round(x - r), round(y - r),
             round(x + r), round(y + r)),
             outline=col, width=cp_lines_width_px)
        
    first, last = cp_range or (0, cp_count - 1)
    if last == cp_count - 1 and leg_to_next(control_points, last):
        last = cp_count  # Index cp_count is the first point again
    in_range = lambda i: first <= i <= last or i + cp_count <= last

    def is_connected(i):
        cp, nxt = control_points[i], next_cp(i)
        return leg_to_next(control_points, i) and cp.kind != dto.ControlPointKind.SKIP and nxt.kind != dto.ControlPointKind.SKIP and first <= i < last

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

    visible = [i for i, cp in enumerate(control_points) if cp.kind != dto.ControlPointKind.SKIP and in_range(i)]
    segments = {i: line_segment(control_points[i], next_cp(i)) for i in visible if is_connected(i)}
    segments = {i: seg for i, seg in segments.items() if seg is not None}
    segment_shapes = [shapely.LineString([seg[:2], seg[2:]]).buffer(cp_lines_width_px / 2) for seg in segments.values()]
    symbol_shapes = [cp_shape(control_points[i]) for i in visible]
    gx0, gy0, gx1, gy1 = grid_rect
    frame = shapely.box(gx0 * map_supersample - 0.5, gy0 * map_supersample - 0.5, gx1 * map_supersample - 0.5, gy1 * map_supersample - 0.5)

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
        name_draw.text(((x + 0.5) / map_supersample - 0.5, (y + 0.5) / map_supersample - 0.5), name, fill=color, align='center', anchor=anchor, font=name_font, stroke_width=outline_px, stroke_fill='white')

    for i in pt.over_range(0, 0.5, visible):
        cp = control_points[i]
        x, y = cp.x, cp.y

        # middle dot, optional for symbols that have one
        if cp.kind == dto.ControlPointKind.DOT or (control_point_settings.cp_center_dot and cp.kind != dto.ControlPointKind.POINT):
          cp_draw.ellipse(
              (round(x - cp_dot_size_px), round(y - cp_dot_size_px), round(x + cp_dot_size_px), round(y + cp_dot_size_px)),
              fill=cp.color)

        if i in segments:
            cp_draw.line([round(v) for v in segments[i]], fill=cp.color_line, width=cp_lines_width_px)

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
    # Nothing of the course on the frame and the margin around the map
    inside = Image.new('L', map_img.size, 0)
    ImageDraw.Draw(inside).rectangle((gx0, gy0, gx1 - 1, gy1 - 1), fill=255)
    for layer in (cp_img, name_img):
        layer.putalpha(ImageChops.multiply(layer.getchannel('A'), inside))
    overprint(cp_img)
    del cp_img
    if control_point_settings.cp_name_shadow:
        # The white outline only works when the names cover the map
        map_img.paste(name_img, (0, 0), name_img)
    else:
        overprint(name_img)

    pt.step(1)
