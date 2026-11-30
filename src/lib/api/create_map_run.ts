import fs from 'node:fs';
import type { RequestEvent } from '@sveltejs/kit';
import { RateLimiter } from 'sveltekit-rate-limiter/server';
import { MapCreateRequest } from '$lib/api/validation';
import { runCreateMapPy } from '$lib/api/execute';
import { TEMP_FOLDER } from '$env/static/private';
import { CreateMapProgress, ProgressError } from '$lib/api/progress_tracker';
import { dev } from '$app/environment';

const limiter = new RateLimiter({
  IP: [20, 'h'],
  IPUA: [5, 'm']
});

// A finished map has conf.json (written last) and map.pdf (deleted when the map expires), and the control point
// report when it was asked for (the map page can add it later)
export function map_is_ready(validated: MapCreateRequest) {
  const dir = `${TEMP_FOLDER}/maps/${validated.id}`;
  const cp = validated.control_points;
  return fs.existsSync(`${dir}/conf.json`) && fs.existsSync(`${dir}/map.pdf`) &&
    (!cp.cp_report || cp.cps.length === 0 || fs.existsSync(`${dir}/cp_report.pdf`));
}

// Shared by creating a new map and regenerating an expired one
export async function run_create_map(event: RequestEvent, validated: MapCreateRequest) {
  const pt = CreateMapProgress.addRun(validated.id);
  const [pt_progress, pt_message, pt_error] = pt;
  pt_message('Začetek obdelave');

  const maps_folder = `${TEMP_FOLDER}/maps`;
  if (!fs.existsSync(maps_folder)) await fs.promises.mkdir(maps_folder);
  else if (map_is_ready(validated)) {
    console.log(`Using cached map`);
    pt_progress(100);
    pt_message('Karta je že narejena');
    CreateMapProgress.finishRun(validated.id);
    return new Response(validated.id);
  }

  if (await limiter.isLimited(event)) {
    if (dev) console.log('Rate limited');
    else {
      console.log('Rate limited from', event.getClientAddress());
      pt_progress(100);
      pt_error('Preveč zahtev');
      CreateMapProgress.finishRun(validated.id);
      return new Response('Preveč zahtev', { status: 429 });
    }
  }

  try {
    await validated.write_uploads();
    await runCreateMapPy(validated, event.getClientAddress(), ...pt);
    console.log(`[${validated.id}] Map created`);
    return new Response(validated.id);
  } catch (error) {
    if (error instanceof ProgressError) {
      console.error(`[${validated.id}] Progress error: ${error.message}`);
      return new Response(error.message, { status: error.status });
    }
    console.error(error);
    return new Response('Interna napaka pri ustvarjanju karte', { status: 500 });
  } finally {
    CreateMapProgress.finishRun(validated.id);
    await validated.remove_uploads();
  }
}
