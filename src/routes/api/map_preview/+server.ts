import { RateLimiter } from 'sveltekit-rate-limiter/server';
import { MapPreviewRequest } from '$lib/api/validation';
import { MAX_SHEETS } from '$lib/sheets';
import { MapPreviewProgress } from '$lib/api/progress_tracker';
import { run_cached, validated_or_400 } from '$lib/api/create_map_run';

// One preview refresh asks for every sheet, so a map with the most sheets still gets 5 refreshes a minute
const limiter = new RateLimiter({
  IP: [40 * MAX_SHEETS, 'h'],
  IPUA: [5 * MAX_SHEETS, 'm'],
});

export async function POST(event) {
  const validated = await validated_or_400(async () => MapPreviewRequest.validate(await event.request.formData()));
  if (validated instanceof Response) return validated;
  if (event.url.searchParams.get('preflight') === 'true') return new Response(validated.id);

  const output_file = `${validated.output_folder}/map_previews/${validated.id}.jpg`;
  return run_cached(event, validated, MapPreviewProgress, limiter, output_file, 'image/jpeg');
}
