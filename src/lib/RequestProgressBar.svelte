<script lang="ts">
  import type { RequestType } from '$lib/api/validation';
	import { onDestroy } from 'svelte';
	import type { ProgressProccess } from './api/progress_tracker';
  import { ProgressRadial } from '@skeletonlabs/skeleton';
  export let request_type: RequestType;
  export let progress_id: string;

  let progress: number | undefined = undefined;
  let message = 'Priprava obdelave';

  // One loop at a time: a new id or leaving the page stops the old one
  let controller: AbortController | undefined;

  async function monitor_progress(progress_id: string) {
    controller?.abort();
    if (!progress_id) {
      return;
    }
    const { signal } = (controller = new AbortController());
    let current_progress: ProgressProccess | undefined;
    const progress_url = `/api/${request_type}/${progress_id}/progress`
    for(;;) {
      const progress_request = await fetch(
        progress_url,
        {
          body: current_progress && JSON.stringify(current_progress),
          method: 'POST',
          signal,
          headers: {
            'Content-Type': 'application/json'
          }
        }
      ).catch(() => undefined);
      if (!progress_request) break; // Aborted or offline
      // 408: no change within the long-poll window (e.g. waiting in the queue), just ask again
      if (progress_request.status === 408) continue;
      if (!progress_request.ok) {
        message = 'Napredka ni mogoče prikazati, obdelava teče naprej';
        break;
      }
      current_progress = await progress_request.json() as ProgressProccess;
      if ((current_progress.progress ?? 0) >= 100) {
        break;
      }
      progress = current_progress.progress;
      message = current_progress.error ?? current_progress.message ?? message;
    }
  }

  $: monitor_progress(progress_id);
  onDestroy(() => controller?.abort());
</script>

<div class="flex flex-col items-center gap-4">
  <div class="variant-filled-primary text-center p-2">
    <p>
      <iconify-icon icon="mdi:information"></iconify-icon> {message}
    </p>
  </div>
  <ProgressRadial value={progress} width="w-16" meter="stroke-primary-500"  />
</div>