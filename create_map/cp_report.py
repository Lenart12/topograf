import datetime
import io
import math
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from matplotlib.ticker import MaxNLocator
import pikepdf
import pyproj
import rasterio.plot
from PIL import Image, ImageFont
import dto
from common import logger, PDF_AUTHOR, SITE_HOST, SITE_URL, CP_REPORT_PAGE_SIZE_M, CP_REPORT_PAGE_MARGIN_M, CP_REPORT_GRID_SIZE, CP_REPORT_PREVIEW_SIZE_RADIUS_M, deg_to_deg_min_sec, write_atomic
from control_points import cp_name, leg_to_next
from dmv import get_world_height
from progress import ProgressTracker, NoProgress, ProgressError
from raster import get_raster_map

PAGE_W, PAGE_H = CP_REPORT_PAGE_SIZE_M
MARGIN_TOP, MARGIN_RIGHT, MARGIN_BOTTOM, MARGIN_LEFT = CP_REPORT_PAGE_MARGIN_M
GRAY = '#666666'
LINK = '#1a5fb4'
ROW_H = 0.005 # Timeline table row
PREVIEW_DPI = 200 # Plenty for a 4 cm preview, full print DPI doubles the report size

def new_page():
    """A4 figure with a full-page axes in meters, origin top left"""
    fig = Figure(figsize=(PAGE_W / 0.0254, PAGE_H / 0.0254))
    page = fig.add_axes((0, 0, 1, 1))
    page.set_xlim(0, PAGE_W)
    page.set_ylim(PAGE_H, 0)
    page.axis('off')
    return fig, page

def fig_rect(x, y, w, h):
    """Page rectangle in meters (from the top left) to figure fractions"""
    return (x / PAGE_W, 1 - (y + h) / PAGE_H, w / PAGE_W, h / PAGE_H)

def format_time(minutes):
    hours = int(minutes // 60)
    return f"{hours} h {int(minutes % 60):02d} min" if hours > 0 else f"{int(minutes % 60)} min"

def walking_time(distance, gain, loss):
    # Formula: 4 km = 60 min; 400 m gain = 60 min; 800 m loss = 60 min
    return (distance / 4000) * 60 + (gain / 400) * 60 + (loss / 800) * 60

def create_control_point_report(r: dto.MapCreateRequest, thumbnail: Image.Image, output_file, pt: ProgressTracker = NoProgress):
    cps = r.control_points.cps
    title = f'{r.naslov1} {r.naslov2}'.strip()
    url = f'{SITE_URL}/maps/{r.id}'
    pt.step(0)

    # Times New Roman like the map, embedded as TrueType so the PDF text can be selected and searched
    for f in ('times.ttf', 'timesbd.ttf'):
        font_manager.fontManager.addfont(ImageFont.truetype(f).path)

    with plt.rc_context({'font.family': 'Times New Roman', 'pdf.fonttype': 42}):
        pt.msg('Izračun časovnice')
        stats = course_stats(cps, r.dmv125_folder)
        pages = [(*create_overview_page(r, title, url, thumbnail, cps, stats), None)]
        if len(cps) > 1:
            pages += [(fig, page, 'Časovnica') for fig, page in create_timeline_pages(cps, stats)]
        pages += [(fig, page, 'Kontrolne točke') for fig, page in create_cp_pages(cps, stats['heights'], r.raster_type, r.raster_source, pt.sub(0.1, 0.9))]

        buf = io.BytesIO()
        with PdfPages(buf, metadata={'Title': title or 'Kontrolne točke', 'Author': PDF_AUTHOR}) as pdf:
            for i, (fig, page, section) in enumerate(pages):
                if section:
                    page.text(MARGIN_LEFT, 0.008, title, fontsize=9, color=GRAY)
                    page.text(PAGE_W - MARGIN_RIGHT, 0.008, section, fontsize=9, color=GRAY, ha='right')
                    page.plot([MARGIN_LEFT, PAGE_W - MARGIN_RIGHT], [0.0095, 0.0095], color='#999999', linewidth=0.5)
                page.text(MARGIN_LEFT, PAGE_H - 0.006, f'{SITE_HOST}/maps/{r.id}', url=url, fontsize=9, color=LINK)
                page.text(PAGE_W - MARGIN_RIGHT, PAGE_H - 0.006, f'{i + 1} / {len(pages)}', fontsize=9, color=GRAY, ha='right')
                pdf.savefig(fig)

    # matplotlib embeds images losslessly, ~300 kB per preview, JPEG keeps a 100 point report at ~3 MB
    with pikepdf.open(buf) as pdf:
        for pdf_page in pdf.pages:
            for img in pdf_page.images.values():
                jpg = io.BytesIO()
                pikepdf.PdfImage(img).as_pil_image().save(jpg, format='jpeg', quality=75)
                img.write(jpg.getvalue(), filter=pikepdf.Name.DCTDecode)
        write_atomic(output_file, pdf.save)
    pt.step(1)

def course_stats(cps, dmv125_folder):
    """Leg distances, heights of the points, climb and descent per leg and the height profile along the legs"""
    cp_count = len(cps)
    distances = []
    heights = []
    height_gains = [0 for _ in range(cp_count)]
    height_losses = [0 for _ in range(cp_count)]

    for i, cp in enumerate(cps):
        heights.append(get_world_height(dmv125_folder, cp.e, cp.n))
        nxt = cps[(i + 1) % cp_count]
        # Same rule as the printed lines: no leg to or from a skipped point
        if not leg_to_next(cps, i) or cp.kind == dto.ControlPointKind.SKIP or nxt.kind == dto.ControlPointKind.SKIP:
            distances.append(0)
        else:
            distances.append(math.hypot(nxt.e - cp.e, nxt.n - cp.n))

    total_distance = sum(distances)
    height_sample_step = max(total_distance / 1000, 20) # Minimum step size of 20m

    profile_height = []
    profile_distance = []
    curr_dist = 0
    last_height = heights[0]
    stat_idx = 0

    # A point outside the elevation model (abroad) has no height, it is left out of the profile and the climb
    def add_sample(e, n, d):
        nonlocal last_height
        h = get_world_height(dmv125_folder, e, n)
        if h is None:
            return
        profile_height.append(h)
        profile_distance.append(d)
        if last_height is not None:
            if h > last_height:
                height_gains[stat_idx] += h - last_height
            else:
                height_losses[stat_idx] += last_height - h
        last_height = h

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
            add_sample(cp.e + ratio * (next_cp.e - cp.e), cp.n + ratio * (next_cp.n - cp.n), curr_dist + current_leg_dist)
            stat_idx = i # Index must always lag for one step
            current_leg_dist += height_sample_step
        # The end of a leg that no next leg starts from
        if dist and (i == cp_count - 1 or distances[i + 1] == 0):
            add_sample(next_cp.e, next_cp.n, curr_dist + dist)
        curr_dist += dist

    return {
        'distances': distances,
        'heights': heights,
        'gains': height_gains,
        'losses': height_losses,
        'profile_distance': profile_distance,
        'profile_height': profile_height,
        'total_distance': total_distance,
        'total_gain': sum(height_gains),
        'total_loss': sum(height_losses),
    }

def create_overview_page(r: dto.MapCreateRequest, title, url, thumbnail, cps, stats):
    fig, page = new_page()
    page.text(PAGE_W / 2, 0.022, title or 'Kontrolne točke', ha='center', va='baseline', fontsize=20, fontweight='bold')
    page.text(PAGE_W / 2, 0.029, 'Pregled poti', ha='center', va='baseline', fontsize=11, color=GRAY)

    # The map thumbnail (1024 px, same as the map page preview), as large as fits above the facts
    max_w, max_h = PAGE_W - MARGIN_LEFT - MARGIN_RIGHT, 0.165
    w = min(max_w, max_h * thumbnail.width / thumbnail.height)
    h = w * thumbnail.height / thumbnail.width
    ax = fig.add_axes(fig_rect((PAGE_W - w) / 2, 0.036, w, h))
    ax.imshow(thumbnail, extent=(0, 1, 0, 1), interpolation='none', aspect='auto')
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_linewidth(0.5)

    facts = [
        ('Karta', url),
        ('Merilo', f'1 : {r.target_scale:,}'.replace(',', ' ')),
        ('Kontrolne točke', str(len(cps))),
    ]
    if len(cps) > 1:
        heights = stats['profile_height'] or [h for h in stats['heights'] if h is not None]
        facts += [
            ('Dolžina poti', f"{stats['total_distance'] / 1000:.1f} km (zračna črta med točkami)"),
            ('Vzpon / spust', f"{int(stats['total_gain'])} m / {int(stats['total_loss'])} m"),
            ('Najnižja / najvišja točka', f'{int(min(heights))} m / {int(max(heights))} m' if heights else '-'),
            ('Ocenjen čas hoje', format_time(walking_time(stats['total_distance'], stats['total_gain'], stats['total_loss']))),
        ]
    facts.append(('Ustvarjeno', datetime.date.today().strftime('%d. %m. %Y')))

    y = 0.036 + h + 0.012
    for label, value in facts:
        page.text(MARGIN_LEFT + 0.005, y, label, fontsize=11, color=GRAY, va='baseline')
        page.text(MARGIN_LEFT + 0.05, y, value, fontsize=11, va='baseline', **({'url': url, 'color': LINK} if value == url else {}))
        y += 0.0065
    return fig, page

def height_diff(a, b):
    return '-' if a is None or b is None else int(a - b)

def create_timeline_pages(cps, stats):
    logger.info('Creating timeline report pages')
    cps = list(cps) # A looped course appends the start again below, keep the request untouched
    cp_count = len(cps)
    distances, heights = stats['distances'], list(stats['heights'])
    profile_distance, profile_height = stats['profile_distance'], stats['profile_height']

    fig, page = new_page()
    page.text(MARGIN_LEFT, 0.017, 'Višinski profil', fontsize=12, fontweight='bold', va='baseline')
    ax = fig.add_axes(fig_rect(0.027, 0.036, PAGE_W - 0.027 - MARGIN_RIGHT, 0.075))
    if profile_height: # Empty when all legs are 0 m
        ax.fill_between(profile_distance, profile_height, min(profile_height), color='#1a5fb4', alpha=0.15, linewidth=0)
        ax.plot(profile_distance, profile_height, color='#1a5fb4', linewidth=1)

    # Points at their distance along the course, names on the top axis
    cp_dist = [sum(distances[:i]) for i in range(cp_count)]
    cp_names = [cp_name(i, cp, cp_count) for i, cp in enumerate(cps)]
    cp_heights = list(heights)
    if leg_to_next(cps, cp_count - 1):
        cp_dist.append(sum(distances))
        cp_names.append(cp_names[0])
        cp_heights.append(heights[0])
    for d in cp_dist:
        ax.axvline(d, color='#CCCCCC', linewidth=0.3)
    known = [(d, h) for d, h in zip(cp_dist, cp_heights) if h is not None]
    if known:
        ax.scatter(*zip(*known), c='#c01c28', s=8, zorder=5)
    top = ax.secondary_xaxis('top')
    top.set_xticks(cp_dist, labels=cp_names, rotation=90, fontsize=6 if len(cp_names) > 30 else 8)
    top.tick_params(length=0, pad=2)

    ax.set_xlabel('Razdalja [km]', fontsize=9)
    ax.set_ylabel('Nadmorska višina [m]', fontsize=9)
    ax.tick_params(labelsize=8)
    ax.grid(True, linestyle='--', linewidth=0.4, alpha=0.7)
    ax.set_xlim(0, max(cp_dist[-1], 1))
    ax.xaxis.set_major_formatter(lambda x, _: f'{x/1000:.1f}')
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    for spine in ax.spines.values():
        spine.set_linewidth(0.5)

    if leg_to_next(cps, cp_count - 1):
        cps.append(cps[0]) # Add the first checkpoint again for the last row
        heights.append(heights[0])
        cp_count += 1
        total_height_diff = 0
    else:
        total_height_diff = height_diff(heights[-1], heights[0])

    rows = []
    elapsed = 0
    for i, cp in enumerate(cps):
        segment_distance = stats['distances'][i - 1] if i > 0 else 0
        height_gain = stats['gains'][i - 1] if i > 0 else 0
        height_loss = stats['losses'][i - 1] if i > 0 else 0
        leg_time = walking_time(segment_distance, height_gain, height_loss)
        elapsed += leg_time
        rows.append([
            cp_names[i],
            f"{int(segment_distance)} m",
            f"{int(height_gain)} m",
            f"{int(height_loss)} m",
            f"{height_diff(heights[i], heights[i-1]) if i > 0 else 0} m",
            format_time(leg_time),
            format_time(elapsed)
        ])

    total_distance = stats['total_distance']
    rows.append([
        "SKUPAJ",
        f"{total_distance/1000:.1f} km" if total_distance >= 1000 else f"{int(total_distance)} m",
        f"{int(stats['total_gain'])} m",
        f"{int(stats['total_loss'])} m",
        f"{total_height_diff} m",
        format_time(elapsed),
        ""
    ])

    # The table continues on further pages, up to 100 points do not fit under the graph
    first_top, next_top, table_bottom = 0.135, 0.015, PAGE_H - 0.03
    first_rows = int((table_bottom - first_top) / ROW_H) - 1
    next_rows = int((table_bottom - next_top) / ROW_H) - 1
    chunks = [rows[:first_rows]] + [rows[i:i + next_rows] for i in range(first_rows, len(rows), next_rows)]

    footnote = "Časi hoje so izračunani po pravilniku za ROT: 4 km = 1 h; 400 m vzpona = 1 h; 800 m spusta = 1 h" \
               "\nOpozorilo: Časovnica uporablja višinsko razliko glede na ravno linijo, ne optimalno pot!" \
               "\nVišinski podatki: © Geodetska uprava RS, Digitalni model višin 12,5 m, 2017"

    pages = []
    for c, chunk in enumerate(chunks):
        if c > 0:
            fig, page = new_page()
        else:
            page.text(MARGIN_LEFT, first_top - 0.003, 'Časovnica', fontsize=12, fontweight='bold', va='baseline')
        top = first_top if c == 0 else next_top
        table = page.table(
            cellText=chunk,
            colLabels=["Točka", "Razdalja", "Vzpon", "Spust", "V. razlika", "Čas hoje", "Skupni čas"],
            colWidths=[0.16, 0.13, 0.12, 0.12, 0.13, 0.17, 0.17],
            cellLoc='center',
            bbox=fig_rect(MARGIN_LEFT, top, PAGE_W - MARGIN_LEFT - MARGIN_RIGHT, (len(chunk) + 1) * ROW_H)
        )
        table.auto_set_font_size(False)
        table.set_fontsize(10)
        for (row, _), cell in table.get_celld().items():
            cell.set_linewidth(0.4)
            cell.set_edgecolor('#BBBBBB')
            cell.visible_edges = 'B'
            if row == 0:
                cell.set_text_props(fontweight='bold')
                cell.set_edgecolor('black')
            elif c == len(chunks) - 1 and row == len(chunk): # Total row
                cell.set_text_props(fontweight='bold')
                cell.set_facecolor('#E8E8E8')
                cell.visible_edges = 'TB'
                cell.set_edgecolor('black')
            elif row % 2 == 0:
                cell.set_facecolor('#F4F4F4')
        page.text(PAGE_W / 2, PAGE_H - 0.014, footnote, ha='center', va='bottom', fontsize=8, color=GRAY, multialignment='center', linespacing=1.3)
        pages.append((fig, page))

    return pages

def create_cp_pages(cps, heights, raster_type, raster_folder, pt: ProgressTracker = NoProgress):
    cp_count = len(cps)
    cell_w = (PAGE_W - MARGIN_LEFT - MARGIN_RIGHT) / CP_REPORT_GRID_SIZE[0]
    cell_h = (PAGE_H - MARGIN_TOP - MARGIN_BOTTOM) / CP_REPORT_GRID_SIZE[1]
    cells_per_page = CP_REPORT_GRID_SIZE[0] * CP_REPORT_GRID_SIZE[1]
    gap = 0.0015 # Between the cards
    pad = 0.002
    preview_m = cell_h - gap - 2 * pad
    preview_px = int(preview_m * PREVIEW_DPI / 0.0254)
    cs_from_to_tr = pyproj.Transformer.from_crs(pyproj.CRS.from_epsg(3794), pyproj.CRS.from_epsg(4326))

    pages = []
    for i, cp in pt.over_range(0, 1, enumerate(cps)):
        cell = i % cells_per_page
        if cell == 0:
            fig, page = new_page()
            pages.append((fig, page))
        x = MARGIN_LEFT + (cell % CP_REPORT_GRID_SIZE[0]) * cell_w + gap / 2
        y = MARGIN_TOP + (cell // CP_REPORT_GRID_SIZE[0]) * cell_h + gap / 2
        page.add_patch(Rectangle((x, y), cell_w - gap, cell_h - gap, fill=False, edgecolor='#999999', linewidth=0.5))

        lat, lon = cs_from_to_tr.transform(cp.e, cp.n)
        page.text(x + pad, y + pad + 0.005, cp_name(i, cp, cp_count), fontsize=14, fontweight='bold', va='baseline')
        rows = [
            ('E', f'{cp.e:.3f}'),
            ('N', f'{cp.n:.3f}'),
            ('φ', deg_to_deg_min_sec(lat, 2)),
            ('λ', deg_to_deg_min_sec(lon, 2)),
            ('φ', f'{lat:.6f}'),
            ('λ', f'{lon:.6f}'),
            ('H', f'{int(heights[i])} m n. v.' if heights[i] is not None else '-'),
        ]
        for j, (label, value) in enumerate(rows):
            row_y = y + pad + 0.011 + j * 0.0043
            page.text(x + pad, row_y, label, fontsize=10, color=GRAY, va='baseline')
            page.text(x + pad + 0.007, row_y, value, fontsize=10, va='baseline')

        if raster_folder != '':
            r = CP_REPORT_PREVIEW_SIZE_RADIUS_M
            try:
                raster = get_raster_map(raster_type, raster_folder, 1, (cp.e - r, cp.n - r, cp.e + r, cp.n + r), gurs_target_px=preview_px) # PAS/POF at preview size, not ~300 tiles
            except ProgressError as e: # A point past the edge of the raster's coverage gets no preview
                logger.info(f'No preview for point {i}. - ({e})')
                continue
            img = Image.fromarray(rasterio.plot.reshape_as_image(raster), 'RGB').resize((preview_px, preview_px), Image.Resampling.LANCZOS)
            ax = fig.add_axes(fig_rect(x + cell_w - gap - preview_m - pad, y + pad, preview_m, preview_m))
            ax.imshow(img, extent=(0, 1, 0, 1), interpolation='none')
            ax.axvline(0.5, color='red', alpha=0.8, linewidth=0.6)
            ax.axhline(0.5, color='red', alpha=0.8, linewidth=0.6)
            ax.set_xticks([])
            ax.set_yticks([])
            for spine in ax.spines.values():
                spine.set_linewidth(0.4)
    return pages
