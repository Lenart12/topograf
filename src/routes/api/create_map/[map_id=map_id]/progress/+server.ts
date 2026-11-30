import { CreateMapProgress } from '$lib/api/progress_tracker';

export function GET(event) {
  return CreateMapProgress.stream(event.params.map_id);
}
