import fs from 'node:fs';
import { TEMP_FOLDER } from '$env/static/private';
import { MapCreateRequest } from '$lib/api/validation.js';
import { run_create_map } from '$lib/api/create_map_run.js';
import { conf_to_form } from '$lib/api/map_conf.js';

// Recreates an expired map from its stored conf.json, into the same id so existing links keep working
export async function POST(event) {
  const { map_id } = event.params;
  const map_dir = `${TEMP_FOLDER}/maps/${map_id}`;
  if (!fs.existsSync(`${map_dir}/conf.json`))
    return new Response('Karta ne obstaja', { status: 404 });

  let validated: MapCreateRequest;
  try {
    const conf = JSON.parse(await fs.promises.readFile(`${map_dir}/conf.json`, 'utf8'));
    validated = await MapCreateRequest.validate(await conf_to_form(conf, map_dir), true);
  } catch (error) {
    const message = error instanceof Error ? error.message : `${error}`;
    console.log(`[${map_id}] Bad regenerate request:`, message);
    return new Response(`Karte ni mogoče ustvariti znova: ${message}`, { status: 400 });
  }
  validated.id = map_id;

  console.log(`[${map_id}] Request for map regenerate`);
  return run_create_map(event, validated);
}
