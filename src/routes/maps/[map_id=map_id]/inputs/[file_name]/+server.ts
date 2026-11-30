import fs from 'node:fs';
import { refuse_scanner } from '$lib/scan_protection';
import { has_conf, kept_inputs, map_dir, read_conf } from '$lib/api/map_conf';

const TYPES: Record<string, string> = { png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', webp: 'image/webp', pgw: 'text/plain' };

// Uploads of a map, so editing it can send them again. Only names its conf.json lists are served.
export async function GET(event) {
  const { map_id, file_name } = event.params;
  const conf = has_conf(map_id) ? await read_conf(map_id) : {};
  if (!kept_inputs(conf, map_dir(map_id)).some(([, stored]) => stored === file_name)) {
    await refuse_scanner(event);
    return new Response('File not found', { status: 404 });
  }
  const type = TYPES[file_name.split('.').pop()!.toLowerCase()] ?? 'application/octet-stream';
  return new Response(await fs.promises.readFile(`${map_dir(map_id)}/inputs/${file_name}`), { headers: { 'Content-Type': type } });
}
