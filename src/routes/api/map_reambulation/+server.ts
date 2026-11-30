import { RateLimiter } from 'sveltekit-rate-limiter/server';
import { MapReambulationRequest } from '$lib/api/validation';
import { MapReambulationProgress } from '$lib/api/progress_tracker';
import { run_cached, validated_or_400 } from '$lib/api/create_map_run';

const limiter = new RateLimiter({
  IP: [10, 'h'],
  IPUA: [5, 'm'],
});

export async function POST(event) {
  const validated = await validated_or_400(async () => MapReambulationRequest.validate(await event.request.formData()));
  if (validated instanceof Response) return validated;
  if (event.url.searchParams.get('preflight') === 'true') return new Response(validated.id);

  const output_file = `${validated.output_folder}/reambulations/${validated.id}.zip`;
  return run_cached(event, validated, MapReambulationProgress, limiter, output_file, 'application/zip');
}
