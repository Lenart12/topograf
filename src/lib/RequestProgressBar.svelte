<script lang="ts">
	import type { RequestType } from '$lib/api/validation';
	import { onDestroy } from 'svelte';
	import type { ProgressProcess } from './api/progress_tracker';
	import { ProgressRadial } from '@skeletonlabs/skeleton';
	export let request_type: RequestType;
	export let progress_id: string;

	let progress: number | undefined = undefined;
	let message = 'Priprava obdelave';

	// One stream at a time: a new id or leaving the page closes the old one
	let source: EventSource | undefined;

	function monitor_progress(progress_id: string) {
		source?.close();
		if (!progress_id) return;
		const stream = (source = new EventSource(`/api/${request_type}/${progress_id}/progress`));
		stream.onmessage = (e) => {
			const run = JSON.parse(e.data) as ProgressProcess;
			progress = run.progress;
			message = run.error ?? run.message ?? message;
		};
		// Closed by us, else EventSource would reconnect to the finished run
		stream.addEventListener('end', () => stream.close());
	}

	$: monitor_progress(progress_id);
	onDestroy(() => source?.close());
</script>

<div class="flex flex-col items-center gap-4">
	<div class="variant-filled-primary text-center p-2">
		<p>
			<iconify-icon icon="mdi:information"></iconify-icon>
			{message}
		</p>
	</div>
	<ProgressRadial value={progress} width="w-16" meter="stroke-primary-500" />
</div>
