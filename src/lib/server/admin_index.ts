import fs from 'node:fs/promises';
import type { Stats } from 'node:fs';
import pLimit from 'p-limit';
import { TEMP_FOLDER } from '$env/static/private';
import type { AdminMapEntry, AdminSheet } from '$lib/types';

// Each job updates its own entry (update_index); a full rebuild every night, after the cache pruning
// (hooks.server.ts), catches what jobs don't report, like pruned PDFs and the cache folder sizes. A cold full scan of ~5000 map folders
// takes ~70 s on the prod HDD, so the index is saved to INDEX_FILE and a restart only reloads it.
const MAPS_DIR = `${TEMP_FOLDER}/maps`;
const ERRORS_DIR = `${TEMP_FOLDER}/errors`;
const INDEX_FILE = `${TEMP_FOLDER}/admin_index.json`;
const INDEX_VERSION = 2; // Raised when the entry fields change, a saved index of another version is rebuilt
const CACHE_DIRS = ['raster', 'tiles', 'map_previews', 'reambulations', 'uploads', 'errors'];
const DAY_MS = 86_400_000;

type Fields = ReturnType<typeof from_request>;
type ScannedMap = { created: number; bytes: number; pdf: boolean; report: boolean; fields?: Fields };
type ScannedError = { created: number; error: NonNullable<AdminMapEntry['error']>; fields: Fields };

let maps = new Map<string, ScannedMap>();
let errors = new Map<string, ScannedError>();
let cache_bytes: Record<string, number> = {};
let rebuilt_at = 0;
let rebuilding: Promise<void> | undefined;
const touched = new Set<string>(); // Updated during a rebuild, scanned again after it
let save_timer: ReturnType<typeof setTimeout> | undefined;

const restored = fs
  .readFile(INDEX_FILE, 'utf8')
  .then((text) => {
    const saved = JSON.parse(text);
    if (saved.version !== INDEX_VERSION) return;
    maps = new Map(saved.maps);
    errors = new Map(saved.errors);
    cache_bytes = saved.cache_bytes;
    rebuilt_at = saved.rebuilt_at;
  })
  .catch(() => {}); // First start, or unreadable or corrupt: rebuilt at start

const num = (v: unknown) => Number(v ?? 0) || 0;
const created = (st: Stats) => st.birthtimeMs || st.mtimeMs; // sshfs has no birth time

// conf.json of a map or the stored request of a failed one; older ones miss fields
// eslint-disable-next-line @typescript-eslint/no-explicit-any
function from_request(r: any) {
  const cp = typeof r.control_points === 'string' ? JSON.parse(r.control_points) : r.control_points;
  const extra = typeof r.extra_sheets === 'string' ? JSON.parse(r.extra_sheets) : r.extra_sheets;
  // A later sheet keeps only what it changes, every sheet draws all points unless it has its own cp_range
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const all = [r, ...(Array.isArray(extra) ? extra : []).map((o: any) => ({ ...r, cp_range: undefined, ...o }))];
  const sheets: AdminSheet[] = all.map((s) => ({
    bbox: s.map_w === undefined ? undefined : [num(s.map_w), num(s.map_s), num(s.map_e), num(s.map_n)],
    raster: s.raster_type ?? '',
    scale: num(s.target_scale),
    size_w_m: num(s.map_size_w_m),
    size_h_m: num(s.map_size_h_m),
    pas_mix: num(s.pas_mix),
    cp_range: s.cp_range
  }));
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const { cp_range, ...first } = sheets[0];
  return {
    kind: r.request_type ?? 'create_map',
    title: [r.naslov1, r.naslov2].filter(Boolean).join(' – '),
    note: r.dodatno ?? '',
    ...first,
    sheets,
    cps: cp?.cps?.length ?? 0,
    cp_report: !!cp?.cp_report,
    // An option counts when any sheet uses it
    reambulation: Math.max(...all.map((s) => (s.reambulation_layers ?? s.reamulation_layers ?? []).length)), // typo in older maps
    pas_mix: Math.max(...sheets.map((s) => s.pas_mix)),
    mag_north: all.some((s) => !!s.mag_north),
    images: all.some((s) => !!(s.slikal || s.slikad)),
    full_page: all.some((s) => s.layout === 'full_page')
  };
}

// One stat at a time, so a scan never fills libuv's 4 threads that the requests need too
async function file_sizes(dir: string) {
  const files = (await fs.readdir(dir, { recursive: true, withFileTypes: true })).filter((f) => f.isFile());
  let bytes = 0;
  for (const f of files) bytes += await fs.stat(`${f.parentPath}/${f.name}`).then((s) => s.size, () => 0); // Pruned meanwhile
  return { files, bytes };
}

async function scan_map(id: string, st: Stats): Promise<ScannedMap> {
  const dir = `${MAPS_DIR}/${id}`;
  const { files, bytes } = await file_sizes(dir);
  const top = new Set(files.filter((f) => f.parentPath === dir).map((f) => f.name));
  const fields = top.has('conf.json') ? from_request(JSON.parse(await fs.readFile(`${dir}/conf.json`, 'utf8'))) : undefined;
  return { created: created(st), bytes, pdf: top.has('map.pdf'), report: top.has('cp_report.pdf'), fields };
}

async function scan_error(id: string, st: Stats): Promise<ScannedError> {
  const json = JSON.parse(await fs.readFile(`${ERRORS_DIR}/${id}.json`, 'utf8'));
  if (json.args) {
    // Older format: the error itself, with the request as command line arguments
    const req: Record<string, string> = {};
    json.args.forEach((a: string, i: number) => {
      if (a.startsWith('--')) req[a.slice(2)] = json.args[i + 1];
    });
    const error = { type: json.type ?? '', message: json.error ?? '', time: json.timestamp ?? '' };
    return { created: created(st), error, fields: from_request(req) };
  }
  // The request JSON, with "<iso time> <type>: <message>" and the traceback in the .log next to it
  const log = await fs.readFile(`${ERRORS_DIR}/${id}.log`, 'utf8').catch(() => '');
  const m = log.match(/^(\S+) (\w+): (.*)/);
  const error = { type: m?.[2] ?? '', message: m?.[3] ?? '', time: m?.[1] ?? '' };
  return { created: created(st), error, fields: from_request(json) };
}

const optional = <T>(p: Promise<T>) => p.catch(() => undefined);

// Missing files give no entry; a half written one is read again by the next update or rebuild
async function scan_id(id: string) {
  const map = await optional(fs.stat(`${MAPS_DIR}/${id}`).then((st) => scan_map(id, st)));
  const error = await optional(fs.stat(`${ERRORS_DIR}/${id}.json`).then((st) => scan_error(id, st)));
  return { map, error };
}

function put(id: string, { map, error }: Awaited<ReturnType<typeof scan_id>>) {
  if (map) maps.set(id, map);
  else maps.delete(id);
  if (error) errors.set(id, error);
  else errors.delete(id);
}

// Coalesces the writes of jobs that finish close together
function save() {
  save_timer ??= setTimeout(() => {
    save_timer = undefined;
    const data = JSON.stringify({ version: INDEX_VERSION, maps: [...maps], errors: [...errors], cache_bytes, rebuilt_at });
    // A failed write (disk full) must not reject unhandled, that exits the server
    fs.writeFile(`${INDEX_FILE}.part`, data)
      .then(() => fs.rename(`${INDEX_FILE}.part`, INDEX_FILE))
      .catch((e) => console.error('Admin index save', e));
  }, 10_000);
}

// Called when a job (map, preview or reambulation) ends, successful or not
export async function update_index(id: string) {
  await restored;
  if (rebuilding) touched.add(id);
  put(id, await scan_id(id));
  save();
}

async function rebuild() {
  await restored;
  const [map_ids, error_files] = await Promise.all([fs.readdir(MAPS_DIR), fs.readdir(ERRORS_DIR).catch(() => [])]);
  const ids = new Set([...map_ids, ...error_files.filter((f) => f.endsWith('.json')).map((f) => f.slice(0, -5))]);
  const next_maps = new Map<string, ScannedMap>();
  const next_errors = new Map<string, ScannedError>();
  const limit = pLimit(2); // Leaves libuv threads for the requests, a full HDD queue made them wait ~20 s
  await Promise.all(
    [...ids].map((id) => limit(async () => {
      const { map, error } = await scan_id(id);
      if (map) next_maps.set(id, map);
      if (error) next_errors.set(id, error);
    }))
  );
  const sizes: Record<string, number> = {};
  for (const d of CACHE_DIRS) sizes[d] = await file_sizes(`${TEMP_FOLDER}/${d}`).then((s) => s.bytes, () => 0);
  cache_bytes = sizes;
  maps = next_maps;
  errors = next_errors;
  for (const id of touched) put(id, await scan_id(id));
  touched.clear();
  rebuilt_at = Date.now();
  save();
}

export function rebuild_index() {
  rebuilding ??= rebuild().finally(() => (rebuilding = undefined));
  return rebuilding;
}

// At server start: rebuild now when there is no saved index or the last rebuild was missed
export async function start_index() {
  await restored;
  if (Date.now() - rebuilt_at > DAY_MS) await rebuild_index();
}

export async function get_index() {
  await restored;
  if (!rebuilt_at) await rebuild_index();

  const entries: AdminMapEntry[] = [];
  for (const [id, m] of maps) {
    const e = errors.get(id);
    const fields = m.fields ?? e?.fields ?? from_request({});
    const status = m.fields ? (m.pdf ? 'ok' : 'expired') : e ? 'error' : 'incomplete';
    entries.push({ id, created: m.created, status, bytes: m.bytes, error: e?.error, ...fields, cp_report: m.report });
  }
  for (const [id, e] of errors) {
    if (!maps.has(id)) entries.push({ id, created: e.created, status: 'error', bytes: 0, error: e.error, ...e.fields });
  }
  entries.sort((a, b) => b.created - a.created);
  const maps_bytes = entries.reduce((sum, e) => sum + e.bytes, 0);
  return { entries, cache_bytes: { maps: maps_bytes, ...cache_bytes }, rebuilt_at };
}
