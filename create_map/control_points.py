import io
import math
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import pyproj
import rasterio.plot
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import dto
from common import logger, TARGET_DPI, PDF_AUTHOR, CP_REPORT_PAGE_SIZE_M, CP_REPORT_PAGE_MARGIN_M, CP_REPORT_GRID_SIZE, CP_REPORT_PREVIEW_SIZE_RADIUS_M, deg_to_deg_min_sec
from dmv import get_world_height
from progress import ProgressTracker, NoProgress, ProgressError
from raster import get_raster_map

def cp_name(i, cp: dto.ControlPointOptions, cp_count):
  if cp.name:
      return cp.name
  if i == 0:
      return 'START'
  if i == cp_count - 1 and cp.connect_next == False:
      return 'FINISH'
          
  return f'KT{i}'

def draw_control_points(map_img, map_to_world_tr, control_point_settings: dto.ControlPointsConfig, pt: ProgressTracker = NoProgress):
    cp_size_real = control_point_settings.cp_size
    control_points = control_point_settings.cps

    if len(control_points) == 0:
        logger.info('No control points to draw.')
        return

    logger.info(f'Drawing control points. ({len(control_points)} points)')

    map_supersample = 2
    cp_img = Image.new('RGBA', [int(p * map_supersample) for p in map_img.size], (0, 0, 0, 0))
    cp_draw = ImageDraw.Draw(cp_img)

    if control_point_settings.cp_font == dto.ControlPointFont.SERIF:
      cp_font = ImageFont.truetype('times.ttf', 60 * map_supersample)
    elif control_point_settings.cp_font == dto.ControlPointFont.SANS:
      cp_font = ImageFont.truetype('arial.ttf', 60 * map_supersample)
    else:
      raise ProgressError('Neveljavna pisava kontrolne točke')

    m_to_px = lambda m: m * TARGET_DPI / 0.0254 * map_supersample

    cp_lines_width_px = int(m_to_px(0.0004)) # Line width in m
    cp_size_px = cp_lines_width_px + m_to_px(cp_size_real) # Total size of the control point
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


    def next_cp(i):
        return control_points[(i + 1) % cp_count]
    
    def prev_cp(i):
        return control_points[(i - 1) % cp_count]
    
    def cp_radius(cp, theta):
        if cp.kind == dto.ControlPointKind.TRIANGLE:
            return (cp_size_px - cp_lines_width_px / 2) / (2 * math.cos(math.acos(math.sin(3*(theta + math.pi)))/3)) # Circumradius of a triangle
        elif cp.kind == dto.ControlPointKind.DOT:
            return cp_dot_size_px * 2 # Add some margin to the dot
        elif cp.kind == dto.ControlPointKind.POINT:
            return 0
        return cp_size_px
    
    def calculate_label_position(i, cp: dto.ControlPointOptions, outer_label_distance = 0.3 * cp_size_px):
        if cp_count <= 1:
            return cp.x, cp.y + cp_size_px + outer_label_distance, 'mt'
        
        cp_curr = cp
        
        if cp_count == 2: # Only 2 control points, use straight line
            cp_next = next_cp(i)
            bisector_x = cp_curr.x - cp_next.x
            bisector_y = cp_curr.y - cp_next.y

            # Normalize the bisector
            bisector_len = math.sqrt(bisector_x**2 + bisector_y**2)
            if bisector_len == 0:
                return cp.x, cp.y + cp_size_px + outer_label_distance, 'mt'
        else: # More than 2 control points, calculate bisector
            cp_prev = prev_cp(i)
            cp_next = next_cp(i)
            
            # Calculate vectors from current CP to previous and next CPs
            vec_to_prev = (cp_prev.x - cp_curr.x, cp_prev.y - cp_curr.y)
            vec_to_next = (cp_next.x - cp_curr.x, cp_next.y - cp_curr.y)
            
            # Normalize vectors
            prev_len = math.sqrt(vec_to_prev[0]**2 + vec_to_prev[1]**2)
            next_len = math.sqrt(vec_to_next[0]**2 + vec_to_next[1]**2)
            
            if prev_len == 0 or next_len == 0:
                return cp.x, cp.y + cp_size_px + outer_label_distance, 'mt'
            
            prev_norm = (vec_to_prev[0]/prev_len, vec_to_prev[1]/prev_len)
            next_norm = (vec_to_next[0]/next_len, vec_to_next[1]/next_len)
            
            # Sum the normalized vectors and negate to get the outside bisector
            bisector_x = -(prev_norm[0] + next_norm[0])
            bisector_y = -(prev_norm[1] + next_norm[1])
            
            # Normalize the bisector
            bisector_len = math.sqrt(bisector_x**2 + bisector_y**2)
            if bisector_len == 0:
                # If the bisector is zero length (straight line), use perpendicular
                bisector_x = -next_norm[1]
                bisector_y = next_norm[0]
                bisector_len = 1.0
            
        bisector_x /= bisector_len
        bisector_y /= bisector_len
        
        angle = math.degrees(math.atan2(-bisector_y, bisector_x))

        # Calculate label position at a distance from the control point
        label_distance = cp_radius(cp, math.atan2(bisector_y, bisector_x)) + outer_label_distance
        label_x = cp.x + bisector_x * label_distance
        label_y = cp.y + bisector_y * label_distance

        # Determine anchor based on direction and kind of the control point
        if cp.kind == dto.ControlPointKind.TRIANGLE:
            # Determine anchor based on which side of the triangle the label is on
            # Cornes of the triangle are top, diagonal left, diagonal right
            if angle >= -150 and angle <= -30:
                anchor = 'mt'
            elif angle < -150 or angle > 90:
                anchor = 'rb'
            else:
                anchor = 'lb'
        else:
            # Determine anchor based on 8 directional segments
            if -22.5 <= angle <= 22.5:         # East
                anchor = 'lm'
            elif 22.5 < angle <= 67.5:         # North-East
                anchor = 'lb'
            elif 67.5 < angle <= 112.5:        # North
                anchor = 'mb'
            elif 112.5 < angle <= 157.5:       # North-West
                anchor = 'rb'
            elif angle > 157.5 or angle <= -157.5:  # West
                anchor = 'rm'
            elif -157.5 < angle <= -112.5:     # South-West
                anchor = 'rt'
            elif -112.5 < angle <= -67.5:      # South
                anchor = 'mt'
            elif -67.5 < angle <= -22.5:       # South-East
                anchor = 'lt'
            else:
                # Fallback (should not happen)
                anchor = 'mm'
        
        return int(label_x), int(label_y), anchor
    
    def draw_triangle_cp(x, y, col):
        cp_draw.polygon([
            (x, y - cp_size_px),
            (x + cp_size_px * math.cos(math.radians(30)), y + cp_size_px * math.sin(math.radians(30))),
            (x - cp_size_px * math.cos(math.radians(30)), y + cp_size_px * math.sin(math.radians(30))),
        ], outline=col, width=cp_lines_width_px)

    
    def draw_circle_cp(x, y, col):
        cp_draw.ellipse(
            (x - cp_size_px, y - cp_size_px,
             x + cp_size_px, y + cp_size_px),
             outline=col, width=cp_lines_width_px)
        
    def draw_line(from_cp: dto.ControlPointOptions, to_cp: dto.ControlPointOptions):
        if to_cp.kind == dto.ControlPointKind.SKIP:
            return

        theta = math.atan2(to_cp.y - from_cp.y, to_cp.x - from_cp.x)
        theta_rev = theta - math.pi

        from_radius = cp_radius(from_cp, theta) + cp_line_start_offset
        to_radius = cp_radius(to_cp, theta_rev) + cp_line_start_offset
        cp_distance = math.sqrt((from_cp.x - to_cp.x) ** 2 + (from_cp.y - to_cp.y) ** 2)
        
        if from_radius + to_radius > cp_distance:
            # If the distance is too small, do not draw the line
            return

        from_x = from_cp.x + from_radius * math.cos(theta)
        from_y = from_cp.y + from_radius * math.sin(theta)
        to_x = to_cp.x - to_radius * math.cos(theta)
        to_y = to_cp.y - to_radius * math.sin(theta)

        cp_draw.line((from_x, from_y, to_x, to_y), fill=from_cp.color_line, width=cp_lines_width_px)

    def draw_name(x, y, anchor, name, color):
        if control_point_settings.cp_name_shadow:
            # Create a blurred shadow of the text
            text_size = cp_font.getbbox(name, anchor='lt')
            blur_radius = 30
            img_blur = Image.new('L', (text_size[2] + blur_radius * 2, text_size[3] + blur_radius * 2))
            draw_blur = ImageDraw.Draw(img_blur)
            draw_blur.text((blur_radius, blur_radius), name, fill='white', font=cp_font, anchor='lt')
            img_blur = img_blur.filter(ImageFilter.GaussianBlur(blur_radius/2))
            dst_box = cp_font.getbbox(name, anchor=anchor)
            img_shadow = Image.new('L', img_blur.size, 128)
            cp_img.paste(img_shadow, (int(x - blur_radius + dst_box[0]), int(y - blur_radius + dst_box[1])), mask=img_blur)

        # Draw the text
        cp_draw.text((x, y), name, fill=color, align='center', anchor=anchor, font=cp_font)

    for i, cp in pt.over_range(0, 0.5, enumerate(control_points)):
        if cp.kind == dto.ControlPointKind.SKIP:
            continue

        x, y = cp.x, cp.y

        # middle dot
        if cp.kind != dto.ControlPointKind.POINT:
          cp_draw.ellipse(
              (x - cp_dot_size_px, y - cp_dot_size_px, x + cp_dot_size_px, y + cp_dot_size_px),
              fill=cp.color)
        
        if cp.connect_next and cp_count > 1:
            draw_line(cp, next_cp(i))

        if cp.kind == dto.ControlPointKind.TRIANGLE:
            draw_triangle_cp(x, y, cp.color)
        elif cp.kind == dto.ControlPointKind.CIRCLE:
            draw_circle_cp(x, y, cp.color)
        elif cp.kind == dto.ControlPointKind.DOT:
            pass
        else:
            logger.warning(f'Unknown control point kind: {cp.kind}')

        label_x, label_y, anchor = calculate_label_position(i, cp)
        draw_name(label_x, label_y, anchor, cp.name, cp.color)

    # Downsample the control points image
    cp_img = cp_img.resize(map_img.size)
    pt.step(0.75)

    # Draw the control points on the map
    map_img.paste(cp_img, (0, 0), cp_img)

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
        cp_preview_raster = get_raster_map(raster_type, raster_folder, 1, cp_preview_bounds)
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
    draws[0].text(title_pos, f'Kontrolne točke - {title}', fill='black', font=cp_font, anchor='mb')

    # Create timeline page if we have multiple points
    if cp_count > 1:
        pt.msg('Ustvarjanje časovnice')
        timeline_page = create_timeline_page(cps, title, dmv125_folder, cp_report_page_size_px)
        pages.insert(0, timeline_page)

    pages[0].save(output_file, save_all=True, append_images=pages[1:], dpi=(TARGET_DPI, TARGET_DPI), author=PDF_AUTHOR)
    pt.step(1)

def calculate_distance(cp1, cp2):
    """Calculate the direct distance between two control points in meters."""
    return math.sqrt((cp2.e - cp1.e) ** 2 + (cp2.n - cp1.n) ** 2)

def create_timeline_page(cps, title, dmv125_folder, page_size_px):
    logger.info('Creating timeline report page')
    timeline_page = Image.new('RGB', page_size_px, 'white')
    draw = ImageDraw.Draw(timeline_page)
    
    # Fonts for the timeline page
    title_font = ImageFont.truetype('times.ttf', 80)
    header_font = ImageFont.truetype('timesbd.ttf', 60)
    text_font = ImageFont.truetype('times.ttf', 50)
    small_font = ImageFont.truetype('times.ttf', 40)
    
    # Draw title
    title_text = f"Časovnica poti - {title}"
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
        if i == cp_count - 1 and not cp.connect_next:
            distances.append(0)
        else:
            distances.append(calculate_distance(cp, cps[(i + 1) % cp_count]))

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
        if i == cp_count - 1 and not cps[i].connect_next:
            break

        next_cp = cps[(i + 1) % cp_count]
        dist = distances[i]
        current_leg_dist = 0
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
    
    energy = max(profile_height) - min(profile_height)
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
    
    # Draw table headers
    draw.rectangle((table_left, table_top, table_right, table_top + table_row_height), 
                   outline='black', width=2, fill='#EEEEEE')
    
    x_pos = table_left
    for i, header in enumerate(headers):
        col_width = col_widths[i] * table_width
        draw.text((x_pos + col_width/2, table_top + table_row_height/2), 
                  header, fill='black', font=header_font, anchor='mm')
        draw.line((x_pos + col_width, table_top, x_pos + col_width, 
                   table_top + table_row_height * (len(cps) + 2)), fill='black', width=1)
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
