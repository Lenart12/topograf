import { MapCreateRequest } from '$lib/api/validation.js';
import { run_create_map } from '$lib/api/create_map_run.js';
import { conf_to_form, has_conf, map_dir, read_conf } from '$lib/api/map_conf.js';
import { refuse_scanner } from '$lib/scan_protection';

// Recreates an expired map from its stored conf.json, into the same id so existing links keep working.
// ?cp_report=true adds the control point report, an existing map then only gets the report.
export async function POST(event) {
  const { map_id } = event.params;
  if (!has_conf(map_id)) {
    await refuse_scanner(event);
    return new Response('Karta ne obstaja', { status: 404 });
  }

  const form = await conf_to_form(await read_conf(map_id), map_dir(map_id));
  let validated: MapCreateRequest;
  try {
    validated = await MapCreateRequest.validate(form, true);
  } catch (e) {
    const message = e instanceof Error ? e.message : `${e}`;
    console.log(`[${map_id}] Bad regenerate request:`, message);
    return new Response(`Karte ni mogoče ustvariti znova: ${message}`, { status: 400 });
  }
  validated.id = map_id;
  if (event.url.searchParams.get('cp_report') === 'true') validated.control_points.cp_report = true;

  console.log(`[${map_id}] Request for map regenerate`);
  return run_create_map(event, validated);
}
