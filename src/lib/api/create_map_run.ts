import fs from 'node:fs';
import { Readable } from 'node:stream';
import type { RequestEvent } from '@sveltejs/kit';
import { RateLimiter } from 'sveltekit-rate-limiter/server';
import { MapCreateRequest } from '$lib/api/validation';
import { runCreateMapPy } from '$lib/api/execute';
import { CreateMapProgress, ProgressError, type ProgressTracker } from '$lib/api/progress_tracker';
import { map_dir } from '$lib/api/map_conf';
import { dev } from '$app/environment';

const TOO_MANY = 'Preveč zahtev, počakaj nekaj minut in poskusi znova';

const limiter = new RateLimiter({
  IP: [20, 'h'],
  IPUA: [5, 'm']
});

// The validated request, or the 400 answer that says what is wrong with it
export async function validated_or_400<T>(validate: () => Promise<T>): Promise<T | Response> {
  try {
    return await validate();
  } catch (error) {
    const message = error instanceof Error ? error.message : `${error}`;
    console.log('Bad request:', message);
    return new Response(message, { status: 400 });
  }
}

// The client's own progress id (?progress=, 32 hex) follows the request's run while the request is answered.
// Regenerating sends none, its page follows the map id
async function followed(event: RequestEvent, tracker: ProgressTracker, id: string, answer: () => Promise<Response>) {
  const token = event.url.searchParams.get('progress');
  if (token === null) return answer();
  if (!/^[a-f0-9]{32}$/.test(token)) return new Response('Napačen id napredka', { status: 400 });
  tracker.alias(token, id);
  try {
    return await answer();
  } finally {
    tracker.unalias(token);
  }
}

// A request for a job already running waits for it, then usually finds its result (a double click, a shared link)
const in_flight = new Map<string, Promise<Response>>();
async function once(id: string, run: () => Promise<Response>) {
  while (in_flight.has(id)) await in_flight.get(id);
  const job = run();
  in_flight.set(id, job);
  try {
    return await job;
  } finally {
    in_flight.delete(id);
  }
}

// Runs create_map.py for the request after the rate limit, done makes the answer
async function run_py(
  event: RequestEvent,
  validated: { id: string; extra_sheets?: unknown[] },
  tracker: ProgressTracker,
  limiter: RateLimiter,
  done: () => Response
) {
  const pt = tracker.addRun(validated.id);
  const [pt_progress, pt_message, pt_error] = pt;
  pt_message('Začetek obdelave');
  try {
    if (await limiter.isLimited(event)) {
      if (dev) console.log('Rate limited');
      else {
        console.log('Rate limited from', event.getClientAddress());
        pt_progress(100);
        pt_error(TOO_MANY);
        return new Response(TOO_MANY, { status: 429 });
      }
    }
    await runCreateMapPy(validated, event.getClientAddress(), ...pt);
    return done();
  } catch (error) {
    if (error instanceof ProgressError) {
      console.error(`[${validated.id}] Progress error: ${error.message}`);
      return new Response(error.message, { status: error.status });
    }
    console.error(error);
    return new Response('Interna napaka pri ustvarjanju karte', { status: 500 });
  } finally {
    tracker.finishRun(validated.id);
  }
}

const send_file = (file: string, content_type: string) =>
  new Response(Readable.toWeb(fs.createReadStream(file)) as ReadableStream, {
    headers: { 'Content-Type': content_type, 'Content-Length': `${fs.statSync(file).size}` }
  });

// A preview or reambulation: its file when one was made before, else made now
export function run_cached(
  event: RequestEvent,
  validated: { id: string },
  tracker: ProgressTracker,
  limiter: RateLimiter,
  output_file: string,
  content_type: string
) {
  return followed(event, tracker, validated.id, () => once(validated.id, async () => {
    if (fs.existsSync(output_file)) {
      console.log(`[${validated.id}] Returning cached file`);
      return send_file(output_file, content_type);
    }
    console.log(`[${validated.id}] Request for ${output_file}`);
    return run_py(event, validated, tracker, limiter, () => send_file(output_file, content_type));
  }));
}

// A finished map has conf.json (written last) and map.pdf (deleted when the map expires), and the control point
// report when it was asked for (the map page can add it later)
export function map_is_ready(validated: MapCreateRequest) {
  const dir = map_dir(validated.id);
  const cp = validated.control_points;
  return fs.existsSync(`${dir}/conf.json`) && fs.existsSync(`${dir}/map.pdf`) &&
    (!cp.cp_report || cp.cps.length === 0 || fs.existsSync(`${dir}/cp_report.pdf`));
}

// Shared by creating a new map and regenerating an expired one
export function run_create_map(event: RequestEvent, validated: MapCreateRequest) {
  return followed(event, CreateMapProgress, validated.id, () => once(validated.id, async () => {
    if (map_is_ready(validated)) {
      console.log(`[${validated.id}] Using cached map`);
      return new Response(validated.id);
    }
    try {
      await validated.write_uploads();
      return await run_py(event, validated, CreateMapProgress, limiter, () => {
        console.log(`[${validated.id}] Map created`);
        return new Response(validated.id);
      });
    } finally {
      await validated.remove_uploads();
    }
  }));
}
