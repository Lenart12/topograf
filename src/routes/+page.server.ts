import type { PageServerLoad } from "./$types"
import fs from 'node:fs';
import { TEMP_FOLDER } from '$env/static/private';
import { error } from '@sveltejs/kit';
import notFoundLimiter from "$lib/scan_protection";
import { match as is_map_id } from "../params/map_id";
import { kept_inputs, lost_inputs, normalize_conf } from "$lib/api/map_conf";

// ?from=<map id> fills the form with that map's settings and uploads, see "Uredi karto" on the map page
export const load = (async (event) => {
  const request_origin = new URL(event.request.url).origin
  const from = event.url.searchParams.get('from');
  if (!from) return { request_origin };

  const map_dir = `${TEMP_FOLDER}/maps/${from}`;
  if (!is_map_id(from) || !fs.existsSync(`${map_dir}/conf.json`)) {
    if (await notFoundLimiter.check(event)) {
      console.error('Rate limit exceeded [404]:', event.getClientAddress(), event.url.pathname);
      throw error(429, 'Preveč zahtev');
    }
    return error(404, `Karta z ID ${from} ne obstaja`);
  }
  const conf = JSON.parse(await fs.promises.readFile(`${map_dir}/conf.json`, 'utf8'));
  const prefill = {
    id: from,
    ...normalize_conf(conf),
    inputs: kept_inputs(conf, map_dir).map(([key, stored, name]) => ({ key, url: `/maps/${from}/inputs/${encodeURIComponent(stored)}`, name })),
    lost: lost_inputs(conf, map_dir)
  };
  return { request_origin, prefill };
}) satisfies PageServerLoad;
