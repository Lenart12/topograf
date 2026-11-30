import { MapCreateRequest } from '$lib/api/validation.js';
import { run_create_map, validated_or_400 } from '$lib/api/create_map_run.js';

export async function POST(event) {
  const validated = await validated_or_400(async () => MapCreateRequest.validate(await event.request.formData()));
  if (validated instanceof Response) return validated;
  if (event.url.searchParams.get('preflight') === 'true') return new Response(validated.id);

  console.log(`[${validated.id}] Request for map create`);
  return run_create_map(event, validated);
}
