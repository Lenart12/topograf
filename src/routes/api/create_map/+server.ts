import { MapCreateRequest } from '$lib/api/validation.js';
import { run_create_map } from '$lib/api/create_map_run.js';

export async function POST(event) {
  console.log('POST /api/create_map');
  const { request } = event;

  const preflight = event.url.searchParams.get('preflight') === 'true';

  let validated: MapCreateRequest;
  try {
    validated = await MapCreateRequest.validate(await request.formData());
  } catch (error) {
    let error_message = '';
    if (error instanceof Error) error_message = error.message;
    else error_message = `${error}`;
    console.log('Bad request:', error_message);
    return new Response(error_message, { status: 400 });
  }
  if (preflight) {
    console.log(`[${validated.id}] Preflight for map create`);
    return new Response(validated.id);
  }

  console.log(`[${validated.id}] Request for map create`);
  return run_create_map(event, validated);
}
