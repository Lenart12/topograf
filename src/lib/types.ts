import type { MapOptions } from 'leaflet';
import type { ControlPointOptions } from './api/dto';

// conf.json of a created map, older maps may miss the optional fields
export type CreatedMapConf = {
  map_size_w_m: number;
  map_size_h_m: number;
  map_w: number;
  map_s: number;
  map_e: number;
  map_n: number;
  target_scale: number;
  naslov1: string;
  naslov2: string;
  dodatno: string;
  epsg: string;
  grid_step?: number;
  edge_wgs84: boolean;
  layout?: 'footer' | 'full_page';
  box_corner?: 'nw' | 'ne' | 'sw' | 'se';
  mag_north?: boolean;
  sheet_label?: boolean;
  raster_type?: string;
  pas_mix?: number;
  control_points?: { cps: ControlPointOptions[] };
  slikal: string | null;
  slikad: string | null;
  map_id: string;
  id: string;
  cp_range?: [number, number];
  // Sheets after the first, each only with what it changes (see create_map/dto.py SheetOverride)
  extra_sheets?: Partial<Omit<CreatedMapConf, 'extra_sheets'>>[];
};

export type GetMapOptions = (L: typeof import('leaflet')) => MapOptions;

export type { ControlPoint } from './control_points';

// One map or failed request in the admin index
export type AdminSheet = {
  bbox?: [number, number, number, number]; // D96/TM w, s, e, n
  raster: string;
  scale: number;
  size_w_m: number;
  size_h_m: number;
  pas_mix: number;
  cp_range?: [number, number]; // the points it draws, all when unset
};

export type AdminMapEntry = {
  id: string;
  created: number; // ms since epoch
  kind: string; // request type: create_map, map_preview or map_reambulation
  status: 'ok' | 'expired' | 'incomplete' | 'error';
  title: string;
  note: string;
  bbox?: [number, number, number, number]; // D96/TM w, s, e, n
  raster: string;
  scale: number;
  size_w_m: number;
  size_h_m: number;
  cps: number;
  sheets: AdminSheet[]; // Sheet 1 first; bbox, raster, scale and size above are sheet 1's
  cp_report: boolean;
  reambulation: number;
  pas_mix: number;
  mag_north: boolean;
  images: boolean;
  full_page: boolean;
  bytes: number;
  error?: { type: string; message: string; time: string };
};
