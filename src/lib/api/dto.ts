
// Markings in a footer below the map, or in a box over a map that fills the page
export type Layout = 'footer' | 'full_page';
export type BoxCorner = 'nw' | 'ne' | 'sw' | 'se';

// Grids the form offers. Same as GRID_EPSGS in create_map/dto.py
export const GRID_EPSGS = ['EPSG:3794', 'EPSG:3912', 'EPSG:8687', 'EPSG:32633', 'Brez'];
// Grid line spacings in metres. Same as GRID_STEPS in create_map/dto.py
export const GRID_STEPS = [500, 1000, 2000];
export const grid_step_name = (m: number) => (m < 1000 ? `${m} m` : `${m / 1000} km`);

export type RasterType = 'dtk50' | 'dtk25' | 'dtk10' | 'dtk5' | 'pas' | 'pof' | 'osm' | 'otm' | '';

export type ControlPointOptions = {
  // northing in meters (D96/TM)
  n: number;
  // easting in meters (D96/TM)
  e: number;
  // name of the control point (or undefined for automatic point names "START"->"KT1"->"KT2"->"FINISH")
  name: string | undefined;
  // type
  kind: (typeof CP_KINDS)[number];
  // color
  color: string;
  // line color
  color_line: string;
  // connection to the next point
  connect_next: boolean;
}

export type ControlPointFont = 'sans' | 'serif'; // font type for the control point name (Times New Roman or Arial)

export type ControlPointsConfig = {
  // size of the control point in meters
  cp_size: number;
  // add a drop shadow to the control point name
  cp_name_shadow: boolean
  // dot in the centre of circles, triangles and the finish
  cp_center_dot: boolean;
  // offset of the start of the line between the control points
  cp_line_start_offset: number;
  // font type for the control point name (Times New Roman or Arial)
  cp_font: ControlPointFont;
  // separate PDF with coordinates, previews and the timeline of the points
  cp_report: boolean;
  // array of control points
  cps: ControlPointOptions[];
  // control point bounds (for restoring from json file)
  bounds?: [number, number, number, number];
}

export interface CreateMapBaseRequest {
  map_w: number;
  map_s: number;
  map_e: number;
  map_n: number;
  epsg: string;
  grid_step: number;
  raster_type: RasterType;
  zoom_adjust: number;
  // strength in % of the lidar hillshade (PAS) multiplied over the base layer
  pas_mix: number;
  map_size_w_m: number;
  map_size_h_m: number;
}

export interface CreateMapReambulationRequest extends CreateMapBaseRequest { }
export interface CreateMapPreviewRequest extends CreateMapBaseRequest {
  edge_wgs84: boolean;
  layout: Layout;
}
export interface CreateMapCreateRequest extends CreateMapBaseRequest {
  target_scale: number;
  edge_wgs84: boolean;
  layout: Layout;
  box_corner: BoxCorner;
  mag_north: boolean;
  naslov1: string;
  naslov2: string;
  dodatno: string;
  slikal?: File
  slikad?: File
  reambulation_layers?: FileList
  control_points: string; // ControlPointsConfig as JSON string
  cp_range?: [number, number]; // the points this sheet draws (first, last index), all when unset
  sheet_label?: false; // no "List k/n" on the sheets, sent only then so other maps keep their ids
  // Sheets after the first: what each changes (JSON) and its files under extra_sheets.<i>.<key>
  extra_sheets?: { json: string; files: [string, File][] };
}

// What a sheet after the first can change, the rest is sheet 1's (create_map/dto.py SheetOverride)
export const SHEET_KEYS = [
  'map_w', 'map_s', 'map_e', 'map_n', 'map_size_w_m', 'map_size_h_m', 'epsg', 'grid_step', 'raster_type', 'zoom_adjust', 'pas_mix',
  'target_scale', 'edge_wgs84', 'layout', 'box_corner', 'mag_north', 'naslov1', 'naslov2', 'dodatno'
] as const;
// Present in a sheet's JSON when the sheet has its own, the files follow under extra_sheets.<i>.<key>
export const SHEET_FILE_KEYS = ['slikal', 'slikad', 'reambulation_layers'] as const;
export const CP_STYLE_KEYS = ['cp_size', 'cp_name_shadow', 'cp_center_dot', 'cp_line_start_offset', 'cp_font'] as const;
export const MAX_CP_NAME = 30;
// Largest paper, A2 either way round, long and short side in cm. Same as MAX_PAPER_M in create_map/dto.py
export const MAX_PAPER_CM = [59.4, 42] as const;
export const CP_KINDS = ['circle', 'triangle', 'directed_triangle', 'finish', 'dot', 'skip', 'point'] as const;
// A point's look, by its index in control_points.cps; its position is the same on every sheet
export const POINT_STYLE_KEYS = ['name', 'kind', 'color', 'color_line', 'connect_next'] as const;

// What a sheet changes of sheet 1's points: the style keys, and the point keys by point index
export type PointsDiff = Partial<Pick<ControlPointsConfig, (typeof CP_STYLE_KEYS)[number]>> & {
  cps?: Record<number, Partial<ControlPointOptions>>;
};
export function points_merge<T extends { cps: ControlPointOptions[] }>(a: T, d: PointsDiff = {}): T {
  return { ...a, ...d, cps: a.cps.map((p, i) => ({ ...p, ...d.cps?.[i] })) };
}

// Every sheet in full, like create_map/dto.py sheets(): sheet 1, then each later sheet's changes over it. A sheet's
// points are sheet 1's restyled by index, its point range is its own
export function expand_sheets<T extends { control_points?: { cps: ControlPointOptions[] }; cp_range?: [number, number]; extra_sheets?: object[] }>(conf: T): T[] {
  return [conf, ...(conf.extra_sheets ?? []).map((o) => {
    const d = o as Partial<T> & { control_points?: PointsDiff };
    return {
      ...conf,
      ...d,
      control_points: conf.control_points && points_merge(conf.control_points, d.control_points),
      cp_range: d.cp_range
    };
  })];
}

function FormatMapBaseRequest(c: CreateMapBaseRequest) {
  const fd = new FormData();
  fd.append('map_w', String(c.map_w));
  fd.append('map_s', String(c.map_s));
  fd.append('map_e', String(c.map_e));
  fd.append('map_n', String(c.map_n));
  fd.append('epsg', c.epsg);
  fd.append('grid_step', String(c.grid_step));
  fd.append('raster_type', c.raster_type);
  fd.append('zoom_adjust', String(c.zoom_adjust));
  fd.append('pas_mix', String(c.pas_mix));
  fd.append('map_size_w_m', String(c.map_size_w_m));
  fd.append('map_size_h_m', String(c.map_size_h_m));
  return fd;
}

export function FormatMapReambulationRequest(c: CreateMapReambulationRequest) {
  return FormatMapBaseRequest(c);
}

export function FormatMapPreviewRequest(c: CreateMapPreviewRequest) {
  const fd = FormatMapBaseRequest(c);
  fd.append('edge_wgs84', String(c.edge_wgs84));
  fd.append('layout', c.layout);
  return fd;
}

export function FormatMapCreateRequest(c: CreateMapCreateRequest) {
  const fd = FormatMapBaseRequest(c);
  fd.append('target_scale', String(c.target_scale));
  fd.append('edge_wgs84', String(c.edge_wgs84));
  fd.append('layout', c.layout);
  fd.append('box_corner', c.box_corner);
  fd.append('mag_north', String(c.mag_north));
  fd.append('naslov1', c.naslov1);
  fd.append('naslov2', c.naslov2);
  fd.append('dodatno', c.dodatno);
  if (c.slikal) fd.append('slikal', c.slikal);
  if (c.slikad) fd.append('slikad', c.slikad);
  if (c.reambulation_layers) {
    for (const file of c.reambulation_layers) {
      fd.append('reambulation_layers', file);
    }
  }
  fd.append('control_points', c.control_points);
  if (c.cp_range) fd.append('cp_range', JSON.stringify(c.cp_range));
  if (c.sheet_label === false) fd.append('sheet_label', 'false');
  if (c.extra_sheets) {
    fd.append('extra_sheets', c.extra_sheets.json);
    for (const [key, file] of c.extra_sheets.files) fd.append(key, file);
  }
  return fd;
}

// POSTs a request with a new progress id of the client's own, given to on_id first so a RequestProgressBar follows it
export function fetch_with_progress(url: string, body: FormData, on_id: (id: string) => void) {
  const id = crypto.randomUUID().replaceAll('-', '');
  on_id(id);
  return fetch(`${url}?progress=${id}`, { method: 'POST', body });
}
