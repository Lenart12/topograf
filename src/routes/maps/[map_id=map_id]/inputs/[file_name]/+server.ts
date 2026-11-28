import fs from 'node:fs';
import { TEMP_FOLDER } from '$env/static/private';
import { error } from '@sveltejs/kit';
import notFoundLimiter from '$lib/scan_protection';
import { kept_inputs } from '$lib/api/map_conf';

// Uploads of a map, so editing it can send them again. Only names its conf.json lists are served.
export async function GET(event) {
  const { map_id, file_name } = event.params;
  const map_dir = `${TEMP_FOLDER}/maps/${map_id}`;
  const conf = fs.existsSync(`${map_dir}/conf.json`)
    ? JSON.parse(await fs.promises.readFile(`${map_dir}/conf.json`, 'utf8'))
    : {};
  if (!kept_inputs(conf, map_dir).some(([, stored]) => stored === file_name)) {
    if (await notFoundLimiter.check(event)) {
      console.error('Rate limit exceeded [404]:', event.getClientAddress(), event.url.pathname);
      throw error(429, 'Preveč zahtev');
    }
    return new Response('File not found', { status: 404 });
  }
  return new Response(await fs.promises.readFile(`${map_dir}/inputs/${file_name}`));
}
