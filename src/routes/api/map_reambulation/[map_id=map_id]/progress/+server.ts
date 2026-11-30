import { MapReambulationProgress } from '$lib/api/progress_tracker';

export function GET(event) {
  return MapReambulationProgress.stream(event.params.map_id);
}
