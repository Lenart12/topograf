import { TEMP_FOLDER, DTK25_FOLDER, DTK50_FOLDER, DTK10_FOLDER, DTK5_FOLDER, DMV125_FOLDER } from "$env/static/private";
import fs from "node:fs";
import { TopoFormData, get_request_id } from "./validation_util";
import type { PathLike } from "node:fs";
import { SHEET_KEYS, SHEET_FILE_KEYS, CP_STYLE_KEYS, POINT_STYLE_KEYS, MAX_CP_NAME, CP_KINDS, MAX_PAPER_CM, GRID_EPSGS, GRID_STEPS } from "./dto";
import type { RasterType, ControlPointsConfig, Layout, BoxCorner } from "./dto"
import { MAX_SHEETS } from "$lib/sheets";
import path from "node:path";
import { randomUUID } from "node:crypto";
import { inside_dtk50 } from "$lib/dtk50_borders";
import { markings_char_limits } from "$lib/layout";

export type RequestType = 'map_preview' | 'create_map' | 'map_reambulation';

class MapBaseRequest {
  id: string = '';

  request_type: RequestType;
  map_w: number;
  map_s: number;
  map_e: number;
  map_n: number;
  epsg: string;
  grid_step: number;
  raster_type: RasterType;
  zoom_adjust: number;
  pas_mix: number;
  raster_source: PathLike;
  map_size_w_m: number;
  map_size_h_m: number;

  output_folder: PathLike;


  constructor(request_type: RequestType, fd: TopoFormData, check_border = true) {
    this.request_type = request_type;
    this.map_w = fd.get_number('map_w');
    this.map_s = fd.get_number('map_s');
    this.map_e = fd.get_number('map_e');
    this.map_n = fd.get_number('map_n');
    if (this.map_w >= this.map_e) throw new Error('map_w >= map_e');
    if (this.map_s >= this.map_n) throw new Error('map_s >= map_n');
    if (check_border && !inside_dtk50(this.map_w, this.map_s, this.map_e, this.map_n))
      throw new Error('Območje karte sega čez mejo DTK50');
    this.epsg = fd.get('epsg');
    if (!GRID_EPSGS.includes(this.epsg)) throw new Error('Koordinatni sistem je napačen');
    this.grid_step = fd.get_number('grid_step');
    if (!GRID_STEPS.includes(this.grid_step)) throw new Error('Razmik mreže je napačen');
    this.raster_type = fd.get('raster_type') as RasterType;
    this.zoom_adjust = fd.get_number('zoom_adjust');
    if (![-1, 0, 1].includes(this.zoom_adjust)) throw new Error('Nivo podrobnosti je napačen (-1, 0 ali 1)');
    this.pas_mix = fd.get_number('pas_mix');
    if (!Number.isInteger(this.pas_mix) || this.pas_mix < 0 || this.pas_mix > 100) throw new Error('Mešanje lidar senčenja je napačno (0-100 %)');
    this.raster_source = (() => {
      switch (this.raster_type) {
        case 'dtk50': return DTK50_FOLDER;
        case 'dtk25': return DTK25_FOLDER;
        case 'dtk10': return DTK10_FOLDER;
        case 'dtk5': return DTK5_FOLDER;
        case 'pas':
        case 'pof': return 'https://ipi.eprostor.gov.si/gwc-si-gurs-dts/service/wmts'; // Same as GURS_WMTS_URL in create_map/raster.py
        case 'osm': return 'https://a.tile.openstreetmap.org/{z}/{x}/{y}.png';
        case 'otm': return 'https://tile.opentopomap.org/{z}/{x}/{y}.png';
        case '': return '';
        default: throw new Error('Napačen raster sloj');
      }
    })()
    this.map_size_w_m = fd.get_number('map_size_w_m');
    this.map_size_h_m = fd.get_number('map_size_h_m');
    const [long, short] = MAX_PAPER_CM.map((cm) => cm / 100);
    if (Math.max(this.map_size_w_m, this.map_size_h_m) > long || Math.min(this.map_size_w_m, this.map_size_h_m) > short)
      throw new Error('Velikost karte je prevelika (največ A2, 42 × 59,4 cm)');
    if (this.map_size_w_m < 0.14) throw new Error('Velikost karte je premajhna (širina, min 14 cm)'); // Narrower footers overlap
    if (this.map_size_h_m < 0.1) throw new Error('Velikost karte je premajhna (višina, min 10 cm)');
    this.output_folder = TEMP_FOLDER;
    if (!fs.existsSync(this.output_folder)) fs.mkdirSync(this.output_folder, { recursive: true });
  }
}

function get_layout(fd: TopoFormData) {
  const layout = fd.get('layout') as Layout;
  if (!['footer', 'full_page'].includes(layout)) throw new Error('Napačen položaj označb');
  return layout;
}

export class MapPreviewRequest extends MapBaseRequest {
  edge_wgs84: boolean;
  layout: Layout;

  private constructor(tfd: TopoFormData) {
    super('map_preview', tfd);
    this.edge_wgs84 = tfd.get('edge_wgs84') === 'true';
    this.layout = get_layout(tfd);
  }

  public static async validate(fd: FormData) {
    const validated = new MapPreviewRequest(new TopoFormData(fd));
    validated.id = get_request_id(validated);
    return validated;
  }
}

export class MapReambulationRequest extends MapBaseRequest {
  private constructor(tfd: TopoFormData) {
    super('map_reambulation', tfd);
  }

  public static async validate(fd: FormData) {
    const validated = new MapReambulationRequest(new TopoFormData(fd));
    validated.id = get_request_id(validated);
    return validated;
  }
}

function parse_json(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    throw new Error('Listi niso v pravilni obliki (JSON)');
  }
}

function parse_range(v: unknown, cp_count: number): [number, number] {
  if (!Array.isArray(v) || v.length !== 2 || !v.every(Number.isInteger) || !(0 <= v[0] && v[0] <= v[1] && v[1] < cp_count))
    throw new Error('Razpon kontrolnih točk na listu je napačen');
  return [v[0], v[1]];
}

const style_ok = (k: string, x: unknown) =>
  k === 'cp_font' ? ['sans', 'serif'].includes(x as string)
    : k === 'cp_size' || k === 'cp_line_start_offset' ? typeof x === 'number' && x >= 0 && x <= 0.05
      : typeof x === 'boolean';

const point_style_ok = (k: string, x: unknown) =>
  k === 'kind' ? (CP_KINDS as readonly string[]).includes(x as string)
    : k === 'name' ? typeof x === 'string' && x.length <= MAX_CP_NAME
      : k === 'connect_next' ? typeof x === 'boolean'
        : typeof x === 'string' && /^#[0-9a-f]{6}$/i.test(x);

const is_object = (x: unknown): x is Record<string, unknown> => typeof x === 'object' && x !== null && !Array.isArray(x);

// Sheet 1's points: the style keys it has, and every point's position and look
function check_points(v: Record<string, unknown>) {
  for (const k of CP_STYLE_KEYS) if (k in v && !style_ok(k, v[k])) throw new Error('Slog kontrolnih točk je napačen');
  for (const cp of v.cps as unknown[]) {
    if (!is_object(cp) || !Number.isFinite(cp.e) || !Number.isFinite(cp.n)) throw new Error('Kontrolna točka je napačna');
    for (const k of POINT_STYLE_KEYS)
      if (k in cp && !(k === 'name' && cp.name == null) && !point_style_ok(k, cp[k])) throw new Error('Slog kontrolne točke je napačen');
  }
}

// A sheet's own point style: style keys of control_points, and per point (by index) its own look
function check_sheet_points(v: unknown, cp_count: number) {
  const wrong = () => { throw new Error('Slog kontrolnih točk na listu je napačen'); };
  if (!is_object(v)) return wrong();
  for (const [k, x] of Object.entries(v)) {
    if (k === 'cps') continue;
    if (!(CP_STYLE_KEYS as readonly string[]).includes(k) || !style_ok(k, x)) wrong();
  }
  if (v.cps === undefined) return v;
  if (!is_object(v.cps)) return wrong();
  for (const [i, style] of Object.entries(v.cps)) {
    if (!/^\d+$/.test(i) || Number(i) >= cp_count || !is_object(style)) wrong();
    for (const [k, x] of Object.entries(style as Record<string, unknown>))
      if (!(POINT_STYLE_KEYS as readonly string[]).includes(k) || !point_style_ok(k, x)) wrong();
  }
  return v;
}

// create_map/raster.py strips the "<md5>-" prefix to get the layer name
async function get_layers(tfd: TopoFormData, key: string) {
  const layers: string[] = [];
  for (const file of tfd.fd.getAll(key)) {
    if (!file || !(file instanceof File)) throw new Error(`Napačna datoteka za reambulacijo`);
    if (file.name.includes('/') || file.name.includes('\\')) throw new Error(`Napačno ime datoteke za reambulacijo`);
    layers.push(await tfd.add_upload(file, (hash) => `${hash}-${file.name}`));
  }
  return layers;
}

export class MapCreateRequest extends MapBaseRequest {
  target_scale: number;
  edge_wgs84: boolean;
  layout: Layout;
  box_corner: BoxCorner;
  mag_north: boolean;
  naslov1: string;
  naslov2: string;
  dodatno: string;
  slikal: PathLike;
  slikad: PathLike;
  reambulation_layers: string[];
  control_points: ControlPointsConfig;
  dmv125_folder: PathLike;
  regenerate: boolean;
  // Left unset on single sheet maps, so their ids stay what they were
  cp_range?: [number, number];
  sheet_label?: false;
  extra_sheets?: Record<string, unknown>[];

  private constructor(tfd: TopoFormData, regenerate: boolean) {
    // Regenerating an expired map keeps its area and points as they were, older maps allowed them anywhere
    super('create_map', tfd, !regenerate);
    this.regenerate = regenerate;
    this.target_scale = tfd.get_number('target_scale');
    if (!Number.isInteger(this.target_scale) || this.target_scale < 1000 || this.target_scale > 100000)
      throw new Error('Merilo mora biti celo število med 1:1000 in 1:100000');
    this.naslov1 = tfd.get('naslov1');
    this.naslov2 = tfd.get('naslov2');
    this.dodatno = tfd.get('dodatno');
    this.edge_wgs84 = tfd.get('edge_wgs84') === 'true';
    this.layout = get_layout(tfd);
    this.box_corner = tfd.get('box_corner') as BoxCorner;
    if (!['nw', 'ne', 'sw', 'se'].includes(this.box_corner)) throw new Error('Napačen kot za oznake');
    this.mag_north = tfd.get('mag_north') === 'true';
    this.slikal = ''
    this.slikad = ''
    this.reambulation_layers = []
    const control_points = tfd.get('control_points');
    try {
      this.control_points = JSON.parse(control_points);
    } catch (error) {
      throw new Error('Kontrolne točke niso v pravilni obliki (JSON)');
    }
    if (!Array.isArray(this.control_points.cps)) throw new Error('Kontrolne točke niso v pravilni obliki (JSON)');
    // Same limits as create_map/dto.py: each point costs a report preview, far-off points only cost tile downloads
    if (this.control_points.cps.length > 100) throw new Error('Preveč kontrolnih točk (max 100)');
    if (this.control_points.cps.some((cp) => cp.name && cp.name.length > MAX_CP_NAME)) throw new Error(`Ime kontrolne točke je predolgo (max ${MAX_CP_NAME} znakov)`);
    check_points(this.control_points as unknown as Record<string, unknown>);
    this.dmv125_folder = DMV125_FOLDER;
  }

  public static async validate(fd: FormData, regenerate = false) {
    let tfd = new TopoFormData(fd)
    const validated = new MapCreateRequest(tfd, regenerate);
    validated.slikal = await tfd.get_file('slikal');
    validated.slikad = await tfd.get_file('slikad');
    validated.reambulation_layers = await get_layers(tfd, 'reambulation_layers');
    const cp_count = validated.control_points.cps.length;
    if (fd.has('cp_range')) validated.cp_range = parse_range(parse_json(tfd.get('cp_range')), cp_count);
    if (fd.has('sheet_label') && tfd.get('sheet_label') === 'false') validated.sheet_label = false;

    // Each sheet after the first is checked as a full request: sheet 1's form with the sheet's values over it
    const sheets: MapCreateRequest[] = [validated];
    if (fd.has('extra_sheets')) {
      const extra = parse_json(tfd.get('extra_sheets'));
      if (!Array.isArray(extra) || extra.length > MAX_SHEETS - 1) throw new Error(`Listi so napačni (največ ${MAX_SHEETS})`);
      validated.extra_sheets = [];
      for (const [i, o] of extra.entries()) {
        if (typeof o !== 'object' || o === null || Array.isArray(o)) throw new Error('List je napačen');
        const allowed: string[] = [...SHEET_KEYS, ...SHEET_FILE_KEYS, 'control_points', 'cp_range'];
        const wrong = Object.keys(o).find((k) => !allowed.includes(k));
        if (wrong) throw new Error(`Nastavitve ${wrong} ni mogoče spremeniti na listu`);
        const sfd = new FormData();
        for (const [k, v] of fd) if (!k.startsWith('extra_sheets') && k !== 'cp_range') sfd.append(k, v);
        for (const k of SHEET_KEYS) if (k in o) sfd.set(k, String(o[k]));
        const sheet = new MapCreateRequest(new TopoFormData(sfd), regenerate);
        const out: Record<string, unknown> = {};
        for (const k of SHEET_KEYS) if (k in o) out[k] = sheet[k];
        if ('raster_type' in o) out.raster_source = sheet.raster_source;
        for (const k of ['slikal', 'slikad'] as const) {
          if (k in o) {
            out[k] = await tfd.get_file(`extra_sheets.${i}.${k}`);
            sheet[k] = out[k] as PathLike;
          } else {
            sheet[k] = validated[k];
          }
        }
        if ('reambulation_layers' in o) out.reambulation_layers = await get_layers(tfd, `extra_sheets.${i}.reambulation_layers`);
        if ('control_points' in o) out.control_points = check_sheet_points(o.control_points, cp_count);
        if ('cp_range' in o) out.cp_range = parse_range(o.cp_range, cp_count);
        validated.extra_sheets.push(out);
        sheets.push(sheet);
      }
    }
    if (!regenerate) {
      for (const s of sheets) {
        const { max_title, max_dodatno } = markings_char_limits(
          s,
          s.map_size_w_m,
          s.map_size_h_m,
          Number(Boolean(s.slikal)) + Number(Boolean(s.slikad))
        );
        // The limits are typical lengths, longer text is drawn smaller
        if (s.naslov1.length > 2 * max_title) throw new Error(`Naslov (1) je predolg (max ${2 * max_title} znakov)`);
        if (s.naslov2.length > 2 * max_title) throw new Error(`Naslov (2) je predolg (max ${2 * max_title} znakov)`);
        if (s.dodatno.length > 2 * max_dodatno) throw new Error(`Dodatna vrstica je predolga (max ${2 * max_dodatno} znakov)`);
      }
    }
    // Same 500 m slack as create_map/dto.py: far-off points only cost report previews and tile downloads
    const near = (cp: { e: number; n: number }, s: MapCreateRequest) =>
      cp.e >= s.map_w - 500 && cp.e <= s.map_e + 500 && cp.n >= s.map_s - 500 && cp.n <= s.map_n + 500;
    for (const cp of validated.control_points.cps)
      if (!regenerate && !sheets.some((s) => near(cp, s))) throw new Error(sheets.length > 1 ? 'Kontrolna točka je izven območja vseh listov karte' : 'Kontrolna točka je izven območja karte');
    validated.#uploads = tfd.uploads;

    validated.id = get_request_id(validated);
    return validated;
  }

  // Uploads are only written after the cache and rate limit checks, each request into its own folder, so concurrent
  // requests with the same logo don't delete each other's files and rejected requests leave nothing behind
  #uploads = new Map<string, Uint8Array>();
  #upload_dir = '';

  async write_uploads() {
    if (this.#uploads.size === 0) return;
    this.#upload_dir = `${TEMP_FOLDER}/uploads/${randomUUID()}`;
    await fs.promises.mkdir(this.#upload_dir, { recursive: true });
    const moved = (p: string) => (p ? `${this.#upload_dir}/${path.basename(p)}` : p);
    for (const [p, data] of this.#uploads) await fs.promises.writeFile(moved(p), data);
    this.slikal = moved(this.slikal as string);
    this.slikad = moved(this.slikad as string);
    this.reambulation_layers = this.reambulation_layers.map(moved);
    for (const o of this.extra_sheets ?? []) {
      for (const k of ['slikal', 'slikad']) if (typeof o[k] === 'string') o[k] = moved(o[k] as string);
      if (Array.isArray(o.reambulation_layers)) o.reambulation_layers = o.reambulation_layers.map(moved);
    }
  }

  async remove_uploads() {
    if (this.#upload_dir) await fs.promises.rm(this.#upload_dir, { recursive: true, force: true });
  }
}
