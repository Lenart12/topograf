import fs from 'node:fs';
import path from 'node:path';
import type { ControlPointOptions } from './dto';

const input_path = (map_dir: string, name: string) => `${map_dir}/inputs/${path.basename(name)}`;
const layer_names = (conf: Record<string, any>): string[] =>
  conf.reambulation_layers ?? conf.reamulation_layers ?? []; // Misspelled in older maps
// Layers are stored as "<md5>-<original name>", older maps kept only the original name
const original_name = (layer: string) => {
  const name = path.basename(layer);
  return /^[0-9a-f]{32}-/.test(name) ? name.slice(32 + 1) : name;
};

// Uploads are kept in inputs/ since Nov 2026, older maps lost them; regenerating goes on without these
export function lost_inputs(conf: Record<string, any>, map_dir: string) {
  const lost: string[] = [];
  if (conf.slikal && !fs.existsSync(input_path(map_dir, conf.slikal))) lost.push('leva slika');
  if (conf.slikad && !fs.existsSync(input_path(map_dir, conf.slikad))) lost.push('desna slika');
  const lost_layers = layer_names(conf).filter((l) => !fs.existsSync(input_path(map_dir, l)));
  if (lost_layers.length) lost.push(`reambulacijski sloji (${lost_layers.map(original_name).join(', ')})`);
  return lost;
}

// Uploads still kept in inputs/ as [form key, stored name, original name]
export function kept_inputs(conf: Record<string, any>, map_dir: string) {
  const inputs: [string, string, string][] = [];
  for (const key of ['slikal', 'slikad'])
    if (conf[key]) inputs.push([key, path.basename(conf[key]), path.basename(conf[key])]);
  // The generator needs the original layer name back
  for (const layer of layer_names(conf))
    inputs.push(['reambulation_layers', path.basename(layer), original_name(layer)]);
  return inputs.filter(([, stored]) => fs.existsSync(input_path(map_dir, stored)));
}

// A stored conf.json (any version since the first maps) as the fields a new map request sends
export function normalize_conf(conf: Record<string, any>) {
  const cp = conf.control_points ?? {};
  return {
    map_w: conf.map_w,
    map_s: conf.map_s,
    map_e: conf.map_e,
    map_n: conf.map_n,
    epsg: conf.epsg,
    raster_type: conf.raster_type ?? 'dtk50',
    zoom_adjust: conf.zoom_adjust ?? 0, // Missing in older maps
    pas_mix: conf.pas_mix ?? 0,
    map_size_w_m: conf.map_size_w_m,
    map_size_h_m: conf.map_size_h_m,
    target_scale: conf.target_scale,
    edge_wgs84: conf.edge_wgs84 ?? true,
    layout: conf.layout ?? 'footer', // Maps before the full page layout
    box_corner: conf.box_corner ?? 'se',
    mag_north: conf.mag_north ?? false,
    naslov1: conf.naslov1 ?? '',
    naslov2: conf.naslov2 ?? '',
    dodatno: conf.dodatno ?? '',
    control_points: {
      cp_size: cp.cp_size ?? 0.003,
      // Defaults are what maps were drawn with before these options existed
      cp_name_shadow: cp.cp_name_shadow ?? true,
      cp_center_dot: cp.cp_center_dot ?? false,
      cp_line_start_offset: cp.cp_line_start_offset ?? 0,
      cp_font: cp.cp_font ?? 'serif',
      cp_report: cp.cp_report ?? true,
      // x, y are drawing positions the generator stored with each point
      cps: (cp.cps ?? []).map(({ x, y, ...options }: Record<string, unknown>) => options) as ControlPointOptions[],
      bounds: cp.bounds
    }
  };
}

// The form a new map request sends, so regenerating goes through the same validation
export async function conf_to_form(conf: Record<string, any>, map_dir: string) {
  const fd = new FormData();
  for (const [key, value] of Object.entries(normalize_conf(conf)))
    fd.append(key, key === 'control_points' ? JSON.stringify(value) : String(value));
  for (const [key, stored, name] of kept_inputs(conf, map_dir))
    fd.append(key, new File([await fs.promises.readFile(input_path(map_dir, stored))], name));
  return fd;
}
