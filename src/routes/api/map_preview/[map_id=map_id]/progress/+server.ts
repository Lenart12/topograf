import { MapPreviewProgress } from '$lib/api/progress_tracker';

export function GET(event) {
  return MapPreviewProgress.stream(event.params.map_id);
}
