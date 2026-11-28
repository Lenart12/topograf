
// Markings in a footer below the map, or in a box over a map that fills the page
export type Layout = 'footer' | 'full_page';
export type BoxCorner = 'nw' | 'ne' | 'sw' | 'se';

export type RasterType = 'dtk50' | 'dtk25' | 'dtk10' | 'dtk5' | 'pas' | 'pof' | 'osm' | 'otm' | '';

export type ControlPointOptions = {
  // northing in meters (D96/TM)
  n: number;
  // easting in meters (D96/TM)
  e: number;
  // name of the control point (or undefined for automatic point names "START"->"KT1"->"KT2"->"CILJ")
  name: string | undefined;
  // type
  kind: 'circle' | 'triangle' | 'directed_triangle' | 'finish' | 'dot' | 'skip' | 'point';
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
}

function FormatMapBaseRequest(c: CreateMapBaseRequest) {
  const fd = new FormData();
  fd.append('map_w', String(c.map_w));
  fd.append('map_s', String(c.map_s));
  fd.append('map_e', String(c.map_e));
  fd.append('map_n', String(c.map_n));
  fd.append('epsg', c.epsg);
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
  // Removed debug statement to avoid accidental output in production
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
  return fd;
}