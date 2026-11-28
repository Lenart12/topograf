import { TEMP_FOLDER, DTK25_FOLDER, DTK50_FOLDER, DTK10_FOLDER, DTK5_FOLDER, DMV125_FOLDER } from "$env/static/private";
import fs from "node:fs";
import { TopoFormData, get_request_id } from "./validation_util";
import type { PathLike } from "node:fs";
import type { RasterType, ControlPointsConfig, Layout, BoxCorner } from "./dto"
import path from "node:path";
import { randomUUID } from "node:crypto";
import { booleanContains } from "@turf/boolean-contains";
import proj4 from "$lib/proj";
import { dtk50_pages_border } from "$lib/dtk50_borders";

export type RequestType = 'map_preview' | 'create_map' | 'map_reambulation';

// Same check as the map selector (CoordSelector), for any raster layer; GeoJSON wants [lng, lat] and a closed ring
const dtk50_border = {
  type: 'Polygon' as const,
  coordinates: [[...dtk50_pages_border, dtk50_pages_border[0]].map(([lat, lng]) => [lng, lat])]
};
function inside_dtk50(w: number, s: number, e: number, n: number) {
  const corners = [[w, s], [e, s], [e, n], [w, n], [w, s]].map((p) => proj4('EPSG:3794', 'EPSG:4326', p));
  return booleanContains(dtk50_border, { type: 'Polygon', coordinates: [corners] });
}

class MapBaseRequest {
  id: string = '';

  request_type: RequestType;
  map_w: number;
  map_s: number;
  map_e: number;
  map_n: number;
  epsg: string;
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
    if (!/^EPSG:\d+$|^Brez$/.test(this.epsg)) throw new Error('Koordinatni sistem je napačen (EPSG:xxxx ali Brez)');
    this.raster_type = fd.get('raster_type') as RasterType;
    this.zoom_adjust = fd.get_number('zoom_adjust');
    if (![-1, 0, 1].includes(this.zoom_adjust)) throw new Error('Zoom adjust je napačen (-1, 0 ali 1)');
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
    if (this.map_size_w_m > 1) throw new Error('Velikost karte je prevelika (širina, max 100 cm)');
    if (this.map_size_h_m > 1) throw new Error('Velikost karte je prevelika (višina, max 100 cm)');
    if (this.map_size_w_m < 0.14) throw new Error('Velikost karte je premajhna (širina, min 14 cm)'); // Narrower footers overlap
    if (this.map_size_h_m < 0.1) throw new Error('Velikost karte je premajhna (višina, min 10 cm)');
    this.output_folder = TEMP_FOLDER;
    if (!fs.existsSync(this.output_folder)) fs.mkdirSync(this.output_folder, { recursive: true });
  }
}

function get_layout(fd: TopoFormData) {
  const layout = fd.get('layout') as Layout;
  if (!['footer', 'full_page'].includes(layout)) throw new Error('Napačna postavitev oznak');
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

  private constructor(tfd: TopoFormData, regenerate: boolean) {
    // Regenerating an expired map keeps its area and points as they were, older maps allowed them anywhere
    super('create_map', tfd, !regenerate);
    this.regenerate = regenerate;
    this.target_scale = tfd.get_number('target_scale');
    if (!Number.isInteger(this.target_scale) || this.target_scale < 1000 || this.target_scale > 100000)
      throw new Error('Merilo mora biti celo število med 1:1000 in 1:100000');
    this.naslov1 = tfd.get('naslov1');
    if (this.naslov1.length > 30) throw new Error('Naslov (1) je predolg (max 30 znakov)');
    this.naslov2 = tfd.get('naslov2');
    if (this.naslov2.length > 30) throw new Error('Naslov (2) je predolg (max 30 znakov)');
    this.dodatno = tfd.get('dodatno');
    if (this.dodatno.length > 70) throw new Error('Dodatna vrstica je predolga (max 70 znakov)');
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
    for (const cp of this.control_points.cps) {
      if (!regenerate && !(cp.e >= this.map_w - 500 && cp.e <= this.map_e + 500 && cp.n >= this.map_s - 500 && cp.n <= this.map_n + 500))
        throw new Error('Kontrolna točka je izven območja karte');
    }
    this.dmv125_folder = DMV125_FOLDER;
  }

  public static async validate(fd: FormData, regenerate = false) {
    let tfd = new TopoFormData(fd)
    const validated = new MapCreateRequest(tfd, regenerate);
    validated.slikal = await tfd.get_file('slikal');
    validated.slikad = await tfd.get_file('slikad');
    for (const file of fd.getAll('reambulation_layers')) {
      if (!file || !(file instanceof File)) throw new Error(`Napačna datoteka za reambulacijo`);
      if (file.name.includes('/') || file.name.includes('\\')) throw new Error(`Napačno ime datoteke za reambulacijo`);
      // create_map/raster.py strips the "<md5>-" prefix to get the layer name
      validated.reambulation_layers.push(await tfd.add_upload(file, (hash) => `${hash}-${file.name}`));
    }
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
  }

  async remove_uploads() {
    if (this.#upload_dir) await fs.promises.rm(this.#upload_dir, { recursive: true, force: true });
  }
}
