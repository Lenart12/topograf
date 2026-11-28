import fs from 'node:fs/promises';
import type { Stats } from 'node:fs';
import { TEMP_FOLDER } from '$env/static/private';
import type { AdminMapEntry } from '$lib/types';

// A cold scan of ~5000 map folders takes ~70 s on the prod HDD, so entries are kept in memory and in
// INDEX_FILE across restarts, requests get the last index while it refreshes in the background, and
// only folders whose mtime changed (new, regenerated, PDF pruned) are read again
const MAPS_DIR = `${TEMP_FOLDER}/maps`;
const INDEX_FILE = `${TEMP_FOLDER}/admin_index.json`;
const ERRORS_DIR = `${TEMP_FOLDER}/errors`;
const CACHE_DIRS = ['raster', 'tiles', 'map_previews', 'reambulations', 'uploads', 'errors'];
const MAX_AGE_MS = 60_000;

type Fields = ReturnType<typeof from_request>;
type ScannedMap = { mtime: number; created: number; bytes: number; pdf: boolean; report: boolean; fields?: Fields };
type ScannedError = { mtime: number; created: number; error: NonNullable<AdminMapEntry['error']>; fields: Fields };

const maps = new Map<string, ScannedMap>();
const errors = new Map<string, ScannedError>();
let cache_bytes: Record<string, number> = {};
let refreshed_at = 0;
let refreshing: Promise<void> | undefined;
let changed = false;

const restored = fs.readFile(INDEX_FILE, 'utf8').then(
  (text) => {
    const saved = JSON.parse(text);
    for (const [id, m] of saved.maps) maps.set(id, m);
    for (const [id, e] of saved.errors) errors.set(id, e);
    cache_bytes = saved.cache_bytes;
    refreshed_at = saved.refreshed_at;
  },
  () => {} // First start, or unreadable: the first request waits for a full scan
);

const num = (v: unknown) => Number(v ?? 0) || 0;
const created = (st: Stats) => st.birthtimeMs || st.mtimeMs; // sshfs has no birth time

// conf.json of a map or the stored request of a failed one; older ones miss fields
// eslint-disable-next-line @typescript-eslint/no-explicit-any
function from_request(r: any) {
  const cp = typeof r.control_points === 'string' ? JSON.parse(r.control_points) : r.control_points;
  return {
    kind: r.request_type ?? 'create_map',
    title: [r.naslov1, r.naslov2].filter(Boolean).join(' – '),
    note: r.dodatno ?? '',
    bbox: r.map_w === undefined ? undefined : ([num(r.map_w), num(r.map_s), num(r.map_e), num(r.map_n)] as AdminMapEntry['bbox']),
    raster: r.raster_type ?? '',
    scale: num(r.target_scale),
    size_w_m: num(r.map_size_w_m),
    size_h_m: num(r.map_size_h_m),
    cps: cp?.cps?.length ?? 0,
    cp_report: !!cp?.cp_report,
    reambulation: (r.reambulation_layers ?? r.reamulation_layers ?? []).length, // typo in older maps
    pas_mix: num(r.pas_mix),
    mag_north: !!r.mag_north,
    images: !!(r.slikal || r.slikad),
    full_page: r.layout === 'full_page'
  };
}

async function file_sizes(dir: string) {
  const files = (await fs.readdir(dir, { recursive: true, withFileTypes: true })).filter((f) => f.isFile());
  // Files can be pruned between the listing and the stat
  const sizes = await Promise.all(files.map((f) => fs.stat(`${f.parentPath}/${f.name}`).then((s) => s.size, () => 0)));
  return { files, bytes: sizes.reduce((a, b) => a + b, 0) };
}

async function scan_map(id: string, st: Stats): Promise<ScannedMap> {
  const dir = `${MAPS_DIR}/${id}`;
  const { files, bytes } = await file_sizes(dir);
  const top = new Set(files.filter((f) => f.parentPath === dir).map((f) => f.name));
  const fields = top.has('conf.json') ? from_request(JSON.parse(await fs.readFile(`${dir}/conf.json`, 'utf8'))) : undefined;
  return { mtime: st.mtimeMs, created: created(st), bytes, pdf: top.has('map.pdf'), report: top.has('cp_report.pdf'), fields };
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
    return { mtime: st.mtimeMs, created: created(st), error, fields: from_request(req) };
  }
  // The request JSON, with "<iso time> <type>: <message>" and the traceback in the .log next to it
  const log = await fs.readFile(`${ERRORS_DIR}/${id}.log`, 'utf8').catch(() => '');
  const m = log.match(/^(\S+) (\w+): (.*)/);
  const error = { type: m?.[2] ?? '', message: m?.[3] ?? '', time: m?.[1] ?? '' };
  return { mtime: st.mtimeMs, created: created(st), error, fields: from_request(json) };
}

// Re-reads the entries in `dir` whose mtime changed, drops the deleted ones
async function sync<T extends { mtime: number }>(store: Map<string, T>, dir: string, ids: string[], scan: (id: string, st: Stats) => Promise<T>, path: (id: string) => string) {
  const seen = new Set(ids);
  for (const id of store.keys()) {
    if (seen.has(id)) continue;
    store.delete(id);
    changed = true;
  }
  await Promise.all(
    ids.map(async (id) => {
      try {
        const st = await fs.stat(path(id));
        if (store.get(id)?.mtime === st.mtimeMs) return;
        store.set(id, await scan(id, st));
        changed = true;
      } catch (e) {
        console.error(`Admin index: ${dir}/${id}`, e); // Removed or half written, retried on the next refresh
      }
    })
  );
}

async function refresh() {
  await restored;
  const [map_ids, error_files] = await Promise.all([fs.readdir(MAPS_DIR), fs.readdir(ERRORS_DIR).catch(() => [])]);
  const error_ids = error_files.filter((f) => f.endsWith('.json')).map((f) => f.slice(0, -5));
  await sync(maps, MAPS_DIR, map_ids, scan_map, (id) => `${MAPS_DIR}/${id}`);
  await sync(errors, ERRORS_DIR, error_ids, scan_error, (id) => `${ERRORS_DIR}/${id}.json`);
  const sizes = await Promise.all(CACHE_DIRS.map((d) => file_sizes(`${TEMP_FOLDER}/${d}`).then((s) => s.bytes, () => 0)));
  cache_bytes = Object.fromEntries(CACHE_DIRS.map((d, i) => [d, sizes[i]]));
  refreshed_at = Date.now();
  if (changed) {
    changed = false;
    await fs.writeFile(`${INDEX_FILE}.part`, JSON.stringify({ maps: [...maps], errors: [...errors], cache_bytes, refreshed_at }));
    await fs.rename(`${INDEX_FILE}.part`, INDEX_FILE);
  }
}

export function refresh_index() {
  refreshing ??= refresh().finally(() => (refreshing = undefined));
  return refreshing;
}

export async function get_index() {
  await restored;
  if (!refreshed_at) await refresh_index();
  else if (Date.now() - refreshed_at > MAX_AGE_MS) refresh_index().catch((e) => console.error('Admin index', e));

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
  return { entries, cache_bytes: { maps: maps_bytes, ...cache_bytes }, refreshed_at };
}
