import type { PageServerLoad } from "./$types"
import { error } from '@sveltejs/kit';
import { refuse_scanner } from "$lib/scan_protection";
import { match as is_map_id } from "../params/map_id";
import { has_conf, kept_inputs, lost_inputs, map_dir, normalize_conf, read_conf } from "$lib/api/map_conf";

// ?from=<map id> fills the form with that map's settings and uploads, see "Uredi karto" on the map page
export const load = (async (event) => {
  const request_origin = new URL(event.request.url).origin
  const from = event.url.searchParams.get('from');
  if (!from) return { request_origin };

  if (!is_map_id(from) || !has_conf(from)) {
    await refuse_scanner(event);
    return error(404, `Karta z ID ${from} ne obstaja`);
  }
  const conf = await read_conf(from);
  const prefill = {
    id: from,
    ...normalize_conf(conf),
    inputs: kept_inputs(conf, map_dir(from)).map(([key, stored, name]) => ({ key, url: `/maps/${from}/inputs/${encodeURIComponent(stored)}`, name })),
    lost: lost_inputs(conf, map_dir(from))
  };
  return { request_origin, prefill };
}) satisfies PageServerLoad;
