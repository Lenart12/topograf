import type { PageServerLoad } from './$types';
import fs from 'node:fs';
import { error } from '@sveltejs/kit';
import type { CreatedMapConf } from '$lib/types';
import { refuse_scanner } from "$lib/scan_protection";
import { has_conf, lost_inputs, map_dir, read_conf } from "$lib/api/map_conf";

export const load = (async (event) => {
  const { map_id } = event.params;
  if (!has_conf(map_id)) {
    await refuse_scanner(event);
    return error(404, `Karta z ID ${map_id} ne obstaja`);
  }
  const request_origin = new URL(event.request.url).origin;
  const map_path = map_dir(map_id);

  const map_config = (await read_conf(map_id)) as CreatedMapConf;
  const map_cp_report_exists = fs.existsSync(`${map_path}/cp_report.pdf`)
  // Maps older than ~6 months keep only conf.json and the thumbnail, they can be regenerated
  const expired = !fs.existsSync(`${map_path}/map.pdf`);
  const thumbnail_exists = fs.existsSync(`${map_path}/thumbnail.webp`);
  const lost = expired ? lost_inputs(map_config, map_path) : [];
  return { request_origin, map_config, map_cp_report_exists, expired, thumbnail_exists, lost };
}) satisfies PageServerLoad;
