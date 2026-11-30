import fs from 'node:fs';
import path from 'node:path';
import { TEMP_FOLDER } from '$env/static/private';
import { CP_STYLE_KEYS, POINT_STYLE_KEYS, SHEET_FILE_KEYS, SHEET_KEYS, type ControlPointOptions } from './dto';

// A map's folder, and its settings (conf.json is written last, a failed run has none)
export const map_dir = (id: string) => `${TEMP_FOLDER}/maps/${id}`;
export const has_conf = (id: string) => fs.existsSync(`${map_dir(id)}/conf.json`);
export const read_conf = async (id: string) =>
  JSON.parse(await fs.promises.readFile(`${map_dir(id)}/conf.json`, 'utf8'));

const input_path = (map_dir: string, name: string) => `${map_dir}/inputs/${path.basename(name)}`;
export const layer_names = (conf: Record<string, any>): string[] =>
  conf.reambulation_layers ?? conf.reamulation_layers ?? []; // Misspelled in older maps
// Uploads are stored as "<md5>-<original name>". Older maps kept only the layer's original name and only the logo's hash
const original_name = (layer: string) => {
  const name = path.basename(layer);
  return /^[0-9a-f]{32}-/.test(name) ? name.slice(32 + 1) : name;
};

// Sheet 1 (the conf itself) and the sheets after it, with the form key prefix of their files
const sheet_confs = (conf: Record<string, any>): [Record<string, any>, string][] => [
  [conf, ''],
  ...(conf.extra_sheets ?? []).map((o: Record<string, any>, i: number) => [o, `extra_sheets.${i}.`])
];

// Uploads are kept in inputs/ since Nov 2026, older maps lost them; regenerating goes on without these
export function lost_inputs(conf: Record<string, any>, map_dir: string) {
  const lost: string[] = [];
  sheet_confs(conf).forEach(([c], i) => {
    const sheet = i > 0 ? `list ${i + 1}: ` : '';
    if (c.slikal && !fs.existsSync(input_path(map_dir, c.slikal))) lost.push(`${sheet}leva slika`);
    if (c.slikad && !fs.existsSync(input_path(map_dir, c.slikad))) lost.push(`${sheet}desna slika`);
    const lost_layers = layer_names(c).filter((l) => !fs.existsSync(input_path(map_dir, l)));
    if (lost_layers.length) lost.push(`${sheet}reambulacijski sloji (${lost_layers.map(original_name).join(', ')})`);
  });
  return lost;
}

// Uploads still kept in inputs/ as [form key, stored name, original name]
export function kept_inputs(conf: Record<string, any>, map_dir: string) {
  const inputs: [string, string, string][] = [];
  for (const [c, prefix] of sheet_confs(conf)) {
    for (const key of ['slikal', 'slikad'])
      if (c[key]) inputs.push([prefix + key, path.basename(c[key]), original_name(c[key])]);
    // The generator needs the original layer name back, the logo's shows in the edit form
    for (const layer of layer_names(c))
      inputs.push([prefix + 'reambulation_layers', path.basename(layer), original_name(layer)]);
  }
  return inputs.filter(([, stored]) => fs.existsSync(input_path(map_dir, stored)));
}

// What a sheet after the first changes, only the keys a request may send (the server sets raster_source again)
function normalize_sheet(o: Record<string, any>) {
  const out: Record<string, any> = {};
  for (const k of [...SHEET_KEYS, ...SHEET_FILE_KEYS, 'cp_range'] as string[]) if (k in o) out[k] = o[k];
  if (o.control_points) {
    const cp: Record<string, any> = {};
    for (const k of CP_STYLE_KEYS) if (k in o.control_points) cp[k] = o.control_points[k];
    if (o.control_points.cps) {
      cp.cps = {};
      for (const [i, style] of Object.entries(o.control_points.cps as Record<string, Record<string, unknown>>)) {
        cp.cps[i] = {};
        for (const k of POINT_STYLE_KEYS) if (k in style) cp.cps[i][k] = style[k];
      }
    }
    out.control_points = cp;
  }
  return out;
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
    grid_step: conf.grid_step ?? 1000,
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
    sheet_label: conf.sheet_label ?? true,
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
    },
    cp_range: conf.cp_range as [number, number] | undefined,
    extra_sheets: (conf.extra_sheets as Record<string, any>[] | undefined)?.map(normalize_sheet)
  };
}

// The form a new map request sends, so regenerating goes through the same validation
export async function conf_to_form(conf: Record<string, any>, map_dir: string) {
  const fd = new FormData();
  for (const [key, value] of Object.entries(normalize_conf(conf)))
    if (value !== undefined) fd.append(key, typeof value === 'object' ? JSON.stringify(value) : String(value));
  for (const [key, stored, name] of kept_inputs(conf, map_dir))
    fd.append(key, new File([await fs.promises.readFile(input_path(map_dir, stored))], name));
  return fd;
}
