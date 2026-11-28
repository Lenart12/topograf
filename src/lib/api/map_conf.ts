import fs from 'node:fs';
import path from 'node:path';

const input_path = (map_dir: string, name: string) => `${map_dir}/inputs/${path.basename(name)}`;
const layer_names = (conf: Record<string, any>): string[] =>
  conf.reambulation_layers ?? conf.reamulation_layers ?? []; // Misspelled in older maps

// Uploads are kept in inputs/ since Nov 2026, older maps lost them; regenerating goes on without these
export function lost_inputs(conf: Record<string, any>, map_dir: string) {
  const lost: string[] = [];
  if (conf.slikal && !fs.existsSync(input_path(map_dir, conf.slikal))) lost.push('leva slika');
  if (conf.slikad && !fs.existsSync(input_path(map_dir, conf.slikad))) lost.push('desna slika');
  if (layer_names(conf).some((l) => !fs.existsSync(input_path(map_dir, l))))
    lost.push('reambulacijski sloji');
  return lost;
}

// Turns a stored conf.json (any version since the first maps) back into the form a new map request sends,
// so regenerating goes through the same validation
export async function conf_to_form(conf: Record<string, any>, map_dir: string) {
  const fd = new FormData();
  const cp = conf.control_points ?? {};

  const values: Record<string, unknown> = {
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
    naslov1: conf.naslov1 ?? '',
    naslov2: conf.naslov2 ?? '',
    dodatno: conf.dodatno ?? '',
    control_points: JSON.stringify({
      cp_size: cp.cp_size ?? 0.003,
      // Defaults are what maps were drawn with before these options existed
      cp_name_shadow: cp.cp_name_shadow ?? true,
      cp_center_dot: cp.cp_center_dot ?? false,
      cp_line_start_offset: cp.cp_line_start_offset ?? 0,
      cp_font: cp.cp_font ?? 'serif',
      cp_report: cp.cp_report ?? true,
      // x, y are drawing positions the generator stored with each point
      cps: (cp.cps ?? []).map(({ x, y, ...options }: Record<string, unknown>) => options),
      bounds: cp.bounds
    })
  };
  for (const [key, value] of Object.entries(values)) fd.append(key, String(value));

  const input = async (name: string, file_name = path.basename(name)) => {
    if (!name || !fs.existsSync(input_path(map_dir, name))) return undefined;
    return new File([await fs.promises.readFile(input_path(map_dir, name))], file_name);
  };
  for (const key of ['slikal', 'slikad']) {
    const file = await input(conf[key]);
    if (file) fd.append(key, file);
  }
  for (const layer of layer_names(conf)) {
    // Stored as "<md5>-<original name>", the generator needs the original name back
    const file = await input(layer, path.basename(layer).slice(32 + 1));
    if (file) fd.append('reambulation_layers', file);
  }

  return fd;
}
